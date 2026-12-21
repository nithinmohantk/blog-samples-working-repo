#!/usr/bin/env python3
"""Lab for database cluster groups for Aurora PostgreSQL (preview, RDS Database Preview Environment).

Builds a throwaway VPC, a group with routing, two member clusters and a small
jump host (the routing endpoint is private to the VPC), then measures routing behaviour and
one online data movement job under write load. Everything is tagged purpose=blogtest and
removed by `teardown`, which ends with a zero-count line.

Steps: shape | net | group | members | tunnel | explore | sql | route | latency | status | teardown
Output: masked text appended to ./run.txt. State in ./state.json, lab passwords in ./.secrets.json (0600).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import secrets as pysecrets
import statistics
import subprocess
import sys
import threading
import time
import urllib.request

import boto3
from botocore.exceptions import ClientError

REGION = "us-east-2"
PREVIEW = "https://rds-preview.us-east-2.amazonaws.com"  # Aurora PostgreSQL 19 and its cluster groups live here
PREFIX = "pgcg"
ENGINE = "aurora-postgresql"
STATE, SECRETS, OUT = pathlib.Path("state.json"), pathlib.Path(".secrets.json"), pathlib.Path("run.txt")
PORTS = {"router": 15432, "m1": 15433, "m2": 15434}
TAGS = [{"Key": "purpose", "Value": "blogtest"}]

rds = boto3.client("rds", region_name=REGION, endpoint_url=PREVIEW)
ec2 = boto3.client("ec2", region_name=REGION)


def load() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(state: dict) -> None:
    STATE.write_text(json.dumps(state, indent=1, default=str))


def secret(name: str) -> str:
    data = json.loads(SECRETS.read_text()) if SECRETS.exists() else {}
    if name not in data:
        data[name] = pysecrets.token_urlsafe(24)
        SECRETS.write_text(json.dumps(data))
        os.chmod(SECRETS, 0o600)
    return data[name]


def mask(text: str) -> str:
    text = re.sub(r"\b\d{12}\b", "<account>", text)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "<ip>", text)
    text = re.sub(r"\b(vpc|subnet|sg|i|igw|rtb|vpce|eni|ami)-[0-9a-f]{8,17}\b", r"\1-<id>", text)
    text = re.sub(r"\.(cluster-|cluster-ro-|clustergroup-|)[a-z0-9]{10,14}\.(" + REGION + r")", r".\1<id>.\2", text)
    return text


def say(line: str = "") -> None:
    line = mask(str(line))
    print(line, flush=True)
    with OUT.open("a") as handle:
        handle.write(line + "\n")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%H:%M:%S")


def err(error: Exception) -> str:
    if isinstance(error, ClientError):
        e = error.response["Error"]
        return f"{e.get('Code')}: {e.get('Message')}"[:400]
    state_code = getattr(error, "sqlstate", None)
    if state_code:
        return f"SQLSTATE {state_code}: {str(error).strip().splitlines()[0][:300]}"
    return f"{type(error).__name__}: {str(error)[:300]}"


def group(state: dict) -> dict:
    return rds.describe_db_cluster_groups(DBClusterGroupIdentifier=state["group"])["DBClusterGroups"][0]


# ---------------------------------------------------------------- steps

def shape() -> None:
    say(f"== shape {now()} boto3 {boto3.__version__} Region {REGION} endpoint rds-preview")
    model = rds.meta.service_model
    ops = [o for o in model.operation_names if "ClusterGroup" in o]
    say(f"operations: {ops}")
    try:
        say(f"describe_db_cluster_groups: {len(rds.describe_db_cluster_groups()['DBClusterGroups'])} groups")
    except Exception as error:  # noqa: BLE001
        say(f"describe_db_cluster_groups: {err(error)}")
    versions = rds.describe_db_engine_versions(Engine=ENGINE)["DBEngineVersions"]
    say(f"{ENGINE} versions offered: {[(v['EngineVersion'], v.get('DBParameterGroupFamily')) for v in versions]}")
    for v in versions[-1:]:
        say(f"newest: {json.dumps({k: v.get(k) for k in ('EngineVersion', 'DBEngineVersionDescription', 'SupportedFeatureNames', 'SupportedEngineModes')}, default=str)[:500]}")
        classes = set()
        pages = rds.get_paginator("describe_orderable_db_instance_options").paginate(Engine=ENGINE, EngineVersion=v["EngineVersion"])
        for page in pages:
            classes |= {o["DBInstanceClass"] for o in page["OrderableDBInstanceOptions"]}
        say(f"orderable classes for {v['EngineVersion']}: {sorted(classes)}")


def net() -> None:
    state = load()
    say(f"== net {now()}")
    my_ip = urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10).read().decode().strip()
    if "vpc" not in state:
        vpc = ec2.create_vpc(CidrBlock="10.78.0.0/16", TagSpecifications=[{"ResourceType": "vpc", "Tags": TAGS + [{"Key": "Name", "Value": f"{PREFIX}-vpc"}]}])["Vpc"]["VpcId"]
        state["vpc"] = vpc
        save(state)
        ec2.modify_vpc_attribute(VpcId=vpc, EnableDnsHostnames={"Value": True})
        igw = ec2.create_internet_gateway(TagSpecifications=[{"ResourceType": "internet-gateway", "Tags": TAGS}])["InternetGateway"]["InternetGatewayId"]
        state["igw"] = igw
        save(state)
        ec2.attach_internet_gateway(InternetGatewayId=igw, VpcId=vpc)
        zones = [z["ZoneName"] for z in ec2.describe_availability_zones(Filters=[{"Name": "state", "Values": ["available"]}])["AvailabilityZones"]][:2]
        state["subnets"] = []
        for index, zone in enumerate(zones):
            subnet = ec2.create_subnet(VpcId=vpc, CidrBlock=f"10.78.{index}.0/24", AvailabilityZone=zone, TagSpecifications=[{"ResourceType": "subnet", "Tags": TAGS}])["Subnet"]["SubnetId"]
            ec2.modify_subnet_attribute(SubnetId=subnet, MapPublicIpOnLaunch={"Value": True})
            state["subnets"].append(subnet)
            save(state)
        table = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["RouteTables"][0]["RouteTableId"]
        ec2.create_route(RouteTableId=table, DestinationCidrBlock="0.0.0.0/0", GatewayId=igw)
        sg = ec2.create_security_group(GroupName=f"{PREFIX}-sg", Description="cluster group lab", VpcId=vpc, TagSpecifications=[{"ResourceType": "security-group", "Tags": TAGS}])["GroupId"]
        state["sg"] = sg
        save(state)
        ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[{"IpProtocol": "tcp", "FromPort": 5432, "ToPort": 5432, "UserIdGroupPairs": [{"GroupId": sg}]}])
    try:
        ec2.authorize_security_group_ingress(GroupId=state["sg"], IpPermissions=[
            {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22, "IpRanges": [{"CidrIp": f"{my_ip}/32", "Description": "lab client"}]}])
    except ClientError as error:
        if "Duplicate" not in error.response["Error"]["Code"]:
            raise
    try:
        rds.create_db_subnet_group(DBSubnetGroupName=f"{PREFIX}-subnets", DBSubnetGroupDescription="cluster group lab", SubnetIds=state["subnets"], Tags=TAGS)
    except ClientError as error:
        if "AlreadyExists" not in error.response["Error"]["Code"]:
            raise
    if not pathlib.Path("key").exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", "key"], check=True)
    try:
        ec2.import_key_pair(KeyName=f"{PREFIX}-key", PublicKeyMaterial=pathlib.Path("key.pub").read_bytes(), TagSpecifications=[{"ResourceType": "key-pair", "Tags": TAGS}])
    except ClientError as error:
        if "Duplicate" not in error.response["Error"]["Code"]:
            raise
    if "jump" not in state:
        ami = boto3.client("ssm", region_name=REGION).get_parameter(Name="/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-arm64")["Parameter"]["Value"]
        instance = ec2.run_instances(ImageId=ami, InstanceType="t4g.nano", MinCount=1, MaxCount=1, KeyName=f"{PREFIX}-key",
                                     SubnetId=state["subnets"][0], SecurityGroupIds=[state["sg"]],
                                     MetadataOptions={"HttpTokens": "required"},
                                     TagSpecifications=[{"ResourceType": "instance", "Tags": TAGS + [{"Key": "Name", "Value": f"{PREFIX}-jump"}]}])["Instances"][0]["InstanceId"]
        state["jump"] = instance
        save(state)
    ec2.get_waiter("instance_running").wait(InstanceIds=[state["jump"]])
    state["jump_ip"] = ec2.describe_instances(InstanceIds=[state["jump"]])["Reservations"][0]["Instances"][0]["PublicIpAddress"]
    save(state)
    say(f"VPC with two public subnets, one security group, jump host {state['jump']} running")




def engine_version() -> str:
    return rds.describe_db_engine_versions(Engine=ENGINE)["DBEngineVersions"][-1]["EngineVersion"]


def group_step() -> None:
    state = load()
    say(f"== group {now()}")
    state["group"] = f"{PREFIX}-group"
    save(state)
    start = time.monotonic()
    try:
        response = rds.create_db_cluster_group(
            DBClusterGroupIdentifier=state["group"], Engine=ENGINE, EnableRouting=True,
            AdminUsername="groupadmin", AdminUserPassword=secret("admin"),
            RoutingEndpointConfiguration={"VpcSubnetIds": state["subnets"], "VpcSecurityGroupIds": [state["sg"]], "NetworkType": "IPV4"},
            BackupRetentionPeriod=1, Tags=TAGS)
        say(f"create_db_cluster_group returned in {time.monotonic() - start:.1f} s: {json.dumps(response.get('DBClusterGroup', {}), default=str)[:700]}")
    except ClientError as error:
        say(f"create_db_cluster_group: {err(error)}")
        if "AlreadyExists" not in error.response["Error"]["Code"]:
            raise
    seen = []
    while True:
        g = group(state)
        if not seen or seen[-1].split("@")[0] != g["Status"]:
            seen.append(f"{g['Status']}@{time.monotonic() - start:.0f}s")
        if g["Status"] == "available":
            break
        time.sleep(15)
    say(f"group states: {seen}")
    say(f"group: {json.dumps(g, default=str)[:1200]}")
    state["router"] = g.get("RoutingEndpointConfigurationInfo", {}).get("Endpoint")
    state["router_port"] = g.get("RoutingEndpointConfigurationInfo", {}).get("Port") or g.get("Port") or 5432
    save(state)
    endpoints = ec2.describe_vpc_endpoints(Filters=[{"Name": "vpc-id", "Values": [state["vpc"]]}])["VpcEndpoints"]
    say(f"VPC endpoints now in the lab VPC: {[(e['VpcEndpointType'], e['State'], len(e.get('NetworkInterfaceIds', []))) for e in endpoints]}")


def members() -> None:
    state = load()
    version = engine_version()
    klass = os.environ.get("LAB_CLASS", "db.serverless")
    say(f"== members {now()} engine {version} class {klass}")
    state.setdefault("members", {})
    for index, name in enumerate(("m1", "m2"), 1):
        cluster = f"{PREFIX}-{name}"
        start = time.monotonic()
        kwargs = dict(DBClusterIdentifier=cluster, Engine=ENGINE, EngineVersion=version, StorageType="aurora-iopt1",
                      MasterUsername="labadmin", MasterUserPassword=secret("master"), DatabaseName="postgres",
                      DBSubnetGroupName=f"{PREFIX}-subnets", VpcSecurityGroupIds=[state["sg"]],
                      BackupRetentionPeriod=1, DeletionProtection=False, Tags=TAGS)
        if klass == "db.serverless":
            kwargs["ServerlessV2ScalingConfiguration"] = {"MinCapacity": 0.5, "MaxCapacity": 2}
        try:
            rds.create_db_cluster(**kwargs)
        except ClientError as error:
            say(f"create cluster {name}: {err(error)}")
            if "AlreadyExists" not in error.response["Error"]["Code"]:
                raise
        rds.get_waiter("db_cluster_available").wait(DBClusterIdentifier=cluster)
        say(f"{name}: cluster without instances available after {time.monotonic() - start:.0f} s")
        state["members"][name] = {"cluster": cluster, "instance": f"{cluster}-1"}
        save(state)
        if name == "m1" and not state.get("early_instance_tested"):
            try:
                rds.create_db_instance(DBInstanceIdentifier=f"{cluster}-1", DBClusterIdentifier=cluster, Engine=ENGINE, DBInstanceClass=klass, Tags=TAGS)
                say("create instance before the cluster joined the group: accepted")
            except ClientError as error:
                say(f"create instance before the cluster joined the group: {err(error)}")
            state["early_instance_tested"] = True
            save(state)
        start = time.monotonic()
        try:
            rds.add_db_cluster_to_db_cluster_group(DBClusterGroupIdentifier=state["group"], DBClusterIdentifier=cluster, DBClusterGroupUpgradeWave=index)
        except ClientError as error:
            say(f"add {name}: {err(error)}")
        deadline = time.monotonic() + 1500
        while time.monotonic() < deadline:
            g = group(state)
            mine = [m for m in g.get("DBClusterGroupMembers", []) if cluster in json.dumps(m, default=str)]
            if mine and g["Status"] == "available":
                break
            time.sleep(10)
        say(f"{name}: joined after {time.monotonic() - start:.0f} s: {json.dumps(mine[0] if mine else None, default=str)[:400]}")
        try:
            rds.create_db_instance(DBInstanceIdentifier=f"{cluster}-1", DBClusterIdentifier=cluster, Engine=ENGINE, DBInstanceClass=klass, Tags=TAGS)
        except ClientError as error:
            if "AlreadyExists" not in error.response["Error"]["Code"]:
                say(f"create instance {name}: {err(error)}")
    start = time.monotonic()
    for name, member in state["members"].items():
        rds.get_waiter("db_instance_available").wait(DBInstanceIdentifier=member["instance"], WaiterConfig={"Delay": 20, "MaxAttempts": 90})
        cluster = rds.describe_db_clusters(DBClusterIdentifier=member["cluster"])["DBClusters"][0]
        member.update(host=cluster["Endpoint"], port=cluster.get("Port", 5432))
        save(state)
    say(f"both writers available {time.monotonic() - start:.0f} s after the second create call")
    try:
        rds.delete_db_cluster_group(DBClusterGroupIdentifier=state["group"])
        say("delete group that still has members: accepted")
    except ClientError as error:
        say(f"delete group that still has members: {err(error)}")
    say(f"group members: {json.dumps(group(state).get('DBClusterGroupMembers'), default=str)[:800]}")


def tunnel() -> None:
    state = load()
    say(f"== tunnel {now()}")
    subprocess.run(["pkill", "-f", "ssh -i key"], check=False)
    forwards = ["-L", f"{PORTS['router']}:{state['router']}:{state.get('router_port', 5432)}"]
    for name in ("m1", "m2"):
        forwards += ["-L", f"{PORTS[name]}:{state['members'][name]['host']}:{state['members'][name].get('port', 5432)}"]
    command = ["ssh", "-i", "key", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "ServerAliveInterval=30",
               "-o", "ExitOnForwardFailure=yes", "-f", "-N", *forwards, f"ec2-user@{state['jump_ip']}"]
    for attempt_no in range(10):
        if subprocess.run(command, capture_output=True).returncode == 0:
            say("tunnel open: router, m1 and m2 forwarded through the jump host")
            return
        time.sleep(6)
    raise RuntimeError("tunnel failed")


def db(target: str, user: str | None = None, password: str | None = None, tls: bool = True, autocommit: bool = True, database: str = "postgres"):
    import psycopg
    if target == "router":
        user, password = user or "groupadmin", password or secret("admin")
    else:
        user, password = user or "labadmin", password or secret("master")
    return psycopg.connect(host="127.0.0.1", port=PORTS[target], user=user, password=password, dbname=database,
                           sslmode="require" if tls else "disable", connect_timeout=15, autocommit=autocommit)


def q(conn, sql: str, args=None):
    with conn.cursor() as cursor:
        cursor.execute(sql, args)
        return cursor.fetchall() if cursor.description else cursor.statusmessage


def attempt(label: str, call) -> None:
    try:
        say(f"{label}: {str(call())[:700]}")
    except Exception as error:  # noqa: BLE001
        say(f"{label}: {err(error)}")


def explore() -> None:
    """What does the routing endpoint expose? Nothing here is assumed from the MySQL preview."""
    say(f"== explore {now()}")
    attempt("router without TLS", lambda: q(db("router", tls=False), "select 1"))
    start = time.perf_counter()
    try:
        admin = db("router")
    except Exception as error:  # noqa: BLE001
        say(f"router connect as admin: {err(error)}")
        return
    say(f"router connect as admin in {(time.perf_counter() - start) * 1000:.0f} ms")
    for label, sql in (
        ("version()", "select version()"),
        ("current_user, current_database", "select current_user, current_database()"),
        ("databases", "select datname from pg_database order by 1"),
        ("schemas", "select nspname from pg_namespace where nspname not like 'pg_toast%' and nspname not like 'pg_temp%' order by 1"),
        ("group relations", "select n.nspname, c.relname, c.relkind from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname ilike '%cluster%' or n.nspname ilike '%rout%' or c.relname ilike '%mapping%' order by 1, 2"),
        ("group functions", "select n.nspname, p.proname, pg_get_function_arguments(p.oid) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname ilike '%cluster%' or n.nspname ilike '%rout%' or p.proname ilike '%mapping%' or p.proname ilike '%pin%' or p.proname ilike '%passthrough%' order by 1, 2"),
        ("settings", "select name, setting from pg_settings where name ilike '%rout%' or name ilike '%cluster_group%' or name ilike '%dbclustergroup%' or name ilike '%passthrough%' order by 1"),
        ("roles", "select rolname from pg_roles where rolname not like 'pg_%' order by 1"),
    ):
        attempt(label, lambda sql=sql: q(db("router"), sql))
    for name in ("m1", "m2"):
        attempt(f"{name} direct version", lambda name=name: q(db(name), "select version(), aurora_version()"))
        attempt(f"{name} schemas", lambda name=name: q(db(name), "select nspname from pg_namespace where nspname ilike '%cluster%' or nspname ilike '%rout%' order by 1"))


def sql() -> None:
    """Run ad-hoc statements: python3 lab.py sql router|m1|m2 "statement" ["statement" ...]"""
    target, statements = sys.argv[2], sys.argv[3:]
    conn = db(target)
    for statement in statements:
        attempt(f"[{target}] {statement[:120]}", lambda statement=statement: q(conn, statement))


def status() -> None:
    state = load()
    say(f"== status {now()}")
    attempt("group", lambda: (group(state)["Status"], len(group(state).get("DBClusterGroupMembers", []))))
    for name in ("m1", "m2"):
        attempt(name, lambda name=name: rds.describe_db_clusters(DBClusterIdentifier=f"{PREFIX}-{name}")["DBClusters"][0]["Status"])


def counts() -> str:
    def n(call):
        try:
            return call()
        except ClientError as error:
            return f"error {error.response['Error']['Code']}"
    lab = [{"Name": "tag:purpose", "Values": ["blogtest"]}]
    return (f"groups {n(lambda: len([g for g in rds.describe_db_cluster_groups()['DBClusterGroups'] if g['DBClusterGroupIdentifier'].startswith(PREFIX)]))}, "
            f"clusters {n(lambda: len([c for c in rds.describe_db_clusters()['DBClusters'] if c['DBClusterIdentifier'].startswith(PREFIX)]))}, "
            f"instances {n(lambda: len([i for i in rds.describe_db_instances()['DBInstances'] if i['DBInstanceIdentifier'].startswith(PREFIX)]))}, "
            f"snapshots {n(lambda: len([s for s in rds.describe_db_cluster_snapshots()['DBClusterSnapshots'] if s['DBClusterIdentifier'].startswith(PREFIX)]))}, "
            f"subnet groups {n(lambda: len([s for s in rds.describe_db_subnet_groups()['DBSubnetGroups'] if s['DBSubnetGroupName'].startswith(PREFIX)]))}, "
            f"jump hosts {n(lambda: sum(len(r['Instances']) for r in ec2.describe_instances(Filters=lab + [{'Name': 'instance-state-name', 'Values': ['pending', 'running', 'stopping', 'stopped']}])['Reservations']))}, "
            f"VPCs {n(lambda: len(ec2.describe_vpcs(Filters=lab)['Vpcs']))}, "
            f"VPC endpoints {n(lambda: len([e for e in ec2.describe_vpc_endpoints()['VpcEndpoints'] if e['VpcId'] == load().get('vpc') and e['State'] != 'deleted']))}, "
            f"key pairs {n(lambda: len(ec2.describe_key_pairs(Filters=[{'Name': 'key-name', 'Values': [PREFIX + '-key']}])['KeyPairs']))}")


def teardown() -> None:
    state = load()
    say(f"== teardown {now()}")
    subprocess.run(["pkill", "-f", "ssh -i key"], check=False)

    def quiet(label, call):
        try:
            call()
        except ClientError as error:
            code = error.response["Error"]["Code"]
            if "NotFound" not in code:
                say(f"{label}: {err(error)}")

    for name in ("m1", "m2"):
        cluster = f"{PREFIX}-{name}"
        quiet(f"remove {name}", lambda: rds.remove_db_cluster_from_db_cluster_group(DBClusterGroupIdentifier=f"{PREFIX}-group", DBClusterIdentifier=cluster))
    time.sleep(20)
    for name in ("m1", "m2"):
        cluster = f"{PREFIX}-{name}"
        quiet(f"delete instance {name}", lambda: rds.delete_db_instance(DBInstanceIdentifier=f"{cluster}-1", SkipFinalSnapshot=True, DeleteAutomatedBackups=True))
        quiet(f"delete cluster {name}", lambda: rds.delete_db_cluster(DBClusterIdentifier=cluster, SkipFinalSnapshot=True, DeleteAutomatedBackups=True))
    start = time.monotonic()
    while time.monotonic() - start < 2400:
        left = [c["DBClusterIdentifier"] for c in rds.describe_db_clusters()["DBClusters"] if c["DBClusterIdentifier"].startswith(PREFIX)]
        if not left:
            break
        for cluster in left:  # a cluster that was still a member, or still had an instance, refuses the first call
            quiet("remove (retry)", lambda: rds.remove_db_cluster_from_db_cluster_group(DBClusterGroupIdentifier=f"{PREFIX}-group", DBClusterIdentifier=cluster))
            quiet("delete (retry)", lambda: rds.delete_db_cluster(DBClusterIdentifier=cluster, SkipFinalSnapshot=True, DeleteAutomatedBackups=True))
        time.sleep(30)
    say(f"clusters gone after {time.monotonic() - start:.0f} s")
    quiet("delete group", lambda: rds.delete_db_cluster_group(DBClusterGroupIdentifier=f"{PREFIX}-group"))
    start = time.monotonic()
    while time.monotonic() - start < 2400:
        try:
            if not [g for g in rds.describe_db_cluster_groups()["DBClusterGroups"] if g["DBClusterGroupIdentifier"].startswith(PREFIX)]:
                break
        except ClientError:
            break
        time.sleep(30)
    say(f"group gone after {time.monotonic() - start:.0f} s")
    quiet("subnet group", lambda: rds.delete_db_subnet_group(DBSubnetGroupName=f"{PREFIX}-subnets"))
    if state.get("jump"):
        quiet("jump host", lambda: ec2.terminate_instances(InstanceIds=[state["jump"]]))
        try:
            ec2.get_waiter("instance_terminated").wait(InstanceIds=[state["jump"]])
        except Exception as error:  # noqa: BLE001
            say(f"jump host wait: {err(error)}")
    quiet("key pair", lambda: ec2.delete_key_pair(KeyName=f"{PREFIX}-key"))
    if state.get("vpc"):
        for attempt_no in range(20):
            try:
                for endpoint in ec2.describe_vpc_endpoints(Filters=[{"Name": "vpc-id", "Values": [state["vpc"]]}])["VpcEndpoints"]:
                    quiet("vpc endpoint", lambda: ec2.delete_vpc_endpoints(VpcEndpointIds=[endpoint["VpcEndpointId"]]))
                if state.get("sg"):
                    ec2.delete_security_group(GroupId=state["sg"])
                    state.pop("sg")
                for subnet in list(state.get("subnets", [])):
                    ec2.delete_subnet(SubnetId=subnet)
                    state["subnets"].remove(subnet)
                if state.get("igw"):
                    ec2.detach_internet_gateway(InternetGatewayId=state["igw"], VpcId=state["vpc"])
                    ec2.delete_internet_gateway(InternetGatewayId=state["igw"])
                    state.pop("igw")
                ec2.delete_vpc(VpcId=state["vpc"])
                break
            except ClientError as error:
                if attempt_no == 19:
                    say(f"network: {err(error)}")
                time.sleep(30)
    for path in (SECRETS, pathlib.Path("key"), pathlib.Path("key.pub")):
        path.unlink(missing_ok=True)
    say(f"teardown finished {now()}: {counts()}")


STEPS = {"shape": shape, "net": net, "group": group_step, "members": members, "tunnel": tunnel, "explore": explore,
         "sql": sql, "status": status, "count": lambda: say(counts()), "teardown": teardown}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in STEPS:
        sys.exit(f"usage: lab.py {'|'.join(STEPS)}")
    STEPS[sys.argv[1]]()
