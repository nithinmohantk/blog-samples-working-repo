"""EBS Adaptive Volumes: converting a gp3 volume to gp3a while it is in use, and watching what is billed.

Run from AWS CloudShell with a current boto3:

    pip install -q -U boto3
    python3 lab.py run        # about 20 minutes; removes what it created when it ends
    python3 lab.py probe      # a few minutes, no instance: IOPS lowered in the conversion call, and the wait before the next change
    python3 lab.py metric     # an hour or two later: the hourly VolumeConsumedBytes readings of the lab volumes
    python3 lab.py teardown   # only needed if a run was interrupted

It creates one small instance, one 100 GiB gp3 volume, one empty gp3a volume and one security group with no
inbound rules, in the default VPC or in a small VPC it makes when there is no default one. The instance reports
through the EC2 serial console and takes its cues from an instance tag it reads from the metadata service, so
there are no keys, no SSH and no IAM role. Volume and instance IDs are masked in what is printed.
"""
from __future__ import annotations

import datetime
import json
import re
import sys
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

STATE = Path("gp3a-lab-state.json")
LAB = "ebs-gp3a-conversion"
TAG = [{"Key": "lab", "Value": LAB}]
INSTANCE_TYPES = ["c7i.large", "m7i.large", "c6i.large", "m6i.large"]
SIZE_GIB = 100
HISTORY = Path("gp3a-lab-volumes.json")      # kept after teardown, so the hourly metric can be read later

session = boto3.session.Session()
ec2 = session.client("ec2")
ssm = session.client("ssm")
cloudwatch = session.client("cloudwatch")
ACCOUNT = session.client("sts").get_caller_identity()["Account"]
START = time.time()


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(values: dict) -> None:
    STATE.write_text(json.dumps({**state(), **values}, indent=1))


def say(*parts) -> None:
    text = " ".join(str(p) for p in parts)
    text = re.sub(r"\b(vol|i|sg|subnet|vpc|igw)-[0-9a-f]{8,17}\b", r"\1-…", text)
    text = text.replace(ACCOUNT, "111122223333")
    print(f"[{time.time() - START:6.0f} s] {text}", flush=True)


# What the instance runs at first boot. It says what it sees as "LAB ..." lines on the serial console and
# moves from one step to the next when the instance tag "phase" changes.
USER_DATA = r'''#!/bin/bash
exec > /dev/console 2>&1
dmesg -n 1
VOL="@VOLUME@"
DEV="/dev/disk/by-id/nvme-Amazon_Elastic_Block_Store_${VOL/-/}"
say() { echo "LAB $(date +%s) $*"; }
phase() {
  local token
  token=$(curl -s -m 2 -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 60")
  curl -s -m 2 -f -H "X-aws-ec2-metadata-token: $token" http://169.254.169.254/latest/meta-data/tags/instance/phase || echo none
}
discard() { say "$1 lsblk-discard $(lsblk -dnD -o DISC-GRAN,DISC-MAX "$DEV" | xargs)"; }
trim() { say "$1 fstrim: $(fstrim -v /data 2>&1 | tr '\n' ' ')"; }
used() { say "$1 df-used-MiB $(df -BM --output=used /data | tail -1 | tr -dc 0-9)"; }
say boot "$(uname -r)"
for i in $(seq 1 600); do [ -e "$DEV" ] && break; sleep 1; done
say volume-visible
discard gp3
mkfs.xfs -q "$DEV" && mkdir -p /data && mount "$DEV" /data
for n in 1 2 3 4; do dd if=/dev/urandom of=/data/file$n bs=1M count=5120 oflag=direct status=none; done
sync; used after-writing-20GiB
rm -f /data/file2 /data/file3 /data/file4; sync; sleep 10; used after-deleting-15GiB
trim gp3
cat > /root/heartbeat.py <<'PY'
import os, sys, time
fd = os.open("/data/heartbeat", os.O_WRONLY | os.O_CREAT | os.O_DSYNC)
worst, count, since = 0.0, 0, time.time()
while True:
    started = time.perf_counter()
    os.pwrite(fd, b"x" * 4096, 0)
    worst = max(worst, (time.perf_counter() - started) * 1000); count += 1
    if time.time() - since >= 15:
        print(f"LAB {int(time.time())} heartbeat writes={count} worst_ms={worst:.1f}", flush=True)
        worst, count, since = 0.0, 0, time.time()
    time.sleep(0.02)
PY
python3 /root/heartbeat.py & HB=$!
say phase1-done
done_phases=""
while true; do
  p=$(phase)
  case " $done_phases " in *" $p "*) sleep 2; continue;; esac
  case "$p" in
    after-modify)
      discard gp3a-before-reattach; trim gp3a-before-reattach; say after-modify-done;;
    unmount)
      kill $HB; sleep 1; umount /data && say unmounted;;
    remount)
      for i in $(seq 1 300); do [ -e "$DEV" ] && break; sleep 1; done
      sleep 2; mount "$DEV" /data
      discard gp3a-after-reattach; used before-trim; trim gp3a-after-reattach
      python3 /root/heartbeat.py & HB=$!
      say remounted-trimmed;;
    *) sleep 2; continue;;
  esac
  done_phases="$done_phases $p"
done
'''


def console(instance: str) -> list[str]:
    try:
        out = ec2.get_console_output(InstanceId=instance, Latest=True).get("Output", "")
    except ClientError:
        return []
    return [line[line.index("LAB "):].strip() for line in out.splitlines() if "LAB " in line]


def wait_for(instance: str, marker: str, minutes: float, shown: set) -> bool:
    deadline = time.time() + minutes * 60
    while time.time() < deadline:
        lines = console(instance)
        for line in lines:
            if line not in shown and " heartbeat " not in line:
                shown.add(line)
                say("  instance:", line)
        if any(marker in line for line in lines):
            return True
        time.sleep(10)
    say(f"the instance never reported {marker}")
    return False


def set_phase(instance: str, phase: str) -> None:
    ec2.create_tags(Resources=[instance], Tags=[{"Key": "phase", "Value": phase}])


def consumed(volume: str, minutes: int = 90) -> list[tuple[str, float]]:
    """VolumeConsumedBytes for the last while, as (time, GiB)."""
    end = datetime.datetime.now(datetime.timezone.utc)
    points = cloudwatch.get_metric_statistics(Namespace="AWS/EBS", MetricName="VolumeConsumedBytes", Dimensions=[{"Name": "VolumeId", "Value": volume}],
                                              StartTime=end - datetime.timedelta(minutes=minutes), EndTime=end, Period=60, Statistics=["Maximum"])["Datapoints"]
    return [(p["Timestamp"].strftime("%H:%M"), p["Maximum"] / 2**30) for p in sorted(points, key=lambda p: p["Timestamp"])]


def show_consumed(label: str, volume: str) -> list[tuple[str, float]]:
    points = consumed(volume)
    say(f"VolumeConsumedBytes at {datetime.datetime.now(datetime.timezone.utc):%H:%M} UTC, {label}:", " ".join(f"{t}={g:.2f}GiB" for t, g in points[-10:]) or "no datapoints")
    return points


def facts(volume: str) -> dict:
    v = ec2.describe_volumes(VolumeIds=[volume])["Volumes"][0]
    usual = {"AvailabilityZone", "AvailabilityZoneId", "Attachments", "CreateTime", "Encrypted", "KmsKeyId", "MultiAttachEnabled", "Operator", "OwnerId",
             "SnapshotId", "Tags", "VolumeArn", "VolumeId"}
    keep = {k: val for k, val in v.items() if k not in usual}          # so that fields new with Adaptive Volumes show up
    for attachment in v.get("Attachments", []):
        keep.update({f"attachment.{k}": val for k, val in attachment.items() if k not in ("AttachTime", "DeleteOnTermination", "Device", "InstanceId", "VolumeId", "EbsCardIndex")})
    return keep


def refusal(label: str, call) -> None:
    try:
        response = call()
        response.pop("ResponseMetadata", None)
        say(f"{label}: accepted:", json.dumps(response, default=str)[:420])
        return response
    except ClientError as error:
        say(f"{label}: refused: {error.response['Error']['Code']}: {error.response['Error']['Message'][:260]}")
    return None


def network() -> tuple[str, str, str]:
    """A subnet to launch in: the default VPC's, or one in a small VPC made for the lab."""
    zones = sorted((z["ZoneId"], z["ZoneName"]) for z in ec2.describe_availability_zones(Filters=[{"Name": "state", "Values": ["available"]}])["AvailabilityZones"])
    default = ec2.describe_vpcs(Filters=[{"Name": "is-default", "Values": ["true"]}])["Vpcs"]
    if default:
        vpc = default[0]["VpcId"]
        subnet = ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc]}, {"Name": "default-for-az", "Values": ["true"]}])["Subnets"][0]
        return vpc, subnet["SubnetId"], subnet["AvailabilityZoneId"]
    say("no default VPC here: creating one for the lab")
    vpc = ec2.create_vpc(CidrBlock="10.78.0.0/16", TagSpecifications=[{"ResourceType": "vpc", "Tags": TAG + [{"Key": "Name", "Value": "gp3a-lab"}]}])["Vpc"]["VpcId"]
    save({"vpc": vpc})
    ec2.get_waiter("vpc_available").wait(VpcIds=[vpc])
    subnet = ec2.create_subnet(VpcId=vpc, CidrBlock="10.78.0.0/24", AvailabilityZoneId=zones[0][0], TagSpecifications=[{"ResourceType": "subnet", "Tags": TAG}])["Subnet"]["SubnetId"]
    save({"subnets": [subnet]})
    return vpc, subnet, zones[0][0]       # no internet gateway: the instance needs nothing from outside


def run() -> None:
    say("boto3", boto3.__version__)
    vpc, subnet, zone = network()
    ami = ssm.get_parameter(Name="/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64")["Parameter"]["Value"]
    sg = ec2.create_security_group(GroupName=f"gp3a-lab-{int(time.time())}", Description="gp3a lab: no inbound rules", VpcId=vpc,
                                   TagSpecifications=[{"ResourceType": "security-group", "Tags": TAG}])["GroupId"]
    save({"sg": sg})

    def create(label: str, **extra):
        return ec2.create_volume(AvailabilityZoneId=zone, Size=SIZE_GIB, Encrypted=True,
                                 TagSpecifications=[{"ResourceType": "volume", "Tags": TAG + [{"Key": "Name", "Value": f"gp3a-lab-{label}"}]}], **extra)

    say("## A. What CreateVolume accepts for gp3a")
    volumes: dict = {}
    for label, extra in (("gp3a, no IOPS or throughput given", {"VolumeType": "gp3a"}),
                         ("gp3a, 500 IOPS", {"VolumeType": "gp3a", "Iops": 500, "Throughput": 125}),
                         ("gp3a, 1,000 IOPS and 100 MiB/s", {"VolumeType": "gp3a", "Iops": 1000, "Throughput": 100}),
                         ("gp3a, 1,000 IOPS and 125 MiB/s", {"VolumeType": "gp3a", "Iops": 1000, "Throughput": 125})):
        try:
            made = create("probe", **extra)
        except ClientError as error:
            say(f"{label}: refused: {error.response['Error']['Code']}: {error.response['Error']['Message'][:220]}")
            continue
        volumes[f"probe-{len(volumes)}"] = made["VolumeId"]
        save({"volumes": volumes})
        say(f"{label}: created; DescribeVolumes says:", json.dumps(facts(made["VolumeId"]), default=str))
    empty = next(iter(volumes.values()), None)

    say("## B. A gp3 volume with data on it")
    made = create("data", VolumeType="gp3")
    data = made["VolumeId"]
    volumes["data"] = data
    save({"volumes": volumes})
    say("gp3 volume created:", json.dumps({k: made.get(k) for k in ("VolumeType", "Size", "Iops", "Throughput")}))
    HISTORY.write_text(json.dumps({"data volume, converted and trimmed": data, "empty gp3a volume": empty, "created": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())}))
    ec2.get_waiter("volume_available").wait(VolumeIds=list(volumes.values()))
    instance = None
    for kind in INSTANCE_TYPES:
        try:
            instance = ec2.run_instances(ImageId=ami, InstanceType=kind, MinCount=1, MaxCount=1, SubnetId=subnet, SecurityGroupIds=[sg],
                                         UserData=USER_DATA.replace("@VOLUME@", data),
                                         MetadataOptions={"HttpTokens": "required", "InstanceMetadataTags": "enabled"},
                                         TagSpecifications=[{"ResourceType": "instance", "Tags": TAG + [{"Key": "Name", "Value": "gp3a-lab"}, {"Key": "phase", "Value": "start"}]}])["Instances"][0]["InstanceId"]
            say("instance type:", kind)
            break
        except ClientError as error:
            say(f"{kind} not launched: {error.response['Error']['Message'][:90]}")
    if not instance:
        sys.exit("no instance type could be launched")
    save({"instances": [instance]})
    ec2.get_waiter("instance_running").wait(InstanceIds=[instance])
    ec2.attach_volume(VolumeId=data, InstanceId=instance, Device="/dev/sdf")
    if empty:
        ec2.attach_volume(VolumeId=empty, InstanceId=instance, Device="/dev/sdg")
    shown: set = set()
    say("the instance writes 20 GiB and deletes 15 GiB of it (about five minutes) ...")
    if not wait_for(instance, "phase1-done", 15, shown):
        return
    say("gp3 volume before the change:", json.dumps(facts(data), default=str))
    show_consumed("gp3 volume before the change", data)

    say("## C. The change to gp3a, with the file system mounted and a writer running")
    called = time.time()
    change = refusal("ModifyVolume to gp3a, nothing else given", lambda: ec2.modify_volume(VolumeId=data, VolumeType="gp3a"))
    if change is None:
        change = refusal("ModifyVolume to gp3a with 3,000 IOPS and 125 MiB/s", lambda: ec2.modify_volume(VolumeId=data, VolumeType="gp3a", Iops=3000, Throughput=125))
    if change is None:
        return
    last = None
    while time.time() - called < 30 * 60:
        m = ec2.describe_volumes_modifications(VolumeIds=[data])["VolumesModifications"][0]
        now = (m["ModificationState"], m.get("Progress"))
        if now != last:
            say(f"modification: {now[0]}, progress {now[1]}%, {time.time() - called:.0f} s after the call; volume type now {ec2.describe_volumes(VolumeIds=[data])['Volumes'][0]['VolumeType']}")
            last = now
        if m["ModificationState"] in ("optimizing", "completed", "failed"):
            break                                          # the new type is in effect from "optimizing" on
        time.sleep(3)
    say("volume after the change:", json.dumps(facts(data), default=str))
    set_phase(instance, "after-modify")
    wait_for(instance, "after-modify-done", 3, shown)
    show_consumed("gp3a, still on the old attachment", data)

    say("## D. Detach and reattach, then fstrim")
    set_phase(instance, "unmount")
    if not wait_for(instance, "unmounted", 3, shown):
        return
    ec2.detach_volume(VolumeId=data)
    ec2.get_waiter("volume_available").wait(VolumeIds=[data])
    ec2.attach_volume(VolumeId=data, InstanceId=instance, Device="/dev/sdf")
    ec2.get_waiter("volume_in_use").wait(VolumeIds=[data])
    set_phase(instance, "remount")
    trimmed = time.time()
    wait_for(instance, "remounted-trimmed", 5, shown)
    say("volume after the reattach:", json.dumps(facts(data), default=str))
    show_consumed("straight after the trim", data)        # the metric is hourly: use "python3 lab.py metric" an hour or two later
    if empty:
        say("empty gp3a volume, attached and never written:", json.dumps(facts(empty), default=str))
        show_consumed("empty gp3a volume", empty)

    say("## E. Further changes straight afterwards")

    def settle(label: str) -> None:
        for _ in range(40):
            m = ec2.describe_volumes_modifications(VolumeIds=[data])["VolumesModifications"][0]
            if m["ModificationState"] != "modifying":
                break
            time.sleep(3)
        say(f"{label}: modification state {m['ModificationState']}, progress {m.get('Progress')}%, target {m.get('TargetVolumeType')} {m.get('TargetIops')} IOPS, started {m.get('StartTime'):%H:%M:%S}")

    settle("the change to gp3a, before anything else is asked")
    if refusal("ModifyVolume on the gp3a volume, IOPS down to 1,000", lambda: ec2.modify_volume(VolumeId=data, Iops=1000)):
        settle("IOPS to 1,000")
    if refusal("ModifyVolume back to gp3", lambda: ec2.modify_volume(VolumeId=data, VolumeType="gp3")):
        settle("back to gp3")
    say("volume at the end:", json.dumps(facts(data), default=str))
    if empty:
        refusal("ModifyVolume on the untouched gp3a volume, IOPS to 500", lambda: ec2.modify_volume(VolumeId=empty, Iops=500))
    time.sleep(20)
    beats = [line for line in console(instance) if " heartbeat " in line]
    worst = sorted(beats, key=lambda line: float(line.rsplit("worst_ms=", 1)[1]))[-3:]
    say(f"writer on the mounted volume: {len(beats)} reports of 15 s; the three with the slowest single write:", " | ".join(worst))
    for line in console(instance):
        if line not in shown and " heartbeat " not in line:
            say("  instance:", line)


def teardown() -> None:
    st = state()
    instances = st.get("instances", [])
    if instances:
        ec2.terminate_instances(InstanceIds=instances)
        ec2.get_waiter("instance_terminated").wait(InstanceIds=instances)
    for label, volume in st.get("volumes", {}).items():
        for _ in range(30):
            try:
                ec2.delete_volume(VolumeId=volume)
                break
            except ClientError as error:
                if "NotFound" in str(error):
                    break
                time.sleep(6)
        else:
            print("volume not deleted:", label)
    if st.get("sg"):
        for _ in range(20):
            try:
                ec2.delete_security_group(GroupId=st["sg"])
                break
            except ClientError as error:
                if "NotFound" in str(error):
                    break
                time.sleep(6)
    for subnet in st.get("subnets", []):
        try:
            ec2.delete_subnet(SubnetId=subnet)
        except ClientError as error:
            print("subnet:", str(error)[-80:])
    if st.get("vpc"):
        try:
            ec2.delete_vpc(VpcId=st["vpc"])
        except ClientError as error:
            print("vpc:", str(error)[-80:])
    lab = [{"Name": "tag:lab", "Values": [LAB]}]
    left = [v for v in ec2.describe_volumes(Filters=lab)["Volumes"] if v["State"] not in ("deleting", "deleted")]
    running = [i for r in ec2.describe_instances(Filters=lab + [{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])["Reservations"] for i in r["Instances"]]
    vpcs = ec2.describe_vpcs(Filters=lab)["Vpcs"]
    print(f"teardown done: {len(left)} lab volumes, {len(running)} lab instances and {len(vpcs)} lab VPCs remain")
    if not left and not running and not vpcs:
        STATE.unlink(missing_ok=True)


def probe() -> None:
    """No instance: converts an empty, unattached gp3 volume with the IOPS lowered in the same call, then times the wait before the next change."""
    zone = sorted(z["ZoneId"] for z in ec2.describe_availability_zones(Filters=[{"Name": "state", "Values": ["available"]}])["AvailabilityZones"])[0]
    volume = ec2.create_volume(AvailabilityZoneId=zone, Size=SIZE_GIB, VolumeType="gp3", Encrypted=True,
                               TagSpecifications=[{"ResourceType": "volume", "Tags": TAG + [{"Key": "Name", "Value": "gp3a-lab-probe"}]}])["VolumeId"]
    save({"volumes": {"probe": volume}})
    ec2.get_waiter("volume_available").wait(VolumeIds=[volume])
    called = time.time()
    if refusal("ModifyVolume to gp3a with 1,000 IOPS in the same call", lambda: ec2.modify_volume(VolumeId=volume, VolumeType="gp3a", Iops=1000)) is None:
        return
    last, tried = None, 0
    while time.time() - called < 40 * 60:
        m = ec2.describe_volumes_modifications(VolumeIds=[volume])["VolumesModifications"][0]
        now = (m["ModificationState"], m.get("Progress"))
        if now != last:
            say(f"modification: {now[0]}, progress {now[1]}%, {time.time() - called:.0f} s after the call")
            last = now
        if m["ModificationState"] in ("completed", "failed"):
            break
        if m["ModificationState"] == "optimizing" and time.time() - called > tried + 120:
            tried = time.time() - called                  # every two minutes: is another change accepted yet?
            try:
                ec2.modify_volume(VolumeId=volume, Throughput=150, DryRun=True)
            except ClientError as error:
                say(f"a further change, as a dry run, {tried:.0f} s after the call: {error.response['Error']['Code']}")
        time.sleep(10)
    say("volume now:", json.dumps(facts(volume), default=str))
    refusal(f"ModifyVolume back to gp3, {time.time() - called:.0f} s after the first change", lambda: ec2.modify_volume(VolumeId=volume, VolumeType="gp3"))


def metric() -> None:
    """VolumeConsumedBytes is reported once an hour, so it is read after the run, when the volumes are gone."""
    if not HISTORY.exists():
        sys.exit("no gp3a-lab-volumes.json here: run the lab first")
    for label, volume in json.loads(HISTORY.read_text()).items():
        if str(volume).startswith("vol-"):
            points = consumed(volume, minutes=24 * 60)
            print(f"{label}:", " ".join(f"{t}={g:.2f}GiB" for t, g in points) or "no datapoints yet")


if __name__ == "__main__":
    if sys.argv[1] == "metric":
        metric()
    elif sys.argv[1] == "probe":
        try:
            probe()
        finally:
            teardown()
    elif sys.argv[1] == "teardown":
        teardown()
    else:
        try:
            run()
        finally:
            teardown()
