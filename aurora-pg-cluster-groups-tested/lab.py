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
    return psycopg.connect(host="127.0.0.1", port=PORTS[target], user=user, password=password, dbname=("postgres_dbclustergroup" if target == "router" and database == "postgres" else database),
                           sslmode="require" if tls else "disable", connect_timeout=15, autocommit=autocommit)


def q(conn, sql: str, args=None):
    with conn.cursor() as cursor:
        cursor.execute(sql, args)
        return cursor.fetchall() if cursor.description else cursor.statusmessage


def cols(conn, sql: str):
    with conn.cursor() as cursor:
        cursor.execute(sql)
        return [d.name for d in cursor.description]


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


def seed() -> None:
    """Two tenant databases, one per member, and matching users. Direct connections to the members."""
    say(f"== seed {now()}")
    for name, tenant, marker in (("m1", "tenant_a", "served by m1"), ("m2", "tenant_b", "served by m2")):
        admin = db(name)
        for statement in (f"create database {tenant}", "create database ghost_on_m2" if name == "m2" else "select 1",
                          f"create role app_user login password '{secret('app')}'"):
            attempt(f"[{name}] {statement.split(' password')[0]}", lambda statement=statement: q(admin, statement))
        tenant_conn = db(name, database=tenant)
        for statement in ("create table if not exists customers (id int primary key, name text not null, note varchar(20))",
                          f"insert into customers values (1, '{marker}', 'a'), (2, 'second', 'b'), (3, 'third', 'c') on conflict do nothing",
                          "grant select, insert, update, delete on customers to app_user",
                          f"grant connect on database {tenant} to app_user"):
            attempt(f"[{name}/{tenant}] {statement[:70]}", lambda statement=statement: q(tenant_conn, statement))
    attempt("[m1] role groupadmin exists on the member", lambda: q(db("m1"), "select rolname from pg_roles where rolname in ('groupadmin', 'app_user', 'labadmin') order by 1"))


def route() -> None:
    state = load()
    say(f"== route {now()}")
    admin = db("router")
    for table in ("member_cluster_mappings", "data_mappings", "router_users", "routing_rules", "scaleout_tables", "collocations", "session_pins", "routing_functions"):
        attempt(f"columns of dbclustergroup_sys.{table}", lambda table=table: cols(admin, f"select * from dbclustergroup_sys.{table} limit 0"))
    model = rds.meta.service_model.operation_model("ModifyDBClusterGroup").input_shape
    say(f"ModifyDBClusterGroup input: {json.dumps({k: v.type_name for k, v in model.members.items()})}")
    rec = model.members.get("RoutingEndpointConfiguration")
    if rec is not None:
        say(f"RoutingEndpointConfiguration members: {json.dumps({k: v.type_name for k, v in rec.members.items()})}")
    aliases = dict((c, a) for a, c in q(admin, "select * from dbclustergroup_sys.member_cluster_mappings"))
    a1, a2 = aliases[state["members"]["m1"]["cluster"]], aliases[state["members"]["m2"]["cluster"]]
    ins = "insert into dbclustergroup_sys.data_mappings (cluster_db_name, router_db_name, member_cluster_alias, router_collocation_group) values (%s, %s, %s, %s)"
    for label, args in (("map tenant_a to m1", ("tenant_a", "tenant_a", a1, "cg_tenant_a")), ("map tenant_b to m2", ("tenant_b", "tenant_b", a2, "cg_tenant_b")),
                        ("map a database that does not exist on the member", ("ghost_on_m1", "ghost_on_m1", a1, "cg_ghost")),
                        ("map with an unknown alias", ("tenant_x", "tenant_x", "no-such-member", "cg_x")),
                        ("map tenant_a a second time, to m2", ("tenant_a", "tenant_a", a2, "cg_tenant_a2")),
                        ("map a router name that differs from the member name", ("tenant_b", "tenant_b_alias", a2, "cg_tenant_b_alias"))):
        attempt(label, lambda args=args: q(admin, ins, args))
    attempt("data_mappings", lambda: q(admin, "select * from dbclustergroup_sys.data_mappings"))


def members_users() -> None:
    """The group admin needs a member user of the same name; also a second database split by schema."""
    say(f"== users {now()}")
    for name, schema, marker in (("m1", "s1", "s1 on m1"), ("m2", "s2", "s2 on m2")):
        admin = db(name)
        for statement in (f"create role groupadmin login password '{secret('admin')}'", "grant rds_superuser to groupadmin", "create database appdb"):
            attempt(f"[{name}] {statement.split(' password')[0]}", lambda statement=statement: q(admin, statement))
        conn = db(name, database="appdb")
        for statement in (f"create schema if not exists {schema}", f"create table if not exists {schema}.orders (id int primary key, note text)",
                          f"insert into {schema}.orders values (1, '{marker}') on conflict do nothing", f"grant usage on schema {schema} to app_user", f"grant select on {schema}.orders to app_user"):
            attempt(f"[{name}/appdb] {statement[:60]}", lambda statement=statement: q(conn, statement))
    admin = db("router")
    ins = "insert into dbclustergroup_sys.data_mappings (cluster_db_name, cluster_schema_name, router_db_name, router_schema_name, member_cluster_alias, router_collocation_group) values (%s, %s, %s, %s, %s, %s)"
    attempt("map schema appdb.s1 to m1", lambda: q(admin, ins, ("appdb", "s1", "appdb", "s1", "pgcg-m1", "cg_s1")))
    attempt("map schema appdb.s2 to m2", lambda: q(admin, ins, ("appdb", "s2", "appdb", "s2", "pgcg-m2", "cg_s2")))
    attempt("delete the mapping for the missing database", lambda: q(admin, "delete from dbclustergroup_sys.data_mappings where router_db_name = 'ghost_on_m1'"))
    attempt("data_mappings", lambda: q(admin, "select router_db_name, router_schema_name, member_cluster_alias, router_collocation_group from dbclustergroup_sys.data_mappings"))


def routed() -> None:
    say(f"== routed {now()}")
    admin = db("router")
    who = "select current_database(), aurora_db_instance_identifier(), inet_server_port()"
    for database in ("tenant_a", "tenant_b", "appdb"):
        attempt(f"connect to router database {database} as admin, who serves", lambda database=database: q(db("router", database=database), who))
    try:
        s_conn = db("router", database="appdb")
        for label, sql in (("schema s1 through appdb", "select note, aurora_db_instance_identifier() from s1.orders"), ("schema s2 through appdb", "select note, aurora_db_instance_identifier() from s2.orders"),
                           ("join across the two members", "select a.note, b.note from s1.orders a join s2.orders b using (id)"),
                           ("statement with no table in appdb", "select current_database()"), ("unqualified table in appdb", "select count(*) from orders"),
                           ("search_path then unqualified", "set search_path = s2"), ("unqualified after search_path", "select note from orders")):
            attempt(label, lambda sql=sql: q(s_conn, sql))
        x = db("router", database="appdb", autocommit=False)
        attempt("transaction: write on m1", lambda: q(x, "insert into s1.orders values (10, 'txn')"))
        attempt("transaction: then write on m2", lambda: q(x, "insert into s2.orders values (10, 'txn')"))
        attempt("transaction: commit", lambda: (x.commit(), "commit returned")[1])
        attempt("row 10 on m1 afterwards", lambda: q(db("m1", database="appdb"), "select count(*) from s1.orders where id = 10"))
        attempt("row 10 on m2 afterwards", lambda: q(db("m2", database="appdb"), "select count(*) from s2.orders where id = 10"))
    except Exception as error:  # noqa: BLE001
        say(f"appdb checks: {err(error)}")
    a = db("router", database="tenant_a")
    for label, sql in (("read a mapped table", "select * from customers order by id"),
                       ("catalog query in a mapped database", "select count(*) from pg_class where relname = 'customers'"),
                       ("other tenant by three-part name", "select * from tenant_b.public.customers"),
                       ("session values seen by a routed statement", "select current_setting('transaction_isolation'), current_setting('TimeZone'), current_setting('DateStyle'), current_setting('application_name'), current_user, session_user"),
                       ("TLS between router and member", "select ssl, version, cipher from pg_stat_ssl where pid = pg_backend_pid()"),
                       ("client address seen by the member is the client", "select inet_client_addr() is not null, inet_client_port() is not null"),
                       ("DDL through the router", "create table routed_ddl (id int primary key)"),
                       ("DDL arrived on the member", "select count(*) from pg_class where relname = 'routed_ddl'"),
                       ("42 characters into varchar(20)", "insert into customers values (90, 'long', repeat('x', 42))"),
                       ("temporary table", "create temporary table t_tmp (id int)"),
                       ("temporary table still there in the next statement", "select count(*) from t_tmp"),
                       ("session SET", "set application_name = 'routed-app'"),
                       ("session SET visible in the next statement", "show application_name"),
                       ("advisory lock", "select pg_advisory_lock(42)"),
                       ("LISTEN", "listen lab_channel"),
                       ("server-side cursor outside a transaction", "declare c cursor with hold for select 1")):
        attempt(label, lambda sql=sql: q(a, sql))
    pids = [q(a, "select pg_backend_pid()")[0][0] for _ in range(6)]
    say(f"backend pids for six autocommit statements on one router connection: {len(set(pids))} distinct")
    b = db("router", database="tenant_a")
    say(f"second router connection shares a backend with the first: {q(b, 'select pg_backend_pid()')[0][0] in set(pids)}")
    attempt("member sessions from the router (pg_stat_activity on m1)", lambda: q(db("m1"), "select usename, application_name, count(*) from pg_stat_activity where datname = 'tenant_a' group by 1, 2 order by 1, 2"))
    t = db("router", database="tenant_a", autocommit=False)
    attempt("transaction: insert", lambda: q(t, "insert into customers values (50, 'in txn', 't')"))
    attempt("transaction: pid stays the same inside", lambda: len({q(t, "select pg_backend_pid()")[0][0] for _ in range(4)}))
    attempt("transaction: failing statement", lambda: q(t, "select 1/0"))
    attempt("transaction: statement after the failure", lambda: q(t, "select 1"))
    attempt("transaction: commit after a failure", lambda: (t.commit(), "commit returned")[1])
    attempt("row 50 after that commit (direct on m1)", lambda: q(db("m1", database="tenant_a"), "select count(*) from customers where id = 50"))
    import psycopg
    p = db("router", database="tenant_a")
    attempt("server-side prepared statement, run 3 times", lambda: [p.execute("select name from customers where id = %s", (i,), prepare=True).fetchone()[0] for i in (1, 2, 3)])
    attempt("COPY out through the router (not verified in the published run)", lambda: _copy_rows(p))
    attempt("pipeline mode", lambda: _pipeline(p))
    for label, sql in (("create router user app_user", f"create user app_user password '{secret('app')}'"),
                       ("create router user orphan (no member user)", f"create user orphan password '{secret('orphan')}'"),
                       ("router users", "select * from dbclustergroup_sys.router_users")):
        attempt(label.split(" password")[0], lambda sql=sql: q(admin, sql))
    time.sleep(3)
    attempt("app_user through the router", lambda: q(db("router", user="app_user", password=secret("app"), database="tenant_a"), "select current_user, count(*) from customers group by 1"))
    attempt("app_user reads data_mappings", lambda: q(db("router", user="app_user", password=secret("app")), "select count(*) from dbclustergroup_sys.data_mappings"))
    attempt("app_user wrong password", lambda: q(db("router", user="app_user", password="wrong-password", database="tenant_a"), "select 1"))
    attempt("orphan: connect and read", lambda: q(db("router", user="orphan", password=secret("orphan"), database="tenant_a"), "select count(*) from customers"))
    attempt("member sees the routed user as", lambda: q(db("router", user="app_user", password=secret("app"), database="tenant_a"), "select session_user, current_user, inet_client_addr() is null"))


def _copy_rows(conn) -> int:
    with conn.cursor().copy("copy customers to stdout") as copy:
        return sum(1 for _ in copy.rows())


def _pipeline(conn) -> str:
    with conn.pipeline():
        c1 = conn.execute("select 1")
        c2 = conn.execute("select count(*) from customers")
    return f"{c1.fetchone()[0]}, {c2.fetchone()[0]}"


def latency() -> None:
    say(f"== latency {now()}")
    for label, conn in (("direct to the member", db("m1", database="tenant_a")), ("through the routing endpoint", db("router", database="tenant_a"))):
        for _ in range(50):
            q(conn, "select name from customers where id = 1")
        samples = []
        for i in range(1000):
            start = time.perf_counter()
            q(conn, "select name from customers where id = %s", (1 + i % 3,))
            samples.append((time.perf_counter() - start) * 1000)
        samples.sort()
        say(f"{label}: p50 {samples[499]:.2f} ms, p95 {samples[949]:.2f} ms, p99 {samples[989]:.2f} ms, mean {statistics.fmean(samples):.2f} ms")
    for label, target in (("direct", "m1"), ("router", "router")):
        times = []
        for _ in range(20):
            start = time.perf_counter()
            db(target, database="tenant_a").close()
            times.append((time.perf_counter() - start) * 1000)
        times.sort()
        say(f"connect + TLS + auth, {label}: median {times[10]:.0f} ms, max {times[-1]:.0f} ms")


def passthrough() -> None:
    state = load()
    say(f"== passthrough {now()}")
    start = time.monotonic()
    for attempt_args in ({"RoutingEndpointConfiguration": {"Parameters": {"enable_direct_passthrough": "1"}}},):
        try:
            rds.modify_db_cluster_group(DBClusterGroupIdentifier=state["group"], **attempt_args)
            say(f"modify accepted with {json.dumps(attempt_args)}")
            break
        except Exception as error:  # noqa: BLE001
            say(f"modify with {json.dumps(attempt_args)}: {err(error)}")
    seen = []
    while time.monotonic() - start < 1500:
        g = group(state)
        value = g.get("RoutingEndpointConfigurationInfo", {}).get("Parameters", {}).get("enable_direct_passthrough")
        mark = f"{g['Status']}/{g.get('RoutingEndpointConfigurationInfo', {}).get('Status')}/{value}"
        if not seen or seen[-1].split("@")[0] != mark:
            seen.append(f"{mark}@{time.monotonic() - start:.0f}s")
        if g["Status"] == "available" and time.monotonic() - start > 45:
            break
        time.sleep(15)
    say(f"group states after the change: {seen}")


def passcheck() -> None:
    say(f"== passcheck {now()}")
    who = "select current_database(), aurora_db_instance_identifier()"
    for database in ("tenant_a", "tenant_b", "postgres", "postgres_dbclustergroup"):
        attempt(f"connect to {database}", lambda database=database: q(db("router", database=database), who))
    a = db("router", database="tenant_a")
    for label, sql in (("catalog query", "select count(*) from pg_class where relname = 'customers'"), ("temporary table", "create temporary table t_tmp (id int)"),
                       ("temporary table next statement", "select count(*) from t_tmp"), ("session SET", "set application_name = 'pass'"), ("SET visible", "show application_name"),
                       ("advisory lock", "select pg_advisory_lock(42)"), ("LISTEN", "listen lab_channel"), ("data_mappings readable", "select count(*) from dbclustergroup_sys.data_mappings")):
        attempt(label, lambda sql=sql: q(a, sql))
    say(f"backend pids for six statements: {len({q(a, 'select pg_backend_pid()')[0][0] for _ in range(6)})} distinct")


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
         "seed": seed, "route": route, "users": members_users, "routed": routed, "latency": latency, "passthrough": passthrough, "passcheck": passcheck,
         "sql": sql, "status": status, "count": lambda: say(counts()), "teardown": teardown}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in STEPS:
        sys.exit(f"usage: lab.py {'|'.join(STEPS)}")
    STEPS[sys.argv[1]]()
