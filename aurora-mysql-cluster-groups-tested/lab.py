#!/usr/bin/env python3
"""Lab for database cluster groups for Aurora MySQL (preview).

Builds a throwaway VPC, a group with routing, two Serverless v2 member clusters and a small
jump host (the routing endpoint is private to the VPC), then measures routing behaviour and
one online data movement job under write load. Everything is tagged purpose=blogtest and
removed by `teardown`, which ends with a zero-count line.

Steps: shape | net | group | members | tunnel | route | latency | move | moveback | status | teardown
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

REGION = "eu-west-1"
PREFIX = "cglab"
ENGINE_VERSION = "8.4.mysql_aurora.8.4.900"
STATE, SECRETS, OUT = pathlib.Path("state.json"), pathlib.Path(".secrets.json"), pathlib.Path("run.txt")
PORTS = {"router": 13306, "m1": 13307, "m2": 13308}
TAGS = [{"Key": "purpose", "Value": "blogtest"}]

rds = boto3.client("rds", region_name=REGION)
ec2 = boto3.client("ec2", region_name=REGION)
sm = boto3.client("secretsmanager", region_name=REGION)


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
    args = getattr(error, "args", ())
    if len(args) >= 2 and isinstance(args[0], int):
        return f"MySQL error {args[0] % 65536 if args[0] < 0 else args[0]}: {str(args[1])[:300]}"
    return f"{type(error).__name__}: {str(error)[:300]}"


def group(state: dict) -> dict:
    return rds.describe_db_cluster_groups(DBClusterGroupIdentifier=state["group"])["DBClusterGroups"][0]


# ---------------------------------------------------------------- steps

def shape() -> None:
    say(f"== shape {now()} boto3 {boto3.__version__} Region {REGION}")
    model = rds.meta.service_model
    ops = [o for o in model.operation_names if "ClusterGroup" in o]
    say(f"operations: {ops}")
    for op in ops:
        shape_in = model.operation_model(op).input_shape
        members = {k: v.type_name for k, v in shape_in.members.items()} if shape_in else {}
        say(f"{op} input: {json.dumps(members)}")
    out = model.operation_model("DescribeDBClusterGroups").output_shape.members["DBClusterGroups"].member

    def walk(s, depth=0):
        if s.type_name == "structure":
            return {k: walk(v, depth + 1) for k, v in s.members.items()} if depth < 4 else "..."
        if s.type_name == "list":
            return [walk(s.member, depth + 1)]
        return s.type_name

    say(f"DBClusterGroup: {json.dumps(walk(out))}")
    versions = rds.describe_db_engine_versions(Engine="aurora-mysql", IncludeAll=False)["DBEngineVersions"]
    say(f"aurora-mysql 8.4 versions offered: {[v['EngineVersion'] for v in versions if v['EngineVersion'].startswith('8.4')]}")


def net() -> None:
    state = load()
    say(f"== net {now()}")
    my_ip = urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10).read().decode().strip()
    if "vpc" not in state:
        vpc = ec2.create_vpc(CidrBlock="10.77.0.0/16", TagSpecifications=[{"ResourceType": "vpc", "Tags": TAGS + [{"Key": "Name", "Value": f"{PREFIX}-vpc"}]}])["Vpc"]["VpcId"]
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
            subnet = ec2.create_subnet(VpcId=vpc, CidrBlock=f"10.77.{index}.0/24", AvailabilityZone=zone, TagSpecifications=[{"ResourceType": "subnet", "Tags": TAGS}])["Subnet"]["SubnetId"]
            ec2.modify_subnet_attribute(SubnetId=subnet, MapPublicIpOnLaunch={"Value": True})
            state["subnets"].append(subnet)
            save(state)
        table = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["RouteTables"][0]["RouteTableId"]
        ec2.create_route(RouteTableId=table, DestinationCidrBlock="0.0.0.0/0", GatewayId=igw)
        sg = ec2.create_security_group(GroupName=f"{PREFIX}-sg", Description="cluster group lab", VpcId=vpc, TagSpecifications=[{"ResourceType": "security-group", "Tags": TAGS}])["GroupId"]
        state["sg"] = sg
        save(state)
        ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[{"IpProtocol": "tcp", "FromPort": 3306, "ToPort": 3306, "UserIdGroupPairs": [{"GroupId": sg}]}])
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


def group_step() -> None:
    state = load()
    say(f"== group {now()}")
    state["group"] = f"{PREFIX}-group"
    save(state)
    start = time.monotonic()
    try:
        response = rds.create_db_cluster_group(
            DBClusterGroupIdentifier=state["group"], Engine="aurora-mysql", EnableRouting=True,
            AdminUsername="groupadmin", AdminUserPassword=secret("admin"),
            RoutingEndpointConfiguration={"VpcSubnetIds": state["subnets"], "VpcSecurityGroupIds": [state["sg"]], "NetworkType": "IPV4"},
            BackupRetentionPeriod=1, Tags=TAGS)
        say(f"create_db_cluster_group returned in {time.monotonic() - start:.1f} s: {json.dumps(response.get('DBClusterGroup', {}), default=str)[:900]}")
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
    say(f"group: {json.dumps(g, default=str)[:1500]}")
    info = g.get("RoutingEndpointConfigurationInfo", {})
    state["router"] = info.get("Endpoint")
    save(state)
    endpoints = ec2.describe_vpc_endpoints(Filters=[{"Name": "vpc-id", "Values": [state["vpc"]]}])["VpcEndpoints"]
    say(f"VPC endpoints now in the lab VPC: {[(e['VpcEndpointType'], e['State'], len(e.get('NetworkInterfaceIds', []))) for e in endpoints]}")


def members() -> None:
    state = load()
    say(f"== members {now()}")
    state.setdefault("members", {})
    for index, name in enumerate(("m1", "m2"), 1):
        cluster = f"{PREFIX}-{name}"
        start = time.monotonic()
        try:
            rds.create_db_cluster(DBClusterIdentifier=cluster, Engine="aurora-mysql", EngineVersion=ENGINE_VERSION,
                                  StorageType="aurora-iopt1", MasterUsername="admin", ManageMasterUserPassword=True,
                                  DBSubnetGroupName=f"{PREFIX}-subnets", VpcSecurityGroupIds=[state["sg"]],
                                  ServerlessV2ScalingConfiguration={"MinCapacity": 0.5, "MaxCapacity": 2},
                                  BackupRetentionPeriod=1, DeletionProtection=False, Tags=TAGS)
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
                rds.create_db_instance(DBInstanceIdentifier=f"{cluster}-1", DBClusterIdentifier=cluster, Engine="aurora-mysql", DBInstanceClass="db.serverless")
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
        while True:
            entries = group(state).get("DBClusterGroupMembers", [])
            mine = [m for m in entries if cluster in json.dumps(m, default=str)]
            status = group(state)["Status"]
            if mine and status == "available":
                break
            time.sleep(10)
        say(f"{name}: joined after {time.monotonic() - start:.0f} s: {json.dumps(mine[0], default=str)[:400]}")
        try:
            rds.create_db_instance(DBInstanceIdentifier=f"{cluster}-1", DBClusterIdentifier=cluster, Engine="aurora-mysql", DBInstanceClass="db.serverless", Tags=TAGS)
        except ClientError as error:
            if "AlreadyExists" not in error.response["Error"]["Code"]:
                say(f"create instance {name}: {err(error)}")
    start = time.monotonic()
    for name, member in state["members"].items():
        rds.get_waiter("db_instance_available").wait(DBInstanceIdentifier=member["instance"], WaiterConfig={"Delay": 20, "MaxAttempts": 90})
        cluster = rds.describe_db_clusters(DBClusterIdentifier=member["cluster"])["DBClusters"][0]
        member.update(host=cluster["Endpoint"], secret_arn=cluster["MasterUserSecret"]["SecretArn"])
        save(state)
    say(f"both writers available {time.monotonic() - start:.0f} s after the second create call")
    try:
        rds.modify_db_cluster(DBClusterIdentifier=state["members"]["m2"]["cluster"], ServerlessV2ScalingConfiguration={"MinCapacity": 0, "MaxCapacity": 2, "SecondsUntilAutoPause": 300}, ApplyImmediately=True)
        say("set minimum capacity 0 ACU on a member: accepted (setting it back)")
        time.sleep(30)
        rds.modify_db_cluster(DBClusterIdentifier=state["members"]["m2"]["cluster"], ServerlessV2ScalingConfiguration={"MinCapacity": 0.5, "MaxCapacity": 2}, ApplyImmediately=True)
    except ClientError as error:
        say(f"set minimum capacity 0 ACU on a member: {err(error)}")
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
    forwards = ["-L", f"{PORTS['router']}:{state['router']}:3306"]
    for name in ("m1", "m2"):
        forwards += ["-L", f"{PORTS[name]}:{state['members'][name]['host']}:3306"]
    command = ["ssh", "-i", "key", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "ServerAliveInterval=30",
               "-o", "ExitOnForwardFailure=yes", "-f", "-N", *forwards, f"ec2-user@{state['jump_ip']}"]
    for attempt in range(10):
        if subprocess.run(command, capture_output=True).returncode == 0:
            say("tunnel open: router, m1 and m2 forwarded through the jump host")
            return
        time.sleep(6)
    raise RuntimeError("tunnel failed")


def db(target: str, user: str | None = None, password: str | None = None, tls: bool = True, autocommit: bool = True, database: str | None = None):
    import pymysql
    state = load()
    if target == "router":
        user, password = user or "groupadmin", password or secret("admin")
    elif user is None:
        creds = json.loads(sm.get_secret_value(SecretId=state["members"][target]["secret_arn"])["SecretString"])
        user, password = creds["username"], creds["password"]
    kw = {"ssl": {"check_hostname": False, "verify_mode": 0}} if tls else {}
    return pymysql.connect(host="127.0.0.1", port=PORTS[target], user=user, password=password, autocommit=autocommit,
                           connect_timeout=15, read_timeout=120, database=database, **kw)


def q(conn, sql: str, args=None):
    with conn.cursor() as cursor:
        cursor.execute(sql, args)
        return cursor.fetchall()


def attempt(label: str, call) -> None:
    try:
        say(f"{label}: {call()}")
    except Exception as error:  # noqa: BLE001
        say(f"{label}: {err(error)}")


def route() -> None:
    state = load()
    say(f"== route {now()}")
    attempt("router without TLS", lambda: q(db("router", tls=False), "select 1"))
    start = time.perf_counter()
    admin = db("router")
    say(f"router connect as admin in {(time.perf_counter() - start) * 1000:.0f} ms; version() {q(admin, 'select version()')}")
    aliases = q(admin, "select member_cluster_alias, db_cluster_identifier from dbclustergroup_sys.member_cluster_mappings")
    say(f"member_cluster_mappings: {aliases}")
    alias = {name: next(a for a, c in aliases if c == state["members"][name]["cluster"]) for name in ("m1", "m2")}
    state["alias"] = alias
    save(state)
    attempt("router: show databases", lambda: q(admin, "show databases"))
    attempt("router: tables in dbclustergroup_sys", lambda: q(admin, "show tables from dbclustergroup_sys"))
    attempt("router: show grants", lambda: q(admin, "show grants"))
    direct = {name: db(name) for name in ("m1", "m2")}
    for name, tenant in (("m1", "tenant_a"), ("m2", "tenant_b")):
        c = direct[name]
        say(f"{name} direct: aurora_version {q(c, 'select aurora_version()')[0][0]}, server id {q(c, 'select @@aurora_server_id')[0][0]}, sql_mode '{q(c, 'select @@sql_mode')[0][0]}', binlog_format {q(c, 'select @@binlog_format')[0][0]}, time_zone {q(c, 'select @@time_zone')[0][0]}")
        q(c, f"create database if not exists {tenant}")
        q(c, f"create table if not exists {tenant}.customers (id bigint primary key, name varchar(20) not null, tier tinyint not null default 0)")
        q(c, f"insert ignore into {tenant}.customers values (1, 'first on {name}', 1), (2, 'second on {name}', 2)")
    for name in ("m1", "m2"):
        c = direct[name]
        q(c, "create user if not exists 'app_user'@'%%' identified by %s", (secret("member-" + name),))
        q(c, "grant select, insert, update, delete on `tenant\\_%`.* to 'app_user'@'%'")
    attempt("router: create router user", lambda: q(admin, "create user 'app_user'@'%%' identified by %s", (secret("app"),)))
    attempt("router: create router user without member user", lambda: q(admin, "create user 'ghost'@'%%' identified by %s", (secret("ghost"),)))
    attempt("mapping with an alias that does not exist", lambda: q(admin, "insert into dbclustergroup_sys.data_mappings (cluster_db_name, router_db_name, member_cluster_alias, router_collocation_group) values ('tenant_x', 'tenant_x', 'nosuchalias', 'cg_x')"))
    for name, tenant in (("m1", "tenant_a"), ("m2", "tenant_b")):
        attempt(f"map {tenant} to {name}", lambda: q(admin, "insert into dbclustergroup_sys.data_mappings (cluster_db_name, router_db_name, member_cluster_alias, router_collocation_group) values (%s, %s, %s, %s)", (tenant, tenant, alias[name], "cg_" + tenant)))
    attempt("map a database that does not exist on the member", lambda: q(admin, "insert into dbclustergroup_sys.data_mappings (cluster_db_name, router_db_name, member_cluster_alias, router_collocation_group) values ('tenant_missing', 'tenant_missing', %s, 'cg_missing')", (alias["m1"],)))
    say(f"data_mappings: {q(admin, 'select * from dbclustergroup_sys.data_mappings')}")
    app = None
    for wait in range(20):
        try:
            app = db("router", "app_user", secret("app"))
            say(f"first routed read {wait * 3} s after the mapping insert: {q(app, 'select * from tenant_a.customers')}")
            break
        except Exception as error:  # noqa: BLE001
            say(f"routed read attempt {wait}: {err(error)}")
            time.sleep(3)
    attempt("routed read as app_user without TLS", lambda: q(db("router", "app_user", secret("app"), tls=False), "select count(*) from tenant_a.customers"))
    attempt("direct m1 as app_user without TLS", lambda: q(db("m1", "app_user", secret("member-m1"), tls=False), "select count(*) from tenant_a.customers"))
    attempt("router TLS session", lambda: q(admin, "show session status like 'Ssl_version'"))
    attempt("routed: select 1", lambda: q(app, "select 1"))
    attempt("routed: tenant_a with server id", lambda: q(app, "select @@aurora_server_id, count(*) from tenant_a.customers"))
    attempt("routed: tenant_b with server id", lambda: q(app, "select @@aurora_server_id, count(*) from tenant_b.customers"))
    attempt("routed: @@aurora_server_id alone", lambda: q(app, "select @@aurora_server_id"))
    attempt("routed: sql_mode and time_zone seen by tenant_a", lambda: q(app, "select @@sql_mode, @@time_zone, @@transaction_isolation, count(*) from tenant_a.customers"))
    attempt("routed: unmapped database", lambda: q(app, "select * from tenant_zzz.customers"))
    attempt("routed: mapped but missing database", lambda: q(app, "select * from tenant_missing.customers"))
    attempt("routed: join across two members", lambda: q(app, "select count(*) from tenant_a.customers a join tenant_b.customers b on a.id = b.id"))
    attempt("routed: DDL in query routing mode", lambda: q(app, "create table tenant_a.t1 (id int primary key)"))
    attempt("routed: over-long string (router default sql_mode)", lambda: (q(app, "insert into tenant_a.customers values (10, 'this name is longer than twenty characters', 1)"), q(app, "show warnings"), q(app, "select name from tenant_a.customers where id = 10")))
    attempt("routed: out-of-range tinyint", lambda: (q(app, "insert into tenant_a.customers values (11, 'range', 999)"), q(app, "select tier from tenant_a.customers where id = 11")))
    attempt("direct m1: over-long string (member sql_mode)", lambda: q(direct["m1"], "insert into tenant_a.customers values (12, 'this name is longer than twenty characters', 1)"))
    # one transaction binds to one member
    tx = db("router", "app_user", secret("app"), autocommit=False)
    attempt("tx: begin + write tenant_a", lambda: (q(tx, "begin"), q(tx, "update tenant_a.customers set tier = tier + 1 where id = 1")))
    attempt("tx: then touch tenant_b", lambda: q(tx, "update tenant_b.customers set tier = tier + 1 where id = 1"))
    attempt("tx: commit", lambda: tx.commit())
    attempt("tx: tiers after commit (a id1, b id1)", lambda: (q(app, "select tier from tenant_a.customers where id = 1"), q(app, "select tier from tenant_b.customers where id = 1")))
    # router user that has no member user
    def ghost():
        g = db("router", "ghost", secret("ghost"))
        return q(g, "select 1"), q(g, "select count(*) from tenant_a.customers")
    attempt("ghost (no member user): sign in, select 1, then a routed read", ghost)
    # pinning
    pin = db("router", "app_user", secret("app"))
    attempt("pin to m2", lambda: (q(pin, f"set session router_cluster_pin = '{alias['m2']}'"), q(pin, "select @@aurora_server_id, @@sql_mode"), q(pin, "show databases")))
    attempt("pinned: DDL", lambda: (q(pin, "create table tenant_b.t1 (id int primary key)"), q(pin, "drop table tenant_b.t1")))
    attempt("pinned: read the group system table", lambda: q(pin, "select count(*) from dbclustergroup_sys.data_mappings"))
    attempt("unpin and read tenant_a", lambda: (q(pin, "set session router_cluster_pin = default"), q(pin, "select count(*) from tenant_a.customers")))
    attempt("router_processlist", lambda: q(admin, "select * from dbclustergroup_sys.router_processlist"))
    attempt("auto_increment settings routed", lambda: q(app, "select @@auto_increment_increment, @@auto_increment_offset, count(*) from tenant_a.customers"))
    attempt("app_user reads data_mappings", lambda: q(app, "select count(*) from dbclustergroup_sys.data_mappings"))
    attempt("cleanup of test rows", lambda: q(direct["m1"], "delete from tenant_a.customers where id >= 10"))
    attempt("remove the missing-database mapping", lambda: q(admin, "delete from dbclustergroup_sys.data_mappings where (router_db_name, router_table_name) = ('tenant_missing', '')"))


def latency() -> None:
    say(f"== latency {now()} (client and both paths share the same SSH tunnel through the jump host)")
    paths = {"direct to m1": db("m1", "app_user", secret("member-m1")), "through the router": db("router", "app_user", secret("app"))}
    for conn in paths.values():
        for _ in range(20):
            q(conn, "select name from tenant_a.customers where id = 1")
    results = {label: [] for label in paths}
    for round_ in range(5):
        for label, conn in paths.items():
            for _ in range(200):
                start = time.perf_counter()
                q(conn, "select name from tenant_a.customers where id = 1")
                results[label].append((time.perf_counter() - start) * 1000)
    for label, times in results.items():
        times.sort()
        say(f"{label:<20} point read n={len(times)}: p50 {statistics.median(times):.2f} ms, p95 {times[int(len(times) * 0.95)]:.2f} ms, p99 {times[int(len(times) * 0.99)]:.2f} ms")
    for label, opener in (("direct to m1", lambda: db("m1", "app_user", secret("member-m1"))), ("through the router", lambda: db("router", "app_user", secret("app")))):
        times = []
        for _ in range(15):
            start = time.perf_counter()
            conn = opener()
            q(conn, "select name from tenant_a.customers where id = 1")
            times.append((time.perf_counter() - start) * 1000)
            conn.close()
        times.sort()
        say(f"{label:<20} connect + first read n=15: p50 {statistics.median(times):.0f} ms, max {times[-1]:.0f} ms")


def move() -> None:
    state = load()
    alias = state["alias"]
    say(f"== move {now()}")
    admin = db("router")
    m1, m2 = db("m1"), db("m2")
    q(m1, "create table if not exists tenant_a.orders (id bigint primary key, customer_id bigint not null, amount decimal(10,2) not null, note varchar(60), created datetime(3) not null default current_timestamp(3), key (customer_id))")
    if q(m1, "select count(*) from tenant_a.orders")[0][0] < 400000:
        q(m1, "set session cte_max_recursion_depth = 1000000")
        start = time.monotonic()
        q(m1, "insert ignore into tenant_a.orders (id, customer_id, amount, note) with recursive n as (select 1 as i union all select i + 1 from n where i < 400000) select i, 1 + (i % 5000), (i % 900) + 0.5, repeat('x', 40) from n")
        say(f"loaded 400,000 orders on m1 in {time.monotonic() - start:.0f} s")
    size = q(m1, "select round(sum(data_length + index_length) / 1048576) from information_schema.tables where table_schema = 'tenant_a'")[0][0]
    say(f"tenant_a on m1: {q(m1, 'select count(*) from tenant_a.orders')[0][0]} orders, about {size} MB; binlog_format {q(m1, 'select @@binlog_format')[0][0]}, log_bin {q(m1, 'select @@log_bin')[0][0]}")
    attempt("explain move", lambda: q(admin, f"explain alter dbclustergroup move collocation cg_tenant_a from `{alias['m1']}` to `{alias['m2']}`"))

    stop = threading.Event()
    log = {"w_ok": [], "w_err": [], "r_ok": [], "r_err": []}

    def worker(kind: str) -> None:
        conn, next_id = None, 10_000_000 + (0 if kind == "w" else 5_000_000)
        while not stop.is_set():
            t = time.time()
            try:
                if conn is None:
                    conn = db("router", "app_user", secret("app"))
                if kind == "w":
                    next_id += 1
                    q(conn, "insert into tenant_a.orders (id, customer_id, amount, note) values (%s, 1, 1.00, 'during move')", (next_id,))
                    log["w_ok"].append((t, next_id))
                else:
                    server = q(conn, "select @@aurora_server_id, count(*) from tenant_a.customers")[0][0]
                    log["r_ok"].append((t, server))
            except Exception as error:  # noqa: BLE001
                code = error.args[0] if getattr(error, "args", None) and isinstance(error.args[0], int) else type(error).__name__
                if isinstance(code, int) and code < 0:
                    code %= 65536   # PyMySQL decodes the error number as a signed short
                log[kind + "_err"].append((t, code, next_id if kind == "w" else None))
                if code in (2013, 2006, 1927) or not isinstance(code, int):
                    try:
                        conn.close()
                    except Exception:  # noqa: BLE001
                        pass
                    conn = None
            time.sleep(0.05)

    threads = [threading.Thread(target=worker, args=(k,), daemon=True) for k in ("w", "r")]
    for t in threads:
        t.start()
    time.sleep(10)
    start, wall = time.monotonic(), time.time()
    try:
        job = q(admin, f"alter dbclustergroup move collocation cg_tenant_a from `{alias['m1']}` to `{alias['m2']}`")
        say(f"move statement returned after {time.monotonic() - start:.1f} s: {job}")
    except Exception as error:  # noqa: BLE001
        say(f"move statement: {err(error)}")
        stop.set()
        return
    attempt("second move while the first is active", lambda: q(admin, f"alter dbclustergroup move collocation cg_tenant_b from `{alias['m2']}` to `{alias['m1']}`"))
    attempt("DDL on a moving table (pinned session on m1)", lambda: (lambda c: (q(c, f"set session router_cluster_pin = '{alias['m1']}'"), q(c, "alter table tenant_a.orders add column extra int null")))(db("router", "app_user", secret("app"))))
    seen, last, columns = [], None, None
    while time.monotonic() - start < 3600:
        try:
            with admin.cursor() as cursor:
                cursor.execute("select * from dbclustergroup_data_movement.move_info")
                columns = [d[0] for d in cursor.description]
                rows = [dict(zip(columns, r)) for r in cursor.fetchall()]
        except Exception as error:  # noqa: BLE001
            say(f"move_info read: {err(error)}")
            try:
                admin = db("router")
            except Exception:  # noqa: BLE001
                pass
            time.sleep(5)
            continue
        row = max(rows, key=lambda r: str(r.get("created_at"))) if rows else {}
        key = (row.get("status"), row.get("phase"), row.get("cleanup_status"))
        if key != last:
            seen.append(f"{key}@{time.monotonic() - start:.0f}s")
            say(f"move_info at {time.monotonic() - start:.0f} s: {json.dumps(row, default=str)[:700]}")
            last = key
        if row.get("status") in ("Completed", "Cancelled", "Error") and str(row.get("cleanup_status", "Complete")).lower().startswith("complete"):
            break
        time.sleep(3)
    say(f"move_info columns: {columns}")
    say(f"move transitions: {seen}")
    time.sleep(15)
    stop.set()
    for t in threads:
        t.join(timeout=10)
    w_ok, w_err, r_ok, r_err = (log[k] for k in ("w_ok", "w_err", "r_ok", "r_err"))

    def codes(errors):
        out = {}
        for e in errors:
            out[str(e[1])] = out.get(str(e[1]), 0) + 1
        return out

    def longest_gap(ok):
        gaps = [(b[0] - a[0], a[0] - wall) for a, b in zip(ok, ok[1:])]
        return max(gaps) if gaps else (0, 0)

    wg, rg = longest_gap(w_ok), longest_gap(r_ok)
    say(f"writer: {len(w_ok)} acknowledged inserts, {len(w_err)} errors by code {codes(w_err)}; longest gap between two successful writes {wg[0]:.1f} s, starting {wg[1]:.0f} s after the move statement")
    say(f"reader: {len(r_ok)} reads, {len(r_err)} errors by code {codes(r_err)}; longest gap {rg[0]:.1f} s, starting {rg[1]:.0f} s after the move statement")
    servers = []
    for t, server in r_ok:
        if not servers or servers[-1][0] != server:
            servers.append((server, round(t - wall)))
    say(f"reader saw server ids (id, seconds after the move statement): {servers}")
    if w_err:
        say(f"writer error window: first {w_err[0][0] - wall:.0f} s, last {w_err[-1][0] - wall:.0f} s after the move statement")
    acked = {i for _, i in w_ok}
    failed = {e[2] for e in w_err}
    try:
        m2 = db("m2")
        present = {r[0] for r in q(m2, "select id from tenant_a.orders where id > 10000000")}
        say(f"on m2 after the move: {q(m2, 'select count(*) from tenant_a.orders')[0][0]} orders; acknowledged inserts missing on m2: {len(acked - present)}; rows present from inserts that returned an error: {len(present & failed)}")
    except Exception as error:  # noqa: BLE001
        say(f"m2 check: {err(error)}")
    attempt("m1 after the move: databases", lambda: q(db("m1"), "show databases like 'tenant%'"))
    attempt("m1 after the move: binlog_format", lambda: q(db("m1"), "select @@binlog_format, @@log_bin"))
    attempt("data_mappings after the move", lambda: q(db("router"), "select * from dbclustergroup_sys.data_mappings"))
    events = rds.describe_events(SourceType="db-cluster-group", Duration=120).get("Events", []) if "db-cluster-group" in rds.meta.service_model.shape_for("SourceType").enum else []
    say(f"RDS events with source type db-cluster-group: {[(e['Date'].strftime('%H:%M:%S'), e['Message'][:120]) for e in events]}")


def moveback() -> None:
    """Move the collocation back with a manual cutover, with the writer using retry.run_in_transaction."""
    from retry import run_in_transaction
    state = load()
    alias = state["alias"]
    say(f"== moveback {now()}")
    admin = db("router")
    stop, stats, done, failed, slow = threading.Event(), {}, [], [], []

    def writer() -> None:
        holder, next_id = {}, 20_000_000
        while not stop.is_set():
            next_id += 1
            started = time.time()
            try:
                run_in_transaction(lambda: db("router", "app_user", secret("app"), autocommit=False),
                                   lambda conn, i=next_id: q(conn, "insert into tenant_a.orders (id, customer_id, amount, note) values (%s, 2, 2.00, 'retry writer') on duplicate key update note = values(note)", (i,)),
                                   idempotent=True, holder=holder, stats=stats)
                done.append((started, next_id))
                slow.append(time.time() - started)
            except Exception as error:  # noqa: BLE001
                failed.append((started, err(error)))
            time.sleep(0.05)

    thread = threading.Thread(target=writer, daemon=True)
    thread.start()
    time.sleep(10)
    start, wall = time.monotonic(), time.time()
    job = q(admin, f"alter dbclustergroup move collocation cg_tenant_a from `{alias['m2']}` to `{alias['m1']}` MANUAL_CUTOVER = 1")
    job_id = str(job[0][0]) if job and job[0] else ""
    say(f"move statement returned after {time.monotonic() - start:.1f} s: {job}")
    seen, last, cut_sent, cdc_since = [], None, None, None
    while time.monotonic() - start < 3600:
        try:
            with admin.cursor() as cursor:
                cursor.execute("select * from dbclustergroup_data_movement.move_info")
                columns = [d[0] for d in cursor.description]
                rows = [dict(zip(columns, r)) for r in cursor.fetchall()]
        except Exception as error:  # noqa: BLE001
            say(f"move_info read: {err(error)}")
            admin = db("router")
            time.sleep(5)
            continue
        row = max(rows, key=lambda r: str(r.get("created_at"))) if rows else {}
        key = (row.get("status"), row.get("phase"), row.get("cleanup_status"))
        if key != last:
            seen.append(f"{key}@{time.monotonic() - start:.0f}s")
            say(f"move_info at {time.monotonic() - start:.0f} s: {json.dumps({k: row.get(k) for k in ('status', 'phase', 'cleanup_status', 'progress_details', 'errors', 'warnings')}, default=str)[:600]}")
            last = key
        if row.get("phase") == "Cdc" and cut_sent is None:
            cdc_since = cdc_since or time.monotonic()
            if time.monotonic() - cdc_since > 30:
                try:
                    q(admin, "alter dbclustergroup cutover job %s MAX_REPLICATION_LAG_SECONDS = 5", (job_id or row.get("job_id"),))
                    cut_sent = time.monotonic()
                    say(f"cutover statement accepted {cut_sent - start:.0f} s after the move statement, {cut_sent - cdc_since:.0f} s into the Cdc phase")
                except Exception as error:  # noqa: BLE001
                    say(f"cutover statement: {err(error)}")
                    time.sleep(5)
        if row.get("status") in ("Completed", "Cancelled", "Error") and str(row.get("cleanup_status", "Complete")).lower().startswith("complete"):
            break
        time.sleep(2)
    say(f"transitions: {seen}")
    time.sleep(10)
    stop.set()
    thread.join(timeout=15)
    slow.sort()
    say(f"retry writer: {len(done)} logical writes succeeded, {len(failed)} failed; retries by error code {stats}; slowest write {slow[-1] if slow else 0:.2f} s, median {statistics.median(slow) if slow else 0:.3f} s")
    if failed:
        say(f"failures: {failed[:5]}")
    try:
        m1 = db("m1")
        present = {r[0] for r in q(m1, "select id from tenant_a.orders where id > 20000000")}
        say(f"on m1 after the move back: {q(m1, 'select count(*) from tenant_a.orders')[0][0]} orders; acknowledged writes missing: {len({i for _, i in done} - present)}")
    except Exception as error:  # noqa: BLE001
        say(f"m1 check: {err(error)}")
    attempt("data_mappings after the move back", lambda: q(db("router"), "select * from dbclustergroup_sys.data_mappings"))


def status() -> None:
    state = load()
    say(f"== status {now()}")
    say(json.dumps(group(state), default=str)[:1800])


def teardown() -> None:
    state = load()
    say(f"== teardown {now()}")
    subprocess.run(["pkill", "-f", "ssh -i key"], check=False)
    for member in state.get("members", {}).values():
        try:
            rds.delete_db_instance(DBInstanceIdentifier=member["instance"], SkipFinalSnapshot=True)
        except ClientError as error:
            if "NotFound" not in error.response["Error"]["Code"] and "InvalidDBInstanceState" not in error.response["Error"]["Code"]:
                say(f"delete instance: {err(error)}")
    start = time.monotonic()
    while time.monotonic() - start < 1800 and [i for i in rds.describe_db_instances()["DBInstances"] if i["DBInstanceIdentifier"].startswith(PREFIX)]:
        time.sleep(15)
    say(f"instances gone after {time.monotonic() - start:.0f} s")
    for member in state.get("members", {}).values():
        for label, call in (("remove from group", lambda: rds.remove_db_cluster_from_db_cluster_group(DBClusterGroupIdentifier=state["group"], DBClusterIdentifier=member["cluster"])),):
            try:
                call()
            except ClientError as error:
                say(f"{label} {member['cluster']}: {err(error)}")
        for _ in range(60):
            try:
                g = group(state)
            except ClientError:
                break
            if member["cluster"] not in json.dumps(g.get("DBClusterGroupMembers", []), default=str) and g["Status"] == "available":
                break
            time.sleep(10)
    if state.get("group"):
        try:
            rds.delete_db_cluster_group(DBClusterGroupIdentifier=state["group"])
        except ClientError as error:
            say(f"delete group: {err(error)}")
    for member in state.get("members", {}).values():
        for _ in range(30):
            try:
                rds.delete_db_cluster(DBClusterIdentifier=member["cluster"], SkipFinalSnapshot=True)
                break
            except ClientError as error:
                if "NotFound" in error.response["Error"]["Code"]:
                    break
                last = err(error)
                time.sleep(20)
        else:
            say(f"delete cluster {member['cluster']}: {last}")
    start = time.monotonic()
    while time.monotonic() - start < 1800:
        clusters = [c for c in rds.describe_db_clusters()["DBClusters"] if c["DBClusterIdentifier"].startswith(PREFIX)]
        try:
            groups = [g for g in rds.describe_db_cluster_groups()["DBClusterGroups"] if g["DBClusterGroupIdentifier"].startswith(PREFIX)]
        except ClientError:
            groups = []
        if not clusters and not groups:
            break
        time.sleep(15)
    say(f"clusters and group gone after {time.monotonic() - start:.0f} s")
    if state.get("jump"):
        ec2.terminate_instances(InstanceIds=[state["jump"]])
        ec2.get_waiter("instance_terminated").wait(InstanceIds=[state["jump"]])
    for call in (lambda: ec2.delete_key_pair(KeyName=f"{PREFIX}-key"), lambda: rds.delete_db_subnet_group(DBSubnetGroupName=f"{PREFIX}-subnets")):
        try:
            call()
        except ClientError as error:
            if "NotFound" not in error.response["Error"]["Code"]:
                say(err(error))
    vpc = state.get("vpc")
    if vpc:
        for _ in range(40):
            endpoints = [e for e in ec2.describe_vpc_endpoints(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["VpcEndpoints"] if e["State"] != "deleted"]
            enis = ec2.describe_network_interfaces(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["NetworkInterfaces"]
            if not endpoints and not enis:
                break
            time.sleep(15)
        else:
            say(f"still in the VPC: endpoints {[(e['VpcEndpointId'], e['State'], e.get('RequesterManaged')) for e in endpoints]}, network interfaces {[(n['NetworkInterfaceId'], n.get('Description', '')[:50]) for n in enis]}")
        steps = [lambda: ec2.delete_security_group(GroupId=state["sg"])]
        steps += [lambda s=s: ec2.delete_subnet(SubnetId=s) for s in state.get("subnets", [])]
        steps += [lambda: ec2.detach_internet_gateway(InternetGatewayId=state["igw"], VpcId=vpc), lambda: ec2.delete_internet_gateway(InternetGatewayId=state["igw"]), lambda: ec2.delete_vpc(VpcId=vpc)]
        for step in steps:
            for _ in range(12):
                try:
                    step()
                    break
                except ClientError as error:
                    code = error.response["Error"]["Code"]
                    if "NotFound" in code or code == "Gateway.NotAttached":
                        break
                    last = err(error)
                    time.sleep(10)
            else:
                say(f"network cleanup: {last}")
    for path in (SECRETS, pathlib.Path("key"), pathlib.Path("key.pub")):
        path.unlink(missing_ok=True)
    clusters = [c for c in rds.describe_db_clusters()["DBClusters"] if c["DBClusterIdentifier"].startswith(PREFIX)]
    instances = [i for i in rds.describe_db_instances()["DBInstances"] if i["DBInstanceIdentifier"].startswith(PREFIX)]
    try:
        groups = [g for g in rds.describe_db_cluster_groups()["DBClusterGroups"] if g["DBClusterGroupIdentifier"].startswith(PREFIX)]
    except ClientError:
        groups = []
    vpcs = ec2.describe_vpcs(Filters=[{"Name": "tag:Name", "Values": [f"{PREFIX}-vpc"]}])["Vpcs"]
    hosts = [i for r in ec2.describe_instances(Filters=[{"Name": "tag:Name", "Values": [f"{PREFIX}-jump"]}, {"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}])["Reservations"] for i in r["Instances"]]
    endpoints = [e for e in ec2.describe_vpc_endpoints()["VpcEndpoints"] if e.get("VpcId") == vpc and e["State"] != "deleted"]
    snaps = [s for s in rds.describe_db_cluster_snapshots()["DBClusterSnapshots"] if PREFIX in s["DBClusterSnapshotIdentifier"]]
    lab_secrets = [s for s in sm.list_secrets().get("SecretList", []) if any(t.get("Value", "").startswith("arn:aws:rds") and PREFIX in t.get("Value", "") for t in s.get("Tags", []))]
    say(f"teardown {now()}: groups {len(groups)}, clusters {len(clusters)}, instances {len(instances)}, jump hosts {len(hosts)}, VPCs {len(vpcs)}, VPC endpoints {len(endpoints)}, snapshots {len(snaps)}, secrets {len(lab_secrets)}")


STEPS = {"shape": shape, "net": net, "group": group_step, "members": members, "tunnel": tunnel, "route": route,
         "latency": latency, "move": move, "moveback": moveback, "status": status, "teardown": teardown}

if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in STEPS:
        sys.exit(f"usage: lab.py {'|'.join(STEPS)}")
    STEPS[step]()
