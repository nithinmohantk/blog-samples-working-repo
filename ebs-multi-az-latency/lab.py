"""EBS multi-AZ volumes: what synchronous replication adds to a write, and what a failover looks like.

Run from AWS CloudShell:

    pip install -q -U boto3
    python3 lab.py run        # about 25 minutes; removes what it created when it ends
    python3 lab.py teardown   # only needed if a run was interrupted

It creates two small instances in two Availability Zones of the default VPC (or of a small VPC it makes when
there is no default one), four 100 GiB volumes
(gp3 and io2, each single-AZ and multi-AZ), and one security group that lets the two instances reach
each other and nothing reach them from outside. The instances report through the EC2 serial console,
so there are no keys, no SSH and no IAM role. Nothing is printed that identifies the account.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import boto3

STATE = Path("ebs-lab-state.json")
TAG = [{"Key": "lab", "Value": "ebs-multi-az-latency"}]
INSTANCE_TYPES = ["c7i.large", "m7i.large", "c6i.large", "m6i.large"]
SIZE_GIB = 100
IO2_IOPS = 3000            # the same as gp3's included 3,000, so the four volumes have one ceiling

session = boto3.session.Session()
ec2 = session.client("ec2")
ssm = session.client("ssm")


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(values: dict) -> None:
    STATE.write_text(json.dumps({**state(), **values}, indent=1))


# What each instance runs at first boot. Everything it has to say goes to the serial console as "LAB ..." lines.
USER_DATA = r'''#!/bin/bash
exec > /dev/console 2>&1
dmesg -n 1     # keep kernel I/O error messages off the console, or they push these lines out of its buffer
ROLE="@ROLE@"; PEER="@PEER@"
dev() { echo "/dev/disk/by-id/nvme-Amazon_Elastic_Block_Store_${1/-/}"; }
echo "LAB $ROLE boot $(date +%s%3N) $(uname -r)"
for v in @WAIT@; do for i in $(seq 1 600); do [ -e "$(dev $v)" ] && break; sleep 1; done; done
echo "LAB $ROLE volumes-visible $(date +%s%3N)"
cat > /root/lab.py <<'PY'
import json, mmap, os, struct, subprocess, sys, threading, time
BASE = 8 << 30            # the writer's records start 8 GiB in, past the area the benchmark used
MAGIC = b"LABW"
ms = lambda: time.time_ns() // 1_000_000
def say(*parts):
    print("LAB", *parts, flush=True)

def bench(label, device):
    common = ["fio", "--name=t", f"--filename={device}", "--direct=1", "--ioengine=libaio", "--size=2g", "--output-format=json", "--group_reporting"]
    subprocess.run(common + ["--rw=write", "--bs=1m", "--iodepth=8"], capture_output=True)   # so that reads hit written blocks
    for test, extra in (("write-4k-qd1", ["--rw=randwrite", "--bs=4k", "--iodepth=1"]),
                        ("write-16k-qd1", ["--rw=randwrite", "--bs=16k", "--iodepth=1"]),
                        ("read-4k-qd1", ["--rw=randread", "--bs=4k", "--iodepth=1"]),
                        ("write-4k-qd16", ["--rw=randwrite", "--bs=4k", "--iodepth=16"])):
        out = subprocess.run(common + extra + ["--time_based", "--runtime=40", "--ramp_time=3"], capture_output=True, text=True)
        try:
            job = json.loads(out.stdout)["jobs"][0]["read" if "read" in test else "write"]
            p = job["clat_ns"]["percentile"]
            say("bench", label, test, f"iops={job['iops']:.0f}", f"p50_us={p['50.000000'] / 1000:.0f}", f"p99_us={p['99.000000'] / 1000:.0f}", f"mean_us={job['clat_ns']['mean'] / 1000:.0f}")
        except Exception as error:
            say("bench", label, test, "FAILED", str(error)[:80], out.stderr[-120:].replace("\n", " "))

def writer(device):
    """Writes one 4 KiB record after another, each acknowledged by the volume before the next starts."""
    fd = os.open(device, os.O_RDWR | os.O_DIRECT | os.O_DSYNC)
    buf = mmap.mmap(-1, 4096)
    st = {"acked": 0, "acked_at": ms(), "worst": 0.0, "count": 0, "stalled": False}
    def watchdog():
        while True:
            time.sleep(1)
            quiet = ms() - st["acked_at"]
            if quiet > 1000:
                st["stalled"] = True
                say("writer-stalled", f"last_acked={st['acked']}", f"last_ack_at={st['acked_at']}", f"quiet_ms={quiet}")
            else:
                say("writer", f"acked={st['acked']}", f"per_s={st['count']}", f"worst_ms={st['worst']:.1f}")
            st["worst"], st["count"] = 0.0, 0
    threading.Thread(target=watchdog, daemon=True).start()
    say("writer-started", ms())
    seq, failing = 1, False
    while True:
        buf.seek(0); buf.write(MAGIC + struct.pack("<QQ", seq, time.time_ns()))
        started = time.perf_counter()
        try:
            os.pwritev(fd, [buf], BASE + seq * 4096)
        except OSError as error:
            if not failing:
                say("writer-error", f"errno={error.errno}", f"seq={seq}", f"last_acked={st['acked']}", f"at={ms()}")
            failing = True
            time.sleep(0.1)
            try:
                os.close(fd)
            except OSError:
                pass
            try:
                fd = os.open(device, os.O_RDWR | os.O_DIRECT | os.O_DSYNC)
            except OSError:
                pass
            continue
        took = (time.perf_counter() - started) * 1000
        if failing or st["stalled"] or took > 500:
            say("writer-resumed", f"seq={seq}", f"at={ms()}", f"this_write_ms={took:.0f}", f"since_last_ack_ms={ms() - st['acked_at']}")
        failing, st["stalled"] = False, False
        st["acked"], st["acked_at"] = seq, ms()
        st["worst"], st["count"] = max(st["worst"], took), st["count"] + 1
        seq += 1
        time.sleep(0.001)

def read_block(device, index):
    """One record, read through dd so that a read that hangs can be given up on."""
    try:
        out = subprocess.run(["dd", f"if={device}", "bs=4096", "count=1", f"skip={(BASE >> 12) + index}", "iflag=direct", "status=none"], capture_output=True, timeout=2)
    except subprocess.TimeoutExpired:
        return "timeout", None
    if out.returncode != 0:
        return "error: " + out.stderr.decode(errors="replace").strip()[-60:], None
    data = out.stdout
    if data[:4] != MAGIC:
        return "ok", None
    return "ok", struct.unpack("<QQ", data[4:20])

def watcher(device):
    """On the standby instance: says when the volume becomes readable and what the last record on it is."""
    readable, last_reason = None, None
    while True:
        status, _ = read_block(device, 1)
        if (status == "ok") != readable:
            readable = status == "ok"
            say("standby-readable" if readable else "standby-not-readable", f"at={ms()}", "" if readable else status.replace(" ", "_"))
            if readable:
                low, high = 1, 1
                while read_block(device, high)[1]:
                    low, high = high, high * 2
                while high - low > 1:
                    mid = (low + high) // 2
                    low, high = (mid, high) if read_block(device, mid)[1] else (low, mid)
                seq, written_ns = read_block(device, low)[1] or (0, 0)
                say("standby-last-record", f"seq={seq}", f"written_at={written_ns // 1_000_000}", f"found_at={ms()}")
        time.sleep(0.1)

role, volumes = sys.argv[1], json.loads(sys.argv[2])
path = lambda vol: "/dev/disk/by-id/nvme-Amazon_Elastic_Block_Store_" + vol.replace("-", "")
if role == "active":
    for label, vol in volumes["bench"]:
        bench(label, path(vol))
    say("bench-done", ms())
    writer(path(volumes["failover"]))
else:
    watcher(path(volumes["failover"]))
PY
if [ "$ROLE" = "active" ]; then
  dnf install -y -q fio > /dev/null 2>&1; echo "LAB active fio $(fio --version 2>&1)"
  echo "LAB active ping $(ping -c 100 -i 0.05 -q $PEER | tail -n 1)"
fi
python3 /root/lab.py "$ROLE" '@VOLUMES@'
'''


def console(instance: str) -> list[str]:
    out = ec2.get_console_output(InstanceId=instance, Latest=True).get("Output", "")
    return [line.strip()[4:] for line in out.splitlines() if line.strip().startswith("LAB ")]


def wait_for(instance: str, marker: str, minutes: float, shown: set) -> bool:
    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        lines = console(instance)
        for line in lines:
            if line not in shown and not line.startswith("writer acked"):
                shown.add(line)
                print("  ", line, flush=True)
        if any(line.startswith(marker) for line in lines):
            return True
        time.sleep(15)
    return False


def describe(volume: str) -> dict:
    v = ec2.describe_volumes(VolumeIds=[volume])["Volumes"][0]
    status = ec2.describe_volume_status(VolumeIds=[volume])["VolumeStatuses"][0]
    keep = {k: v for k, v in status.items() if k not in ("VolumeId", "Actions", "Events", "OutpostArn", "AttachmentStatuses", "AvailabilityZone", "AvailabilityZoneId")}
    return {"active": v.get("AvailabilityZoneId"), "config": v.get("MultiAvailabilityZoneConfiguration"), "status": keep}


def failover(volume: str, source_zone: str, label: str) -> None:
    before = describe(volume)
    print(f"{label}: before: active {before['active']}, configuration {json.dumps(before['config'], default=str)[:200]}, status {json.dumps(before['status'], default=str)[:260]}")
    started = now_ms()
    try:
        response = ec2.failover_volumes(VolumeId=volume, SourceActiveAvailabilityZoneId=source_zone)
    except Exception as error:
        print(f"{label}: FailoverVolumes refused: {str(error)[-200:]}")
        return
    returned = now_ms()
    response.pop("ResponseMetadata", None)
    print(f"{label}: FailoverVolumes called at {started}, returned after {returned - started} ms: {json.dumps(response, default=str)[:300]}".replace(volume, "vol-…"))
    swapped = None
    while now_ms() - started < 120_000:
        if ec2.describe_volumes(VolumeIds=[volume])["Volumes"][0].get("AvailabilityZoneId") != source_zone:
            swapped = now_ms()
            break
        time.sleep(0.2)
    print(f"{label}: DescribeVolumes showed the new active zone {'after %d ms' % (swapped - started) if swapped else 'not within 120 s'}")
    for pause, total in ((5, 5), (15, 20), (20, 40)):
        time.sleep(pause)
        print(f"{label}: {total} s later: status {json.dumps(describe(volume)['status'], default=str)[:260]}")


def run() -> None:
    zones = sorted((z["ZoneId"], z["ZoneName"]) for z in ec2.describe_availability_zones(Filters=[{"Name": "state", "Values": ["available"]}])["AvailabilityZones"])
    default = ec2.describe_vpcs(Filters=[{"Name": "is-default", "Values": ["true"]}])["Vpcs"]
    if default:
        vpc = default[0]["VpcId"]
        subnets = {s["AvailabilityZoneId"]: s["SubnetId"] for s in ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc]}, {"Name": "default-for-az", "Values": ["true"]}])["Subnets"]}
    else:
        # No default VPC in this Region: a small one for the lab, with a public subnet in each of two zones
        # so the instances can install fio. The security group still lets nothing in from outside.
        print("no default VPC here: creating one for the lab")
        vpc = ec2.create_vpc(CidrBlock="10.77.0.0/16", TagSpecifications=[{"ResourceType": "vpc", "Tags": TAG + [{"Key": "Name", "Value": "ebs-lab"}]}])["Vpc"]["VpcId"]
        save({"vpc": vpc})
        ec2.get_waiter("vpc_available").wait(VpcIds=[vpc])
        gateway = ec2.create_internet_gateway(TagSpecifications=[{"ResourceType": "internet-gateway", "Tags": TAG}])["InternetGateway"]["InternetGatewayId"]
        save({"gateway": gateway})
        ec2.attach_internet_gateway(InternetGatewayId=gateway, VpcId=vpc)
        table = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["RouteTables"][0]["RouteTableId"]
        ec2.create_route(RouteTableId=table, DestinationCidrBlock="0.0.0.0/0", GatewayId=gateway)
        subnets = {}
        for index, (zone_id, _) in enumerate(zones[:2]):
            subnet = ec2.create_subnet(VpcId=vpc, CidrBlock=f"10.77.{index}.0/24", AvailabilityZoneId=zone_id,
                                       TagSpecifications=[{"ResourceType": "subnet", "Tags": TAG}])["Subnet"]["SubnetId"]
            ec2.modify_subnet_attribute(SubnetId=subnet, MapPublicIpOnLaunch={"Value": True})
            subnets[zone_id] = subnet
            save({"subnets": list(subnets.values())})
    (zone_a, name_a), (zone_b, name_b) = [z for z in zones if z[0] in subnets][:2]
    print(f"active zone {zone_a}, standby zone {zone_b}")
    ami = ssm.get_parameter(Name="/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64")["Parameter"]["Value"]

    sg = ec2.create_security_group(GroupName=f"ebs-lab-{now_ms()}", Description="EBS multi-AZ lab: members reach each other only", VpcId=vpc,
                                   TagSpecifications=[{"ResourceType": "security-group", "Tags": TAG}])["GroupId"]
    save({"sg": sg})
    ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[{"IpProtocol": "-1", "UserIdGroupPairs": [{"GroupId": sg}]}])

    # How the standby zone is named inside MultiAvailabilityZoneConfiguration is read from the SDK's own model.
    member = ec2.meta.service_model.operation_model("CreateVolume").input_shape.members["MultiAvailabilityZoneConfiguration"].members["StandbyAvailabilityZones"].member
    standby = zone_b if member.type_name == "string" else ({"AvailabilityZoneId": zone_b} if "AvailabilityZoneId" in member.members else {"AvailabilityZone": name_b})
    print("standby zone is passed as:", json.dumps(standby).replace(zone_b, "<zone id>").replace(name_b, "<zone name>"), "| structure members:", [] if member.type_name == "string" else sorted(member.members))
    multi = {"MultiAvailabilityZoneConfiguration": {"ConfigurationType": "multi-az-1", "StandbyAvailabilityZones": [standby]}}
    volumes = {}
    for label, kind, extra in (("gp3-single", "gp3", {}), ("gp3-multi", "gp3", multi), ("io2-single", "io2", {"Iops": IO2_IOPS}), ("io2-multi", "io2", {"Iops": IO2_IOPS, **multi})):
        created = ec2.create_volume(AvailabilityZoneId=zone_a, Size=SIZE_GIB, VolumeType=kind, Encrypted=True,
                                    TagSpecifications=[{"ResourceType": "volume", "Tags": TAG + [{"Key": "Name", "Value": f"ebs-lab-{label}"}]}], **extra)
        volumes[label] = created["VolumeId"]
        save({"volumes": volumes})
        if label == "gp3-multi":
            echo = {k: v for k, v in created.items() if k in ("AvailabilityZoneId", "MultiAvailabilityZoneConfiguration", "Iops", "Throughput", "State")}
            print("CreateVolume answered:", json.dumps(echo, default=str).replace(zone_a, "<active>").replace(zone_b, "<standby>").replace(name_b, "<standby>"))
    ec2.get_waiter("volume_available").wait(VolumeIds=list(volumes.values()))

    def launch(role: str, zone: str, peer: str, wait_for_volumes: list[str]) -> str:
        payload = {"bench": [[label, volumes[label]] for label in ("gp3-single", "gp3-multi", "io2-single", "io2-multi")], "failover": volumes["gp3-multi"]}
        script = (USER_DATA.replace("@ROLE@", role).replace("@PEER@", peer).replace("@WAIT@", " ".join(wait_for_volumes)).replace("@VOLUMES@", json.dumps(payload)))
        for kind in INSTANCE_TYPES:
            try:
                instance = ec2.run_instances(ImageId=ami, InstanceType=kind, MinCount=1, MaxCount=1, SubnetId=subnets[zone], SecurityGroupIds=[sg],
                                             UserData=script,
                                             MetadataOptions={"HttpTokens": "required"},
                                             TagSpecifications=[{"ResourceType": "instance", "Tags": TAG + [{"Key": "Name", "Value": f"ebs-lab-{role}"}]}])["Instances"][0]
                print(f"{role} instance: {kind}")
                return instance["InstanceId"]
            except Exception as error:
                print(f"{role}: {kind} not launched: {str(error)[-90:]}")
        sys.exit("no instance type could be launched")

    standby_instance = launch("standby", zone_b, "none", [volumes["gp3-multi"]])
    save({"instances": [standby_instance]})
    ec2.get_waiter("instance_running").wait(InstanceIds=[standby_instance])
    peer = ec2.describe_instances(InstanceIds=[standby_instance])["Reservations"][0]["Instances"][0]["PrivateIpAddress"]
    active_instance = launch("active", zone_a, peer, list(volumes.values()))
    save({"instances": [standby_instance, active_instance]})
    ec2.get_waiter("instance_running").wait(InstanceIds=[active_instance])
    for index, label in enumerate(volumes):
        ec2.attach_volume(VolumeId=volumes[label], InstanceId=active_instance, Device=f"/dev/sd{'fghi'[index]}")
    for attempt in range(12):
        try:
            ec2.attach_volume(VolumeId=volumes["gp3-multi"], InstanceId=standby_instance, Device="/dev/sdf")
            print("the multi-AZ volume is attached to both instances")
            break
        except Exception as error:
            refusal = str(error)[-160:]
            time.sleep(5)
    else:
        print("attaching the multi-AZ volume to the standby instance was refused:", refusal)

    shown: set = set()
    print("waiting for the benchmark on the active instance (about 14 minutes) ...", flush=True)
    if not wait_for(active_instance, "writer-started", 30, shown):
        print("the active instance never reached the writer; console tail:")
        for line in console(active_instance)[-15:]:
            print("  ", line)
        return
    for _ in range(40):                                   # do not fail over a volume that says it is not ready
        ready = describe(volumes["gp3-multi"])["status"]
        if "not-ready" not in json.dumps(ready, default=str) and "catching-up" not in json.dumps(ready, default=str):
            break
        time.sleep(15)
    time.sleep(20)
    def new_lines(title: str) -> None:
        for role, instance in (("active", active_instance), ("standby", standby_instance)):
            for line in console(instance):
                if line not in shown and not line.startswith("writer acked") and not line.startswith("bench "):
                    shown.add(line)
                    print(f"   [{title}] {role}: {line}", flush=True)

    new_lines("before")
    failover(volumes["gp3-multi"], zone_a, "failover 1")
    new_lines("after failover 1")
    failover(volumes["gp3-multi"], zone_b, "failover 2 (back)")
    time.sleep(20)
    new_lines("after failover 2")
    for role, instance in (("active instance", active_instance), ("standby instance", standby_instance)):
        print(f"what the {role} saw:")
        lines = console(instance)
        steady = [l for l in lines if l.startswith("writer acked")]
        for line in lines:
            if not line.startswith("writer acked") and not line.startswith("bench "):
                print("  ", line)
        if steady:
            print("   last steady writer lines:", " || ".join(steady[-3:]))


def teardown() -> None:
    st = state()
    instances = st.get("instances", [])
    if instances:
        ec2.terminate_instances(InstanceIds=instances)
        ec2.get_waiter("instance_terminated").wait(InstanceIds=instances)
    for label, volume in st.get("volumes", {}).items():
        for attempt in range(20):
            try:
                ec2.delete_volume(VolumeId=volume)
                break
            except Exception as error:
                if "NotFound" in str(error):
                    break
                time.sleep(6)
        else:
            print("volume not deleted:", label)
    if st.get("sg"):
        for attempt in range(20):
            try:
                ec2.delete_security_group(GroupId=st["sg"])
                break
            except Exception:
                time.sleep(6)
    for subnet in st.get("subnets", []):
        try:
            ec2.delete_subnet(SubnetId=subnet)
        except Exception as error:
            print("subnet:", str(error)[-80:])
    if st.get("gateway"):
        try:
            ec2.detach_internet_gateway(InternetGatewayId=st["gateway"], VpcId=st["vpc"])
            ec2.delete_internet_gateway(InternetGatewayId=st["gateway"])
        except Exception as error:
            print("internet gateway:", str(error)[-80:])
    if st.get("vpc"):
        try:
            ec2.delete_vpc(VpcId=st["vpc"])
        except Exception as error:
            print("vpc:", str(error)[-80:])
    lab_vpcs = ec2.describe_vpcs(Filters=[{"Name": "tag:lab", "Values": ["ebs-multi-az-latency"]}])["Vpcs"]
    left = ec2.describe_volumes(Filters=[{"Name": "tag:lab", "Values": ["ebs-multi-az-latency"]}])["Volumes"]
    running = [i for r in ec2.describe_instances(Filters=[{"Name": "tag:lab", "Values": ["ebs-multi-az-latency"]}, {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])["Reservations"] for i in r["Instances"]]
    print(f"teardown done: {len(left)} lab volumes, {len(running)} lab instances and {len(lab_vpcs)} lab VPCs remain")
    if not left and not running and not lab_vpcs:
        STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1] == "teardown":
        teardown()
    else:
        try:
            run()
        finally:
            teardown()
