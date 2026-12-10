#!/usr/bin/env python3
"""Lab for database branching on Amazon Aurora PostgreSQL (preview).

Creates one small Aurora PostgreSQL cluster, seeds it, and measures what the documentation leaves open:
how long a branch takes to create, what point in time it reflects, whether parent and branch see each
other's later writes, what a branch inherits, nesting and TTL limits, pause and resume, and what happens
to branches when the parent is deleted. Everything it creates is removed by `teardown`.

Run each step from AWS CloudShell (or anywhere with credentials and network access to the cluster):

    pip install --user -U boto3 "psycopg[binary]"
    python3 lab.py setup        # about 10 minutes; creates the cluster
    python3 lab.py seed
    python3 lab.py branch       # create branches, time them, inspect the API
    python3 lab.py isolation
    python3 lab.py limits
    python3 lab.py auth
    python3 lab.py pause        # waits for the idle branch to pause, then times a resume
    python3 lab.py status
    python3 lab.py teardown

State is kept in ./state.json. Output is appended to ./run.txt with account IDs, addresses and host
names masked. The master password is managed by Secrets Manager and is never printed.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys
import time
import urllib.request

import boto3
from botocore.exceptions import ClientError

REGION = "eu-central-1"
PREFIX = "brlab"
HERE = pathlib.Path(__file__).resolve().parent
STATE = HERE / "state.json"
RUN = HERE / "run.txt"
rds = boto3.client("rds", region_name=REGION)
ec2 = boto3.client("ec2", region_name=REGION)
cw = boto3.client("cloudwatch", region_name=REGION)
sm = boto3.client("secretsmanager", region_name=REGION)


def load() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(state: dict) -> None:
    STATE.write_text(json.dumps(state, indent=1, default=str))


def mask(text: str) -> str:
    text = re.sub(r"\b\d{12}\b", "<account>", text)
    text = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "<ip>", text)
    text = re.sub(r"[a-z0-9-]+\.(?:cluster-|branch-)?[a-z0-9]+\.[a-z0-9-]+\.rds\.amazonaws\.com", lambda m: mask_host(m.group(0)), text)
    return text


def mask_host(host: str) -> str:
    parts = host.split(".")
    parts[1] = re.sub(r"[a-z0-9]{8,}$", "<id>", parts[1])
    return ".".join(parts)


def say(line: str = "") -> None:
    line = mask(str(line))
    print(line, flush=True)
    with RUN.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%H:%M:%S")


def err(error: Exception) -> str:
    if isinstance(error, ClientError):
        e = error.response["Error"]
        return f"{e.get('Code')}: {e.get('Message')}"
    return f"{type(error).__name__}: {str(error).splitlines()[0] if str(error) else ''}"


# ---------------------------------------------------------------- connections

def password(state: dict) -> str:
    return json.loads(sm.get_secret_value(SecretId=state["secret_arn"])["SecretString"])["password"]


def connect(host: str, state: dict, *, user: str = "postgres", token: str | None = None, timeout: int = 10):
    import psycopg
    return psycopg.connect(host=host, port=5432, dbname="postgres", user=user,
                           password=token or password(state), sslmode="require",
                           connect_timeout=timeout, autocommit=True)


def sq(*parts: str) -> str:
    """Join SQL fragments with single quotes: sq("where a = ", "x", "") gives where a = 'x'."""
    return "'".join(parts)


def q(conn, sql: str, params=None):
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None


def timed_connect(host: str, state: dict, attempts: int = 60, pause: float = 2.0):
    """Seconds until the first statement succeeds, and the connection."""
    start = time.monotonic()
    last = None
    for _ in range(attempts):
        try:
            conn = connect(host, state)
            q(conn, "select 1")
            return time.monotonic() - start, conn
        except Exception as error:  # noqa: BLE001  (connection refused, timeout, starting up)
            last = error
            time.sleep(pause)
    raise RuntimeError(f"no connection after {attempts} attempts: {err(last)}")


# ---------------------------------------------------------------- branches

def shape(operation: str) -> None:
    model = rds.meta.service_model.operation_model(operation)
    members = lambda s: {k: v.type_name for k, v in s.members.items()} if s is not None else {}
    say(f"{operation} input:  {members(model.input_shape)}")
    out = model.output_shape
    say(f"{operation} output: {members(out)}")
    for name, member in (out.members.items() if out is not None else []):
        if member.type_name == "structure":
            say(f"  {name}: {members(member)}")
        if member.type_name == "list" and member.member.type_name == "structure":
            say(f"  {name}[]: {members(member.member)}")


def branches(state: dict) -> list[dict]:
    found, token = [], None
    while True:
        kw = {"Filters": [{"Name": "source-db-cluster-identifier", "Values": [state["cluster"]]}]}
        if token:
            kw["Marker"] = token
        try:
            page = rds.describe_branches(**kw)
        except ClientError:
            page = rds.describe_branches()
        key = next((k for k, v in page.items() if isinstance(v, list)), None)
        found += page.get(key, []) if key else []
        token = page.get("Marker")
        if not token:
            return found


def get_branch(state: dict, name: str) -> dict | None:
    return next((b for b in branches(state) if b.get("BranchName") == name), None)


def field(branch: dict, *names):
    for name in names:
        value = branch.get(name)
        if isinstance(value, dict):
            value = value.get("Address") or value.get("Endpoint")
        if value:
            return value
    return None


def create_branch(state: dict, name: str, **extra) -> dict:
    kw = {"BranchName": name, "SourceDBClusterIdentifier": state["cluster"],
          "Tags": [{"Key": "purpose", "Value": "blogtest"}]}
    kw.update(extra)
    response = rds.create_branch(**kw)
    return next((v for v in response.values() if isinstance(v, dict) and "BranchName" in v), response)


def wait_branch(state: dict, name: str, timeout: int = 900) -> tuple[dict, float, list[str]]:
    start, seen = time.monotonic(), []
    while time.monotonic() - start < timeout:
        b = get_branch(state, name)
        status = (b or {}).get("Status", "absent")
        if not seen or seen[-1].split("@")[0] != status:
            seen.append(f"{status}@{time.monotonic() - start:.0f}s")
        if b and status.lower() in ("available", "active") and field(b, "Endpoint", "EndpointAddress"):
            return b, time.monotonic() - start, seen
        time.sleep(3)
    raise RuntimeError(f"branch {name} not available after {timeout}s: {seen}")


def show(branch: dict) -> str:
    keep = {k: v for k, v in branch.items() if k not in ("TagList", "Tags")}
    return json.dumps(keep, default=str)


# ---------------------------------------------------------------- steps

def setup() -> None:
    state = load()
    say(f"== setup {now()} UTC, Region {REGION}, boto3 {boto3.__version__}")
    versions = rds.describe_db_engine_versions(Engine="aurora-postgresql")["DBEngineVersions"]
    v17 = sorted((v["EngineVersion"] for v in versions if v["EngineVersion"].startswith("17.")),
                 key=lambda s: [int(x) if x.isdigit() else 0 for x in re.split(r"[.-]", s)])
    say(f"Aurora PostgreSQL 17 versions offered: {v17}")
    state["engine_version"] = v17[-1]
    vpc = ec2.describe_vpcs(Filters=[{"Name": "is-default", "Values": ["true"]}])["Vpcs"][0]["VpcId"]
    subnets = [s["SubnetId"] for s in ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["Subnets"]]
    my_ip = urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10).read().decode().strip()
    if state.get("cluster") == f"{PREFIX}-parent":
        # First attempt used StorageEncrypted=True (aws/rds KMS key); CreateBranch refused it. Keep it for the record.
        state.update(kms_cluster=state.pop("cluster"), kms_instance=state.pop("instance"))
        for key in ("host", "secret_arn", "resource_id"):
            state.pop(key, None)
    state.update(vpc=vpc, cluster=f"{PREFIX}-main", instance=f"{PREFIX}-main-1", subnet_group=f"{PREFIX}-subnets")
    save(state)
    if "sg" in state:
        try:
            ec2.authorize_security_group_ingress(GroupId=state["sg"], IpPermissions=[{"IpProtocol": "tcp", "FromPort": 5432, "ToPort": 5432, "IpRanges": [{"CidrIp": f"{my_ip}/32", "Description": "lab client"}]}])
        except ClientError as error:
            if "Duplicate" not in error.response["Error"]["Code"]:
                raise
    if "sg" not in state:
        sg = ec2.create_security_group(GroupName=f"{PREFIX}-sg", Description="branching lab: PostgreSQL from the lab client only", VpcId=vpc)["GroupId"]
        ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[{"IpProtocol": "tcp", "FromPort": 5432, "ToPort": 5432, "IpRanges": [{"CidrIp": f"{my_ip}/32", "Description": "lab client"}]}])
        state["sg"] = sg
        save(state)
    try:
        rds.create_db_subnet_group(DBSubnetGroupName=state["subnet_group"], DBSubnetGroupDescription="branching lab", SubnetIds=subnets)
    except ClientError as error:
        if error.response["Error"]["Code"] != "DBSubnetGroupAlreadyExists":
            raise
    start = time.monotonic()
    try:
        rds.create_db_cluster(
            DBClusterIdentifier=state["cluster"], Engine="aurora-postgresql", EngineVersion=state["engine_version"],
            MasterUsername="postgres", ManageMasterUserPassword=True,
            EnableIAMDatabaseAuthentication=True, DBSubnetGroupName=state["subnet_group"],
            VpcSecurityGroupIds=[state["sg"]], BackupRetentionPeriod=1, DeletionProtection=False,
            ServerlessV2ScalingConfiguration={"MinCapacity": 0.5, "MaxCapacity": 4},
            Tags=[{"Key": "purpose", "Value": "blogtest"}])
        rds.create_db_instance(DBInstanceIdentifier=state["instance"], DBClusterIdentifier=state["cluster"],
                               Engine="aurora-postgresql", DBInstanceClass="db.serverless", PubliclyAccessible=True)
    except ClientError as error:
        if "AlreadyExists" not in error.response["Error"]["Code"]:
            raise
    say(f"cluster requested {now()}, engine {state['engine_version']}, Serverless v2 0.5 to 4 ACU, no encryption arguments, IAM auth on")
    rds.get_waiter("db_instance_available").wait(DBInstanceIdentifier=state["instance"], WaiterConfig={"Delay": 20, "MaxAttempts": 90})
    cluster = rds.describe_db_clusters(DBClusterIdentifier=state["cluster"])["DBClusters"][0]
    state.update(host=cluster["Endpoint"], secret_arn=cluster["MasterUserSecret"]["SecretArn"], resource_id=cluster["DbClusterResourceId"])
    save(state)
    say(f"cluster and instance available after {time.monotonic() - start:.0f} s; endpoint {state['host']}")
    say(f"encryption as created: StorageEncrypted {cluster.get('StorageEncrypted')}, StorageEncryptionType {cluster.get('StorageEncryptionType')}, KmsKeyId {'set' if cluster.get('KmsKeyId') else 'none'}")
    seconds, conn = timed_connect(state["host"], state)
    say(f"connected in {seconds:.1f} s: {q(conn, 'select version()')[0][0][:60]}")


def seed() -> None:
    state = load()
    conn = connect(state["host"], state)
    say(f"== seed {now()}")
    start = time.monotonic()
    q(conn, "drop table if exists orders; drop table if exists customers")
    q(conn, "create table customers (id int primary key, email text not null, country text not null, created_at timestamptz not null default now())")
    q(conn, "insert into customers select g, 'user' || g || '@example.test', (array['IE','DE','IN','US','FR'])[1 + g % 5] from generate_series(1, 200000) g")
    q(conn, "create table orders (id bigint primary key, customer_id int not null references customers(id), status text not null, total numeric(10,2) not null, note text, created_at timestamptz not null default now())")
    q(conn, "insert into orders select g, 1 + g % 200000, (array['new','paid','shipped','refunded'])[1 + g % 4], round((random() * 500)::numeric, 2), repeat(md5(g::text), 6) from generate_series(1, 3000000) g")
    q(conn, "create index orders_customer_idx on orders (customer_id)")
    q(conn, "analyze")
    for role in ("app_ro", "lab_iam"):
        q(conn, f"do $$ begin if not exists (select from pg_roles where rolname = '{role}') then create role {role} login; end if; end $$")
    q(conn, "grant select on customers, orders to app_ro; grant rds_iam to lab_iam; grant select on customers to lab_iam")
    q(conn, "create table if not exists lab_marker (label text primary key, at timestamptz not null default clock_timestamp())")
    size = q(conn, "select pg_size_pretty(pg_database_size('postgres')), (select count(*) from orders), (select count(*) from customers)")[0]
    say(f"seeded in {time.monotonic() - start:.0f} s: database {size[0]}, {size[1]:,} orders, {size[2]:,} customers")
    say(f"extensions: {q(conn, 'select extname, extversion from pg_extension order by 1')}")


def kms() -> None:
    """CreateBranch on a cluster encrypted with the aws/rds KMS key (StorageEncrypted=True, no key named)."""
    state = load()
    say(f"== kms {now()}")
    name = state.get("kms_cluster")
    if not name:
        say("no KMS-encrypted cluster in state")
        return
    cluster = rds.describe_db_clusters(DBClusterIdentifier=name)["DBClusters"][0]
    key = boto3.client("kms", region_name=REGION).describe_key(KeyId=cluster["KmsKeyId"])["KeyMetadata"]
    say(f"{name}: StorageEncrypted {cluster.get('StorageEncrypted')}, StorageEncryptionType {cluster.get('StorageEncryptionType')}, key manager {key.get('KeyManager')}, key description '{key.get('Description')}'")
    try:
        rds.create_branch(BranchName="k1", SourceDBClusterIdentifier=name, TtlSeconds=3600)
        say("create_branch on the KMS-encrypted cluster: accepted")
    except ClientError as error:
        say(f"create_branch on the KMS-encrypted cluster: {err(error)}")


def branch() -> None:
    state = load()
    say(f"== branch {now()}")
    for op in ("CreateBranch", "DescribeBranches", "DeleteBranch"):
        try:
            shape(op)
        except Exception as error:  # noqa: BLE001
            say(f"{op}: not in this SDK ({err(error)})")
    parent = connect(state["host"], state)
    q(parent, "insert into lab_marker(label) values ('before-b1') on conflict do nothing")
    time.sleep(2)
    t0 = dt.datetime.now(dt.timezone.utc)
    start = time.monotonic()
    created = create_branch(state, "b1", TtlSeconds=4 * 3600, ScalingConfiguration={"MaxCapacity": 2, "SecondsUntilAutoPause": 300})
    say(f"create_branch b1 returned in {time.monotonic() - start:.1f} s at {now()}: {show(created)}")
    q(parent, "insert into lab_marker(label) values ('after-create-call-b1') on conflict do nothing")
    b, seconds, seen = wait_branch(state, "b1")
    say(f"b1 usable per API after {seconds:.0f} s; states {seen}")
    say(f"describe b1: {show(b)}")
    host = field(b, "Endpoint", "EndpointAddress")
    state.setdefault("branches", {})["b1"] = {"host": host, "arn": b.get("BranchArn"), "created": str(t0)}
    save(state)
    try:
        c_seconds, conn = timed_connect(host, state)
        say(f"b1 first statement {c_seconds:.1f} s after the API said available")
        say(f"b1 markers: {q(conn, 'select label, at from lab_marker order by at')}")
        say(f"b1 counts: {q(conn, 'select (select count(*) from orders), (select count(*) from customers)')[0]}; version {q(conn, 'show server_version')[0][0]}")
        say(f"b1 roles: {[r[0] for r in q(conn, sq('select rolname from pg_roles where rolname in (', 'app_ro', ',', 'lab_iam', ') order by 1'))]}")
        say(f"b1 settings: max_connections {q(conn, 'show max_connections')[0][0]}, shared_buffers {q(conn, 'show shared_buffers')[0][0]}, in recovery {q(conn, 'select pg_is_in_recovery()')[0][0]}")
    except Exception as error:  # noqa: BLE001
        say(f"b1 connection failed: {err(error)}")
    # Three more at once: is creation time independent of data size and of each other?
    start = time.monotonic()
    names = ["b2", "b3", "b4"]
    for name in names:
        try:
            create_branch(state, name, TtlSeconds=3600 if name == "b4" else 3 * 3600, ScalingConfiguration={"MaxCapacity": 2, "SecondsUntilAutoPause": 300})
        except ClientError as error:
            say(f"create {name}: {err(error)}")
    for name in names:
        try:
            b, _, seen = wait_branch(state, name)
            state["branches"][name] = {"host": field(b, "Endpoint", "EndpointAddress"), "arn": b.get("BranchArn")}
            say(f"{name} available {time.monotonic() - start:.0f} s after the three create calls; states {seen}")
        except Exception as error:  # noqa: BLE001
            say(f"{name}: {err(error)}")
    save(state)


def cut() -> None:
    """Where in time does a branch start? Write a tick to the parent every 0.5 s while a branch is created."""
    import threading
    state = load()
    say(f"== cut {now()}")
    parent = connect(state["host"], state)
    q(parent, "create table if not exists lab_tick (n int primary key, at timestamptz not null default clock_timestamp())")
    q(parent, "truncate lab_tick")
    stop, counter = threading.Event(), [0]

    def ticker() -> None:
        conn = connect(state["host"], state)
        while not stop.is_set():
            counter[0] += 1
            q(conn, "insert into lab_tick(n) values (%s)", (counter[0],))
            time.sleep(0.5)

    thread = threading.Thread(target=ticker, daemon=True)
    thread.start()
    time.sleep(5)
    called = q(parent, "select clock_timestamp()")[0][0]
    create_branch(state, "b5", TtlSeconds=3600, ScalingConfiguration={"MaxCapacity": 2, "SecondsUntilAutoPause": 300})
    returned = q(parent, "select clock_timestamp()")[0][0]
    b, seconds, seen = wait_branch(state, "b5")
    available = q(parent, "select clock_timestamp()")[0][0]
    time.sleep(5)
    stop.set()
    thread.join(timeout=5)
    state["branches"]["b5"] = {"host": field(b, "Endpoint", "EndpointAddress"), "arn": b.get("BranchArn")}
    save(state)
    _, conn = timed_connect(state["branches"]["b5"]["host"], state)
    last_n, last_at = q(conn, "select n, at from lab_tick order by n desc limit 1")[0]
    total = q(parent, "select count(*) from lab_tick")[0][0]
    say(f"create call sent {called:%H:%M:%S.%f}, returned {returned:%H:%M:%S.%f}, API said available {available:%H:%M:%S.%f} ({seconds:.0f} s, states {seen})")
    say(f"parent wrote {total} ticks; last tick on the branch is n={last_n} at {last_at:%H:%M:%S.%f}: {(last_at - returned).total_seconds():+.1f} s after the create call returned, {(available - last_at).total_seconds():.1f} s before the API said available")
    say(f"BranchCreateTime in the API: {b.get('BranchCreateTime')}")


def isolation() -> None:
    state = load()
    say(f"== isolation {now()}")
    parent = connect(state["host"], state)
    b1 = connect(state["branches"]["b1"]["host"], state)
    before = q(parent, "select count(*), sum(total), md5(string_agg(id::text, ',' order by id)) from orders where id <= 50000")[0]
    q(parent, "insert into lab_marker(label) values ('parent-after-b1') on conflict do nothing")
    q(parent, "insert into orders (id, customer_id, status, total) values (9000001, 1, 'new', 1.00) on conflict do nothing")
    say(f"parent wrote a marker and order 9000001; b1 sees marker: {q(b1, sq('select count(*) from lab_marker where label = ', 'parent-after-b1', ''))[0][0]}, order: {q(b1, 'select count(*) from orders where id = 9000001')[0][0]}")
    start = time.monotonic()
    q(b1, "alter table orders add column region text default 'eu'")
    t_alter = time.monotonic() - start
    start = time.monotonic()
    q(b1, "update orders set status = 'migrated' where id % 4 = 0")
    t_update = time.monotonic() - start
    q(b1, "drop table lab_marker")
    q(b1, "create table branch_only (id int primary key); insert into branch_only values (1)")
    say(f"on b1: add column {t_alter:.2f} s; update of 750,000 rows {t_update:.1f} s; dropped lab_marker; created branch_only")
    after = q(parent, "select count(*), sum(total), md5(string_agg(id::text, ',' order by id)) from orders where id <= 50000")[0]
    cols = [r[0] for r in q(parent, "select column_name from information_schema.columns where table_name = 'orders' order by ordinal_position")]
    say(f"parent unchanged: checksum equal {before == after}; columns {cols}; migrated rows {q(parent, sq('select count(*) from orders where status = ', 'migrated', ''))[0][0]}; lab_marker rows {q(parent, 'select count(*) from lab_marker')[0][0]}; branch_only exists {q(parent, sq('select to_regclass(', 'branch_only', ') is not null'))[0][0]}")
    b2 = connect(state["branches"]["b2"]["host"], state)
    say(f"sibling b2 unchanged: columns {len(q(b2, sq('select 1 from information_schema.columns where table_name = ', 'orders', '')))}, migrated rows {q(b2, sq('select count(*) from orders where status = ', 'migrated', ''))[0][0]}")
    for label, conn in (("parent", parent), ("b1", b1), ("b2", b2)):
        say(f"{label}: database size {q(conn, sq('select pg_size_pretty(pg_database_size(', 'postgres', '))'))[0][0]}")
    # A role created on the parent after branching: does an existing branch get it? (Parameters are said to follow.)
    q(parent, "do $$ begin if not exists (select from pg_roles where rolname = 'late_role') then create role late_role; end if; end $$")
    say(f"role created on parent after branching visible on b1: {q(b1, sq('select count(*) from pg_roles where rolname = ', 'late_role', ''))[0][0]}")


def limits() -> None:
    state = load()
    say(f"== limits {now()}")
    def attempt(label: str, **kw):
        name = kw.pop("name")
        try:
            created = create_branch(state, name, **kw)
            say(f"{label}: ACCEPTED {show(created)}")
            state.setdefault("extra", []).append(name)
            save(state)
        except Exception as error:  # noqa: BLE001
            say(f"{label}: {err(error)}")
    attempt("TTL 30 minutes", name="t-short", TtlSeconds=1800)
    attempt("TTL 91 days", name="t-long", TtlSeconds=91 * 86400)
    attempt("no TTL given", name="t-none")
    attempt("MaxCapacity 128", name="t-big", TtlSeconds=3600, ScalingConfiguration={"MaxCapacity": 128})
    attempt("duplicate name b1", name="b1", TtlSeconds=3600)
    attempt("child of b1 with its own TTL (2 h)", name="b1-child-ttl", SourceBranchName="b1", TtlSeconds=2 * 3600)
    attempt("child of b1 without a TTL", name="b1-child", SourceBranchName="b1")
    attempt("child of b4 without a TTL", name="b4-child", SourceBranchName="b4")
    time.sleep(5)
    try:
        b, seconds, seen = wait_branch(state, "b1-child")
        state["branches"]["b1-child"] = {"host": field(b, "Endpoint", "EndpointAddress"), "arn": b.get("BranchArn")}
        save(state)
        conn = connect(state["branches"]["b1-child"]["host"], state)
        say(f"b1-child available after {seconds:.0f} s; sees b1's changes: branch_only {q(conn, 'select count(*) from branch_only')[0][0]}, migrated {q(conn, sq('select count(*) from orders where status = ', 'migrated', ''))[0][0]}")
        attempt("grandchild of b1-child", name="b1-grandchild", SourceBranchName="b1-child")
    except Exception as error:  # noqa: BLE001
        say(f"b1-child: {err(error)}")
    for b in branches(state):
        say(f"branch {b.get('BranchName')}: {show({k: v for k, v in b.items() if k in ('Status', 'TtlSeconds', 'BranchExpiryTime', 'BranchCreateTime', 'ScalingConfiguration')})} source {str(b.get('SourceArn', '')).split(':')[-2]}")


def auth() -> None:
    state = load()
    say(f"== auth {now()}")
    host = state["branches"]["b2"]["host"]
    for label, target in (("parent", state["host"]), ("b2", host)):
        try:
            token = rds.generate_db_auth_token(DBHostname=target, Port=5432, DBUsername="lab_iam", Region=REGION)
            conn = connect(target, state, user="lab_iam", token=token)
            say(f"IAM database authentication as lab_iam on {label}: OK, current_user {q(conn, 'select current_user')[0][0]}, customers readable {q(conn, 'select count(*) from customers')[0][0]:,}")
            try:
                q(conn, "select count(*) from orders")
                say(f"  lab_iam can read orders on {label} (not granted on the parent)")
            except Exception as error:  # noqa: BLE001
                say(f"  lab_iam on {label}, ungranted table: {err(error)}")
        except Exception as error:  # noqa: BLE001
            say(f"IAM database authentication on {label}: {err(error)}")
    try:
        conn = connect(host, state)
        say(f"master user on b2 with the parent's Secrets Manager password: OK ({q(conn, 'select current_user')[0][0]})")
        say(f"b2 ssl: {q(conn, 'select ssl, version from pg_stat_ssl where pid = pg_backend_pid()')}")
    except Exception as error:  # noqa: BLE001
        say(f"master user on b2: {err(error)}")
    metrics = cw.list_metrics(Namespace="AWS/RDS", RecentlyActive="PT3H")["Metrics"]
    dims = sorted({d["Name"] for m in metrics for d in m["Dimensions"]})
    branchy = sorted({m["MetricName"] for m in metrics if any("ranch" in d["Name"] for d in m["Dimensions"])})
    say(f"CloudWatch AWS/RDS dimension names seen: {dims}")
    say(f"metrics with a branch dimension ({len(branchy)}): {branchy[:40]}")


def pause() -> None:
    state = load()
    say(f"== pause {now()}: b3 has not been connected to since it was created (auto-pause after 300 s)")
    host = state["branches"]["b3"]["host"]
    b = get_branch(state, "b3")
    say(f"b3 now: {show({k: v for k, v in (b or {}).items() if k in ('Status', 'ScalingConfiguration', 'Capacity', 'CurrentCapacity')})}")
    for round_no, idle in enumerate((0, 420), 1):
        if idle:
            say(f"  idle for {idle} s ...")
            time.sleep(idle)
            say(f"  b3 status after idling: {(get_branch(state, 'b3') or {}).get('Status')}")
        try:
            seconds, conn = timed_connect(host, state, attempts=90, pause=1.0)
            say(f"round {round_no}: first statement after {seconds:.1f} s (idle {idle} s before)")
            start = time.monotonic()
            q(conn, "select count(*) from orders")
            say(f"  count(*) on 3,000,000 orders {time.monotonic() - start:.1f} s")
            conn.close()
        except Exception as error:  # noqa: BLE001
            say(f"round {round_no}: {err(error)}")


def status() -> None:
    state = load()
    say(f"== status {now()}")
    for b in branches(state):
        say(f"{b.get('BranchName')}: {show({k: v for k, v in b.items() if k not in ('BranchArn', 'Endpoint', 'TagList')})}")
    try:
        events = rds.describe_events(SourceIdentifier=state["cluster"], SourceType="db-cluster", Duration=600)["Events"]
        for e in events[-25:]:
            say(f"event {e['Date']:%H:%M:%S} {e['Message']}")
    except Exception as error:  # noqa: BLE001
        say(f"events: {err(error)}")


def teardown() -> None:
    state = load()
    say(f"== teardown {now()}")
    left = branches(state) if state.get("cluster") else []
    if left and "--keep-branches-first" not in sys.argv:
        # What does Aurora do when the parent is deleted while branches exist?
        try:
            rds.delete_db_instance(DBInstanceIdentifier=state["instance"], SkipFinalSnapshot=True)
            say(f"delete parent instance with {len(left)} branches present: accepted")
        except Exception as error:  # noqa: BLE001
            say(f"delete parent instance with {len(left)} branches present: {err(error)}")
        try:
            rds.delete_db_cluster(DBClusterIdentifier=state["cluster"], SkipFinalSnapshot=True)
            say("delete parent cluster with branches present: accepted")
        except Exception as error:  # noqa: BLE001
            say(f"delete parent cluster with branches present: {err(error)}")
    for b in left:
        try:
            rds.delete_branch(BranchName=b["BranchName"], DBClusterIdentifier=state["cluster"])
        except Exception as error:  # noqa: BLE001
            say(f"delete branch {b.get('BranchName')}: {err(error)}")
    start = time.monotonic()
    while time.monotonic() - start < 900:
        try:
            remaining = branches(state)
        except Exception:  # noqa: BLE001
            remaining = []
        if not remaining:
            break
        time.sleep(10)
    say(f"branches gone after {time.monotonic() - start:.0f} s")
    for call, kw in ((rds.delete_db_instance, {"DBInstanceIdentifier": state.get("instance"), "SkipFinalSnapshot": True}),
                     (rds.delete_db_cluster, {"DBClusterIdentifier": state.get("cluster"), "SkipFinalSnapshot": True}),
                     (rds.delete_db_instance, {"DBInstanceIdentifier": state.get("kms_instance", "none"), "SkipFinalSnapshot": True}),
                     (rds.delete_db_cluster, {"DBClusterIdentifier": state.get("kms_cluster", "none"), "SkipFinalSnapshot": True})):
        try:
            call(**kw)
        except ClientError as error:
            if "NotFound" not in error.response["Error"]["Code"] and "InvalidDBClusterStateFault" not in error.response["Error"]["Code"] and "InvalidDBInstanceState" not in error.response["Error"]["Code"]:
                say(f"{call.__name__}: {err(error)}")
    start = time.monotonic()
    while time.monotonic() - start < 1500:
        if not [c for c in rds.describe_db_clusters()["DBClusters"] if c["DBClusterIdentifier"].startswith(PREFIX)]:
            break
        time.sleep(15)
    for call, kw in ((rds.delete_db_subnet_group, {"DBSubnetGroupName": state.get("subnet_group")}),
                     (ec2.delete_security_group, {"GroupId": state.get("sg")})):
        for _ in range(12):
            try:
                call(**kw)
                break
            except ClientError as error:
                if "NotFound" in error.response["Error"]["Code"]:
                    break
                time.sleep(10)
    clusters = [c["DBClusterIdentifier"] for c in rds.describe_db_clusters()["DBClusters"] if c["DBClusterIdentifier"].startswith(PREFIX)]
    instances = [i["DBInstanceIdentifier"] for i in rds.describe_db_instances()["DBInstances"] if i["DBInstanceIdentifier"].startswith(PREFIX)]
    groups = [g["GroupId"] for g in ec2.describe_security_groups(Filters=[{"Name": "group-name", "Values": [f"{PREFIX}-sg"]}])["SecurityGroups"]]
    subnet_groups = [g["DBSubnetGroupName"] for g in rds.describe_db_subnet_groups()["DBSubnetGroups"] if g["DBSubnetGroupName"].startswith(PREFIX)]
    snaps = [s["DBClusterSnapshotIdentifier"] for s in rds.describe_db_cluster_snapshots()["DBClusterSnapshots"] if PREFIX in s["DBClusterSnapshotIdentifier"]]
    try:
        all_branches = len(next((v for v in rds.describe_branches().values() if isinstance(v, list)), []))
    except Exception:  # noqa: BLE001
        all_branches = "n/a"
    secrets = [s["Name"] for s in sm.list_secrets(Filters=[{"Key": "tag-value", "Values": [state.get("resource_id", "none")]}]).get("SecretList", [])]
    say(f"teardown {now()}: clusters {len(clusters)}, instances {len(instances)}, branches {all_branches}, security groups {len(groups)}, subnet groups {len(subnet_groups)}, snapshots {len(snaps)}, secrets {len(secrets)}")


STEPS = {f.__name__: f for f in (setup, seed, kms, branch, cut, isolation, limits, auth, pause, status, teardown)}

if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in STEPS:
        sys.exit(f"usage: lab.py {'|'.join(STEPS)}")
    STEPS[step]()
