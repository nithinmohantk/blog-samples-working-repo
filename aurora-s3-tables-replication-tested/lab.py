"""Aurora PostgreSQL integration with Amazon S3 Tables (preview): time to first sync, replication lag, updates and
deletes, a column filter, and schema changes.

Run from AWS CloudShell, one step at a time:

    pip install -q -U boto3 pg8000 "pyiceberg[pyarrow]" duckdb
    python3 lab.py setup        # about 15 minutes: network, Aurora cluster, table bucket, seed data
    python3 lab.py integrate    # about 10 to 30 minutes: creates the integration and waits for the first sync
    python3 lab.py lag          # about 8 minutes: steady inserts, then one large transaction
    python3 lab.py dml          # about 6 minutes: updates and deletes, then three readers
    python3 lab.py lag2         # about 6 minutes: lag as a reader sees it, measured on the main branch
    python3 lab.py deletes2     # about 6 minutes: what readers return while equality deletes are in the table
    python3 lab.py schema       # about 30 minutes: six schema changes
    python3 lab.py status       # any time: integration status and the per-table status table
    python3 lab.py allow        # if CloudShell restarted and the database stopped answering: allows its new address
    python3 lab.py teardown     # removes everything the lab created

What it creates: a VPC with two public subnets, a security group that admits only this CloudShell's address on port
5432, an Aurora PostgreSQL cluster with one db.r6g.large instance, a table bucket, and one integration. The database
password is managed by Aurora in AWS Secrets Manager; the script reads it to connect and never prints it.

All rows are made up. Account ID, bucket name, endpoints, addresses and resource IDs are masked in what is printed.
"""
from __future__ import annotations

import json
import ssl
import statistics
import sys
import time
import urllib.request
import uuid
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

STATE = Path("aurora-s3t-state.json")
session = boto3.session.Session()
REGION = session.region_name
ACCOUNT = session.client("sts").get_caller_identity()["Account"]
rds = session.client("rds")
ec2 = session.client("ec2")
s3t = session.client("s3tables")
s3 = session.client("s3")
secrets = session.client("secretsmanager")
START = time.time()
ENGINE_VERSION = "18.6"
PREFIX = "lab"
NAMESPACE = f"{PREFIX}_appdb"


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**more) -> dict:
    st = state()
    st.update(more)
    STATE.write_text(json.dumps(st))
    return st


def say(*parts) -> None:
    text = " ".join(str(p) for p in parts).replace(ACCOUNT, "111122223333")
    st = state()
    for key, mask in (("bucket", "amzn-s3-demo-table-bucket"), ("endpoint", "cluster-endpoint.example"), ("my_ip", "203.0.113.10"),
                      ("integration_id", "11111111-2222-3333-4444-555555555555"), ("integration_id_u", "11111111_2222_3333_4444_555555555555")):
        if st.get(key):
            text = text.replace(st[key], mask)
    print(f"[{time.time() - START:5.0f} s] {text}", flush=True)


def problem(error: Exception) -> str:
    if isinstance(error, ClientError):
        e = error.response
        return f"HTTP {e['ResponseMetadata']['HTTPStatusCode']} {e['Error'].get('Code')}: {e['Error'].get('Message', '')[:400]}"
    return f"{type(error).__name__}: {str(error)[:400]}"


# ---------------------------------------------------------------- database

CA_BUNDLE = Path("rds-global-bundle.pem")


def db():
    """A connection over TLS, verified against the Amazon RDS certificate bundle."""
    import pg8000.native
    st = state()
    if not CA_BUNDLE.exists():
        CA_BUNDLE.write_bytes(urllib.request.urlopen("https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem", timeout=30).read())
    secret = json.loads(secrets.get_secret_value(SecretId=st["secret_arn"])["SecretString"])
    return pg8000.native.Connection(user=secret["username"], password=secret["password"], host=st["endpoint"], port=5432,
                                    database="appdb", ssl_context=ssl.create_default_context(cafile=str(CA_BUNDLE)), timeout=120)


def sql(con, statement: str, **params):
    return con.run(statement, **params)


def source_now(con) -> float:
    return float(sql(con, "select extract(epoch from clock_timestamp())")[0][0])


# ---------------------------------------------------------------- target

def metadata(table: str, namespace: str = NAMESPACE) -> dict | None:
    """The target table's current Iceberg metadata file, read with plain S3 Tables and S3 calls."""
    try:
        location = s3t.get_table_metadata_location(tableBucketARN=state()["bucket_arn"], namespace=namespace, name=table).get("metadataLocation")
    except ClientError as error:
        if error.response["Error"]["Code"] in ("NotFoundException", "ResourceNotFoundException"):
            return None
        raise
    if not location:
        return None
    bucket, key = location[5:].split("/", 1)
    return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())


def snapshots(table: str) -> list[dict]:
    meta = metadata(table)
    if not meta:
        return []
    return sorted(({"at": s["timestamp-ms"] / 1000, "id": s["snapshot-id"], **s.get("summary", {})} for s in meta.get("snapshots", [])), key=lambda s: s["at"])


def columns(table: str) -> list[str]:
    meta = metadata(table)
    if not meta:
        return []
    current = next(s for s in meta["schemas"] if s["schema-id"] == meta["current-schema-id"])
    return [f"{f['name']} {f['type'] if isinstance(f['type'], str) else 'struct'}" for f in current["fields"]]


def describe(snap: dict) -> str:
    keys = ("added-records", "deleted-records", "added-data-files", "added-delete-files", "added-equality-delete-files",
            "added-equality-deletes", "added-position-deletes", "removed-files", "total-records", "total-data-files", "total-delete-files",
            "total-equality-deletes")
    return f"{snap.get('operation')}: " + ", ".join(f"{k} {snap[k]}" for k in keys if k in snap)


def catalog():
    from pyiceberg.catalog import load_catalog
    c = session.get_credentials().get_frozen_credentials()
    return load_catalog("s3tables", **{"type": "rest", "uri": f"https://s3tables.{REGION}.amazonaws.com/iceberg", "warehouse": state()["bucket_arn"],
                                      "rest.sigv4-enabled": "true", "rest.signing-name": "s3tables", "rest.signing-region": REGION,
                                      "s3.access-key-id": c.access_key, "s3.secret-access-key": c.secret_key, "s3.session-token": c.token or "", "s3.region": REGION})


def integration() -> dict:
    for attempt_number in range(5):                 # CloudShell's credential endpoint fails now and then; do not let one failure end a long step
        try:
            return rds.describe_integrations(IntegrationIdentifier=state()["integration_arn"])["Integrations"][0]
        except Exception:
            if attempt_number == 4:
                raise
            time.sleep(5)


def stats_line() -> str:
    i = integration()
    return f"integration {i['Status']}; statistics {json.dumps(i.get('Statistics', {}))}" + (f"; errors {json.dumps(i.get('Errors'))[:300]}" if i.get("Errors") else "")


def status_table() -> None:
    st = state()
    name = f"integration_table_status_{st['integration_id_u']}"
    try:
        rows = catalog().load_table(f"integrations_metadata.{name}").scan().to_arrow().to_pylist()
        latest: dict = {}
        for r in sorted(rows, key=lambda r: str(r.get("last_modified_time"))):
            latest[r["source_table_name"]] = r
        say(f"status table: {len(rows)} rows for {len(latest)} source tables (PyIceberg)")
        for r in latest.values():
            say(f"  {r['source_table_name']}: {r['target_table_current_state']} {r.get('status_reason') or ''} {(r.get('status_detail') or '')[:160]}")
    except Exception as error:
        say("status table through PyIceberg:", problem(error))
        try:
            say("status table snapshots:", [describe(s) for s in snapshots_of(name, "integrations_metadata")][-3:])
        except Exception as inner:
            say("status table metadata:", problem(inner))


def snapshots_of(table: str, namespace: str) -> list[dict]:
    meta = metadata(table, namespace)
    return sorted(({"at": s["timestamp-ms"] / 1000, **s.get("summary", {})} for s in (meta or {}).get("snapshots", [])), key=lambda s: s["at"])


def wait_for(check, timeout: int, every: float = 5):
    """Polls check() until it returns something true. Returns (value, seconds waited) or (None, timeout)."""
    started = time.time()
    while time.time() - started < timeout:
        try:
            value = check()
        except ClientError:
            value = None
        if value:
            return value, time.time() - started
        time.sleep(every)
    return None, timeout


# ---------------------------------------------------------------- setup

def my_ip() -> str:
    return urllib.request.urlopen("https://checkip.amazonaws.com", timeout=10).read().decode().strip()


def allow() -> None:
    st = state()
    ip = my_ip()
    if st.get("my_ip") and st["my_ip"] != ip:
        try:
            ec2.revoke_security_group_ingress(GroupId=st["sg"], IpProtocol="tcp", FromPort=5432, ToPort=5432, CidrIp=f"{st['my_ip']}/32")
        except ClientError:
            pass
    try:
        ec2.authorize_security_group_ingress(GroupId=st["sg"], IpProtocol="tcp", FromPort=5432, ToPort=5432, CidrIp=f"{ip}/32")
    except ClientError as error:
        if error.response["Error"]["Code"] != "InvalidPermission.Duplicate":
            raise
    save(my_ip=ip)
    say("security group admits this CloudShell address on 5432 and nothing else")


def setup() -> None:
    say("boto3", boto3.__version__, "| Region", REGION, "| Aurora PostgreSQL", ENGINE_VERSION)
    tag = uuid.uuid4().hex[:8]
    save(tag=tag)
    vpc = ec2.create_vpc(CidrBlock="10.77.0.0/16", TagSpecifications=[{"ResourceType": "vpc", "Tags": [{"Key": "Name", "Value": f"aurora-s3t-lab-{tag}"}]}])["Vpc"]["VpcId"]
    save(vpc=vpc)
    ec2.modify_vpc_attribute(VpcId=vpc, EnableDnsSupport={"Value": True})
    ec2.modify_vpc_attribute(VpcId=vpc, EnableDnsHostnames={"Value": True})
    igw = ec2.create_internet_gateway()["InternetGateway"]["InternetGatewayId"]
    save(igw=igw)
    ec2.attach_internet_gateway(InternetGatewayId=igw, VpcId=vpc)
    table = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["RouteTables"][0]["RouteTableId"]
    ec2.create_route(RouteTableId=table, DestinationCidrBlock="0.0.0.0/0", GatewayId=igw)
    zones = [z["ZoneName"] for z in ec2.describe_availability_zones(Filters=[{"Name": "state", "Values": ["available"]}])["AvailabilityZones"]][:2]
    subnets = [ec2.create_subnet(VpcId=vpc, CidrBlock=f"10.77.{i}.0/24", AvailabilityZone=z)["Subnet"]["SubnetId"] for i, z in enumerate(zones)]
    save(subnets=subnets)
    sg = ec2.create_security_group(GroupName=f"aurora-s3t-lab-{tag}", Description="Aurora S3 Tables lab: PostgreSQL from one address", VpcId=vpc)["GroupId"]
    save(sg=sg)
    allow()
    rds.create_db_subnet_group(DBSubnetGroupName=f"aurora-s3t-lab-{tag}", DBSubnetGroupDescription="Aurora S3 Tables lab", SubnetIds=subnets)
    save(subnet_group=f"aurora-s3t-lab-{tag}")
    group = f"aurora-s3t-lab-{tag}"
    rds.create_db_cluster_parameter_group(DBClusterParameterGroupName=group, DBParameterGroupFamily="aurora-postgresql18", Description="Aurora S3 Tables lab")
    save(param_group=group)
    rds.modify_db_cluster_parameter_group(DBClusterParameterGroupName=group, Parameters=[
        {"ParameterName": n, "ParameterValue": v, "ApplyMethod": "pending-reboot"} for n, v in (
            ("rds.logical_replication", "1"), ("aurora.enhanced_logical_replication", "1"),
            ("aurora.logical_replication_backup", "0"), ("aurora.logical_replication_globaldb", "0"))])
    cluster = f"aurora-s3t-lab-{tag}"
    started = time.time()
    made = rds.create_db_cluster(DBClusterIdentifier=cluster, Engine="aurora-postgresql", EngineVersion=ENGINE_VERSION, MasterUsername="labadmin",
                                 ManageMasterUserPassword=True, DatabaseName="appdb", DBSubnetGroupName=group, VpcSecurityGroupIds=[sg],
                                 DBClusterParameterGroupName=group, BackupRetentionPeriod=1, StorageEncrypted=True)["DBCluster"]
    save(cluster=cluster, cluster_arn=made["DBClusterArn"])
    rds.create_db_instance(DBInstanceIdentifier=f"{cluster}-1", DBClusterIdentifier=cluster, Engine="aurora-postgresql",
                           DBInstanceClass="db.r6g.large", PubliclyAccessible=True)
    save(instance=f"{cluster}-1")
    say("cluster and instance requested; waiting for the instance")
    rds.get_waiter("db_instance_available").wait(DBInstanceIdentifier=f"{cluster}-1", WaiterConfig={"Delay": 20, "MaxAttempts": 90})
    info = rds.describe_db_clusters(DBClusterIdentifier=cluster)["DBClusters"][0]
    save(endpoint=info["Endpoint"], secret_arn=info["MasterUserSecret"]["SecretArn"])
    say(f"instance available {time.time() - started:.0f} s after the create call")
    seed()


def seed() -> None:
    """Checks the parameters, creates the table bucket and its policy, and loads the tables. Run by setup."""
    st = state()
    cluster = st["cluster"]
    made = {"DBClusterArn": st["cluster_arn"]}
    con = db()
    shown = {n: sql(con, f"show {n}")[0][0] for n in ("rds.logical_replication", "aurora.enhanced_logical_replication")}
    say("parameters:", shown, "| server", sql(con, "show server_version")[0][0])
    if set(shown.values()) != {"on"}:
        con.close()
        say("rebooting the instance to apply the parameter group")
        rds.reboot_db_instance(DBInstanceIdentifier=f"{cluster}-1")
        time.sleep(30)
        rds.get_waiter("db_instance_available").wait(DBInstanceIdentifier=f"{cluster}-1", WaiterConfig={"Delay": 15, "MaxAttempts": 60})
        con = db()
        say("parameters after reboot:", {n: sql(con, f"show {n}")[0][0] for n in shown})

    bucket = f"aurora-s3t-lab-{uuid.uuid4().hex[:12]}"
    arn = s3t.create_table_bucket(name=bucket)["arn"]
    save(bucket=bucket, bucket_arn=arn)
    condition = {"StringEquals": {"aws:SourceAccount": ACCOUNT}, "ArnEquals": {"aws:SourceArn": made["DBClusterArn"]}}
    policy = {"Version": "2012-10-17", "Statement": [
        {"Sid": "IntegrationBucketAccess", "Effect": "Allow", "Principal": {"Service": "export.rds.amazonaws.com"},
         "Action": ["s3tables:GetTableBucket", "s3tables:CreateNamespace", "s3tables:GetNamespace", "s3tables:ListNamespaces",
                    "s3tables:DeleteNamespace", "s3tables:CreateTable", "s3tables:ListTables"],
         "Resource": arn, "Condition": condition},
        {"Sid": "IntegrationTableAccess", "Effect": "Allow", "Principal": {"Service": "export.rds.amazonaws.com"},
         "Action": ["s3tables:GetTable", "s3tables:GetTableData", "s3tables:PutTableData", "s3tables:GetTableMetadataLocation",
                    "s3tables:UpdateTableMetadataLocation", "s3tables:DeleteTable", "s3tables:RenameTable"],
         "Resource": f"{arn}/table/*", "Condition": condition}]}
    s3t.put_table_bucket_policy(tableBucketARN=arn, resourcePolicy=json.dumps(policy))
    say("table bucket created; resource policy for export.rds.amazonaws.com attached, limited to this cluster")

    started = time.time()
    for statement in (
        """create table customers (id bigint primary key, full_name text not null, email text not null,
                                   national_id text not null, country text not null, created_at timestamptz not null default now())""",
        """create table orders (id bigint primary key, customer_id bigint not null, status text not null, quantity integer not null,
                                amount numeric(12,2) not null, code text not null, created_at timestamptz not null default clock_timestamp())""",
        "create table lag_probe (id bigint primary key, batch integer not null, sent_at timestamptz not null default clock_timestamp())",
        "create table audit_no_key (happened_at timestamptz not null default now(), note text)",
        "create table readings (sensor integer not null, taken_at date not null, value numeric, primary key (sensor, taken_at)) partition by range (taken_at)",
        "create table readings_2026 partition of readings for values from ('2026-01-01') to ('2027-01-01')",
        "create table ledger (id bigint primary key, entry text not null)",
        """insert into customers select g, 'Customer ' || g, 'customer' || g || '@example.com', 'NID-' || lpad(g::text, 9, '0'),
                  (array['IE','GB','DE','FR','ES'])[1 + g % 5] from generate_series(1, 100000) g""",
        """insert into orders (id, customer_id, status, quantity, amount, code)
                  select g, 1 + g % 100000, (array['new','paid','shipped'])[1 + g % 3], 1 + g % 9, (g % 50000) / 100.0, (g % 1000)::text
                  from generate_series(1, 1000000) g""",
        "insert into audit_no_key (note) select 'note ' || g from generate_series(1, 10) g",
        "insert into readings select g % 10, date '2026-01-01' + g, g from generate_series(1, 100) g",
        "insert into ledger select g, 'entry ' || g from generate_series(1, 1000) g"):
        sql(con, statement)
    sizes = sql(con, "select relname, n_live_tup, pg_size_pretty(pg_total_relation_size(relid)) from pg_stat_user_tables order by relname")
    say(f"seeded in {time.time() - started:.0f} s:", "; ".join(f"{r[0]} {r[2]}" for r in sizes))
    say("row counts:", {t: sql(con, f"select count(*) from {t}")[0][0] for t in ("customers", "orders", "audit_no_key", "readings", "ledger")})
    con.close()


# ---------------------------------------------------------------- integrate

def integrate() -> None:
    st = state()
    rules = [{"Database": "*", "Schema": "*", "Table": "*", "Properties": {"TargetPrefix": PREFIX, "ExcludeColumns": ["*"]}},
             {"Database": "appdb", "Schema": "public", "Table": "*", "Properties": {"IncludeColumns": ["*"]}},
             {"Database": "*", "Schema": "*", "Table": "*", "Properties": {"ExcludeColumns": ["national_id"]}}]
    say("data rules:", json.dumps(rules))
    started = time.time()
    try:
        made = rds.create_integration(SourceArn=st["cluster_arn"], TargetArn=st["bucket_arn"], IntegrationName=f"aurora-s3t-lab-{st['tag']}",
                                      DataRules=json.dumps(rules))
    except Exception as error:
        say("create-integration:", problem(error))
        return
    arn = made["IntegrationArn"]
    identifier = arn.rsplit(":", 1)[1]
    save(integration_arn=arn, integration_id=identifier, integration_id_u=identifier.replace("-", "_"), integration_started=started)
    say("create-integration returned status", made["Status"])
    last = ""
    while time.time() - started < 3600:
        i = integration()
        seen = {t: (int(s[-1].get("total-records", 0)) if s else None) for t in ("customers", "orders", "ledger") for s in [snapshots(target(t))]}
        line = f"{i['Status']} | target rows {seen}"
        if line != last:
            say(f"{time.time() - started:5.0f} s after the call: {line}")
            last = line
        if i["Status"] in ("active", "failed", "needs_attention") and (i["Status"] != "active" or seen["orders"]):
            break
        time.sleep(15)
    say(stats_line())
    try:
        spaces = [n["namespace"] for n in s3t.list_namespaces(tableBucketARN=st["bucket_arn"])["namespaces"]]
        say("namespaces:", spaces)
        for space in spaces:
            name = space[0] if isinstance(space, list) else space
            say(f"  tables in {name}:", sorted(t["name"] for t in s3t.list_tables(tableBucketARN=st["bucket_arn"], namespace=name)["tables"]))
    except Exception as error:
        say("listing the target:", problem(error))
    for t in ("customers", "orders", "ledger", "lag_probe", "audit_no_key", "readings", "readings_2026"):
        snaps = snapshots(target(t))
        say(f"  {t}: {len(snaps)} snapshots; " + (describe(snaps[-1]) if snaps else "no target table") + (f" | columns: {', '.join(columns(target(t)))}" if snaps else ""))
    status_table()


def target(table: str) -> str:
    return f"public_{table}"


# ---------------------------------------------------------------- lag

def lag() -> None:
    con = db()
    name = target("lag_probe")
    before = snapshots(name)
    base = int(before[-1].get("total-records", 0)) if before else 0
    say(f"lag_probe target before the test: {len(before)} snapshots, {base} rows")
    say("## Steady inserts: 100 rows in one transaction every second for 120 seconds")
    commits = []
    next_id = int(sql(con, "select coalesce(max(id), 0) from lag_probe")[0][0]) + 1
    for batch in range(120):
        tick = time.time()
        sql(con, "insert into lag_probe (id, batch) select g, cast(:b as integer) from generate_series(cast(:lo as bigint), cast(:hi as bigint)) g", b=batch, lo=next_id, hi=next_id + 99)
        commits.append(time.time())
        next_id += 100
        time.sleep(max(0, 1 - (time.time() - tick)))
    say(f"source: 12,000 rows committed over {commits[-1] - commits[0]:.0f} s; {stats_line()}")
    snaps, waited = wait_for(lambda: (lambda s: s if s and int(s[-1].get("total-records", 0)) >= base + 12000 else None)(snapshots(name)), 900)
    if not snaps:
        say("the rows did not all arrive within 15 minutes;", describe(snapshots(name)[-1]) if snapshots(name) else "no snapshots")
    else:
        new = [s for s in snaps if s["at"] > commits[0] - 1]
        lags, total = [], 0
        arrival = []
        for s in new:
            total += int(s.get("added-records", 0))
            arrival.append((total, s["at"]))
        for batch, committed in enumerate(commits):
            need = (batch + 1) * 100
            at = next((when for have, when in arrival if have >= need), None)
            if at:
                lags.append(at - committed)
        gaps = [b["at"] - a["at"] for a, b in zip(new, new[1:])]
        say(f"target: all 12,000 rows in a snapshot {waited:.0f} s after the last commit; {len(new)} snapshots during the test")
        if lags:
            say(f"commit-to-snapshot lag per batch: min {min(lags):.1f} s, median {statistics.median(lags):.1f} s, max {max(lags):.1f} s")
        if gaps:
            say(f"time between snapshots: min {min(gaps):.1f} s, median {statistics.median(gaps):.1f} s, max {max(gaps):.1f} s")
        say("rows per snapshot:", [int(s.get("added-records", 0)) for s in new][:30])
        say("data files per snapshot:", [int(s.get("added-data-files", 0)) for s in new][:30])
    say(stats_line())

    say("## One transaction of 500,000 rows")
    lo = next_id
    started = time.time()
    sql(con, "insert into lag_probe (id, batch) select g, 999 from generate_series(cast(:lo as bigint), cast(:hi as bigint)) g", lo=lo, hi=lo + 499999)
    committed = time.time()
    say(f"source: committed in {committed - started:.1f} s")
    goal = base + 12000 + 500000
    snaps, waited = wait_for(lambda: (lambda s: s if s and int(s[-1].get("total-records", 0)) >= goal else None)(snapshots(name)), 1200)
    if snaps:
        new = [s for s in snaps if s["at"] > started]
        say(f"target: all 500,000 rows visible {new[-1]['at'] - committed:.0f} s after the commit, in {len(new)} snapshot(s): " + "; ".join(describe(s) for s in new[:4]))
    else:
        say("the transaction did not arrive within 20 minutes;", stats_line())
    say(stats_line())
    con.close()


# ---------------------------------------------------------------- dml

def readers(table: str, expect: int, check_sql: str | None = None) -> None:
    name = target(table)
    try:
        started = time.time()
        got = catalog().load_table(f"{NAMESPACE}.{name}").scan().to_arrow().num_rows
        say(f"  PyIceberg {__import__('pyiceberg').__version__}: {got} rows in {time.time() - started:.1f} s ({'matches' if got == expect else 'source has ' + str(expect)})")
    except Exception as error:
        say("  PyIceberg:", problem(error))
    try:
        import duckdb
        con = duckdb.connect()
        for statement in ("install aws", "load aws", "install iceberg", "load iceberg",
                          "create secret (type s3, provider credential_chain)",
                          f"attach '{state()['bucket_arn']}' as lake (type iceberg, endpoint_type s3_tables)"):
            con.execute(statement)
        started = time.time()
        got = con.execute(f"select count(*) from lake.{NAMESPACE}.{name}").fetchone()[0]
        say(f"  DuckDB {duckdb.__version__}: {got} rows in {time.time() - started:.1f} s ({'matches' if got == expect else 'source has ' + str(expect)})")
        if check_sql:
            say("  DuckDB check:", con.execute(check_sql.format(t=f"lake.{NAMESPACE}.{name}")).fetchall())
    except Exception as error:
        say("  DuckDB:", problem(error).replace(state().get("bucket_arn", "-"), "arn:aws:s3tables:region:111122223333:bucket/amzn-s3-demo-table-bucket"))


def dml() -> None:
    con = db()
    name = target("orders")
    before = snapshots(name)
    say(f"orders target before: {len(before)} snapshots; " + (describe(before[-1]) if before else "none"))
    say("readers on the table before any update or delete:")
    readers("orders", int(sql(con, "select count(*) from orders")[0][0]))
    say("## 10,000 updates, 5,000 deletes and 1,000 inserts in three transactions")
    sql(con, "update orders set status = 'cancelled', amount = 0 where id between 1 and 10000")
    sql(con, "delete from orders where id between 20001 and 25000")
    sql(con, """insert into orders (id, customer_id, status, quantity, amount, code)
                select g, 1, 'new', 1, 9.99, '7' from generate_series(2000001, 2001000) g""")
    committed = time.time()
    expect = int(sql(con, "select count(*) from orders")[0][0])
    say(f"source now has {expect} orders, {sql(con, 'select count(*) from orders where status = :s', s='cancelled')[0][0]} cancelled")

    def settled():
        s = snapshots(name)
        new = [x for x in s if x["at"] > committed - 5]
        added = sum(int(x.get("added-records", 0)) for x in new)
        return new if added >= 11000 else None
    new, waited = wait_for(settled, 900)
    if not new:
        say("the changes did not all arrive within 15 minutes;", stats_line())
        new = [x for x in snapshots(name) if x["at"] > committed - 5]
    else:
        say(f"target: changes in {len(new)} snapshot(s), the last {new[-1]['at'] - committed:.0f} s after the last commit")
    for s in new[:6]:
        say("  ", describe(s))
    meta = metadata(name)
    say(f"table format-version {meta.get('format-version')}; properties {json.dumps({k: v for k, v in meta.get('properties', {}).items() if 'delete' in k or 'write' in k or 'format' in k})[:400]}")
    time.sleep(20)
    say("readers after the updates and deletes:")
    readers("orders", expect, "select status, count(*) from {t} where id <= 10000 group by 1")
    say(stats_line())
    con.close()


# ---------------------------------------------------------------- what a reader sees

def main_snapshot(table: str) -> dict:
    """The snapshot the main branch points to, which is what a query engine reads. Other snapshots in the metadata
    file may belong to the integration's staging branch and are not visible yet."""
    meta = metadata(target(table)) or {}
    current = (meta.get("refs", {}).get("main") or {}).get("snapshot-id", meta.get("current-snapshot-id"))
    for s in meta.get("snapshots", []):
        if s["snapshot-id"] == current:
            return {"id": current, "at": s["timestamp-ms"] / 1000, "branches": sorted(meta.get("refs", {})), **s.get("summary", {})}
    return {"id": current, "branches": sorted(meta.get("refs", {}))}


def pyiceberg_ids(table: str, column: str = "id") -> tuple[int, int]:
    """(row count, highest id) as PyIceberg reads the main branch."""
    import pyarrow.compute as pc
    data = catalog().load_table(f"{NAMESPACE}.{target(table)}").scan(selected_fields=(column,)).to_arrow()
    return data.num_rows, (pc.max(data[column]).as_py() if data.num_rows else 0)


def duck():
    import duckdb
    con = duckdb.connect()
    for statement in ("install aws", "load aws", "install iceberg", "load iceberg", "create secret (type s3, provider credential_chain)",
                      f"attach '{state()['bucket_arn']}' as lake (type iceberg, endpoint_type s3_tables)"):
        con.execute(statement)
    return con


def duck_ids(table: str, column: str = "id") -> tuple[int, int]:
    """(row count, highest id) as DuckDB reads the main branch, on a new connection so nothing is cached."""
    con = duck()
    try:
        got = con.execute(f"select count(*), coalesce(max({column}), 0) from lake.{NAMESPACE}.{target(table)}").fetchone()
        return int(got[0]), int(got[1])
    finally:
        con.close()


def lag2() -> None:
    """Replication lag as a reader sees it: DuckDB polls the main branch while rows are inserted.
    PyIceberg 0.12 cannot be the reader: it refuses a table that holds equality deletes, and every commit adds some."""
    import threading
    con = db()
    count, top = duck_ids("lag_probe")
    source = int(sql(con, "select count(*) from lag_probe")[0][0])
    say(f"lag_probe before: source {source} rows; DuckDB reads {count} rows, highest id {top}; main branch: {describe(main_snapshot('lag_probe'))}; branches {main_snapshot('lag_probe').get('branches')}")
    say("## 100 rows in one transaction every second for 180 seconds, DuckDB polling the target throughout")
    seen: list = []            # (clock time, rows visible, highest id visible, main snapshot id)
    stop = threading.Event()

    def poll() -> None:
        while not stop.is_set():
            try:
                rows, highest = duck_ids("lag_probe")
                seen.append((time.time(), rows, highest, main_snapshot("lag_probe").get("id")))
            except Exception as error:
                seen.append((time.time(), None, None, problem(error)[:120]))
            time.sleep(2)
    watcher = threading.Thread(target=poll, daemon=True)
    watcher.start()
    commits = []               # (clock time, last id in the batch)
    next_id = int(sql(con, "select coalesce(max(id), 0) from lag_probe")[0][0]) + 1
    for batch in range(180):
        tick = time.time()
        sql(con, "insert into lag_probe (id, batch) select g, cast(:b as integer) from generate_series(cast(:lo as bigint), cast(:hi as bigint)) g", b=2000 + batch, lo=next_id, hi=next_id + 99)
        commits.append((time.time(), next_id + 99))
        next_id += 100
        time.sleep(max(0, 1 - (time.time() - tick)))
    last_id = commits[-1][1]
    waited_from = time.time()
    while time.time() - waited_from < 900 and not any(h is not None and h >= last_id for _, _, h, _ in seen):
        time.sleep(2)
    stop.set()
    watcher.join(timeout=30)
    good = [(t, r, h, sid) for t, r, h, sid in seen if h is not None]
    bad = [x for x in seen if x[2] is None]
    lags = []
    for committed, batch_last in commits:
        at = next((t for t, _, h, _ in good if h >= batch_last), None)
        if at:
            lags.append(at - committed)
    changes = []
    for t, r, h, sid in good:
        if not changes or changes[-1][2] != h:
            changes.append((t, r, h, sid))
    say(f"DuckDB polled {len(seen)} times ({len(bad)} failed{': ' + str(bad[0][3]) if bad else ''}); the visible data changed {len(changes) - 1} times")
    if len(lags) == len(commits):
        ordered = sorted(lags)
        say(f"commit-to-readable lag over {len(lags)} batches: min {ordered[0]:.1f} s, median {statistics.median(ordered):.1f} s, 95th percentile {ordered[int(len(ordered) * 0.95) - 1]:.1f} s, max {ordered[-1]:.1f} s (each poll takes a few seconds, which is included)")
    else:
        say(f"only {len(lags)} of {len(commits)} batches became readable within 15 minutes of the last commit")
    gaps = [b[0] - a[0] for a, b in zip(changes, changes[1:])]
    if gaps:
        say(f"time between visible changes: min {min(gaps):.0f} s, median {statistics.median(gaps):.0f} s, max {max(gaps):.0f} s; rows gained per change: {[b[2] - a[2] for a, b in zip(changes, changes[1:])]}")
    final_rows, final_top = duck_ids("lag_probe")
    source = int(sql(con, "select count(*) from lag_probe")[0][0])
    say(f"after: source {source} rows; DuckDB reads {final_rows} rows, highest id {final_top} ({'matches' if final_rows == source else 'does not match'}); main branch: {describe(main_snapshot('lag_probe'))}")
    say(stats_line())
    con.close()


def deletes2() -> None:
    """What PyIceberg and DuckDB return while the main branch holds equality deletes, and when compaction clears them."""
    con = db()
    reader = duck()
    table = f"lake.{NAMESPACE}.{target('orders')}"

    def look(label: str) -> None:
        main = main_snapshot("orders")
        truth = sql(con, "select count(*), count(*) filter (where status = 'refunded') from orders")[0]
        line = f"{label}: source {truth[0]} rows, {truth[1]} refunded | main branch {main.get('operation')}, total-records {main.get('total-records')}, total-equality-deletes {main.get('total-equality-deletes')}, total-delete-files {main.get('total-delete-files')}"
        try:
            t = catalog().load_table(f"{NAMESPACE}.{target('orders')}")
            data = t.scan(selected_fields=("id", "status")).to_arrow()
            import pyarrow.compute as pc
            line += f" | PyIceberg {data.num_rows} rows, {pc.sum(pc.equal(data['status'], 'refunded')).as_py()} refunded"
        except Exception as error:
            line += " | PyIceberg: " + problem(error)[:200]
        try:
            got = reader.execute(f"select count(*), count(*) filter (where status = 'refunded') from {table}").fetchone()
            line += f" | DuckDB {got[0]} rows, {got[1]} refunded"
        except Exception as error:
            line += " | DuckDB: " + problem(error)[:200]
        say(line)

    look("before")
    before = main_snapshot("orders").get("id")
    sql(con, "update orders set status = 'refunded' where id between 500001 and 502000")
    sql(con, "delete from orders where id between 600001 and 600500")
    committed = time.time()
    say("source: 2,000 rows updated to refunded and 500 rows deleted, in two transactions")
    changed, waited = wait_for(lambda: main_snapshot("orders").get("id") != before, 600, every=2)
    say(f"main branch moved {time.time() - committed:.0f} s after the commit" if changed else "main branch did not move in 10 minutes")
    look("right after the main branch moved")
    last = None
    started = time.time()
    while time.time() - started < 900:
        main = main_snapshot("orders")
        if main.get("id") != last:
            last = main.get("id")
            look(f"{time.time() - committed:4.0f} s after the commit")
            if main.get("operation") == "replace" and int(main.get("total-equality-deletes", 0)) == 0:
                break
        time.sleep(5)
    say(stats_line())
    con.close()


# ---------------------------------------------------------------- schema

def watch_columns(table: str, wanted, timeout: int = 900):
    """Waits until wanted(list of 'name type') is true for the target table. Returns seconds or None."""
    got, waited = wait_for(lambda: (lambda c: c if c and wanted(c) else None)(columns(target(table))), timeout, every=5)
    return (waited, got) if got else (None, columns(target(table)))


def table_identity(table: str) -> str:
    try:
        t = s3t.get_table(tableBucketARN=state()["bucket_arn"], namespace=NAMESPACE, name=target(table))
        return f"created {t['createdAt']:%H:%M:%S}, {len(snapshots(target(table)))} snapshots, uuid {metadata(target(table)).get('table-uuid', '')[:8]}"
    except Exception as error:
        return problem(error)


def schema() -> None:
    con = db()
    say("customers target columns (national_id is excluded by a data rule):", ", ".join(columns(target("customers"))))
    try:
        got = catalog().load_table(f"{NAMESPACE}.{target('customers')}").scan(limit=1).to_arrow().column_names
        say("customers columns as PyIceberg reads them:", got)
    except Exception as error:
        say("customers through PyIceberg:", problem(error))

    say("## A. Add a nullable column with no default")
    say("ledger before:", table_identity("ledger"), "|", ", ".join(columns(target("ledger"))))
    sql(con, "alter table ledger add column notes text")
    sql(con, "insert into ledger (id, entry, notes) values (1001, 'entry 1001', 'first note')")
    waited, cols = watch_columns("ledger", lambda c: any(x.startswith("notes ") for x in c))
    say(f"target has the column after {waited:.0f} s" if waited is not None else "target did not get the column in 15 minutes", "|", ", ".join(cols))
    say("ledger after:", table_identity("ledger"), "|", stats_line())

    say("## B. Rename that column")
    sql(con, "alter table ledger rename column notes to comments")
    sql(con, "insert into ledger (id, entry, comments) values (1002, 'entry 1002', 'second note')")
    waited, cols = watch_columns("ledger", lambda c: any(x.startswith("comments ") for x in c))
    say(f"target shows the new name after {waited:.0f} s" if waited is not None else "target did not show the new name in 15 minutes", "|", ", ".join(cols))
    say("ledger after:", table_identity("ledger"))

    say("## C. Widen integer to bigint (orders.quantity)")
    say("orders before:", table_identity("orders"))
    started = time.time()
    sql(con, "alter table orders alter column quantity type bigint")
    say(f"source: ALTER took {time.time() - started:.1f} s on {sql(con, 'select count(*) from orders')[0][0]} rows")
    sql(con, "insert into orders (id, customer_id, status, quantity, amount, code) values (3000001, 1, 'new', 5000000000, 1.00, '1')")
    waited, cols = watch_columns("orders", lambda c: "quantity long" in c, 1800)
    say(f"target column is long after {waited:.0f} s" if waited is not None else "target column was not long after 30 minutes", "|", [x for x in cols if x.startswith("quantity")])
    say("orders after:", table_identity("orders"), "|", stats_line())

    say("## D. Add a column with a default and NOT NULL (documented to resync the table)")
    say("orders before:", table_identity("orders"))
    sql(con, "alter table orders add column priority integer not null default 3")
    changed = time.time()
    seen = []
    done = None
    while time.time() - changed < 2400:
        cols = columns(target("orders"))
        snaps = snapshots(target("orders"))
        line = f"{integration()['Status']} | has priority: {any(x.startswith('priority ') for x in cols)} | {len(snaps)} snapshots | total-records {snaps[-1].get('total-records') if snaps else None}"
        if not seen or seen[-1] != line:
            seen.append(line)
            say(f"  {time.time() - changed:5.0f} s: {line}")
        if any(x.startswith("priority ") for x in cols) and snaps and int(snaps[-1].get("total-records", 0)) >= 990000:
            done = time.time() - changed
            break
        time.sleep(10)
    say(f"target complete with the new column {done:.0f} s after the ALTER" if done else "target not complete after 40 minutes")
    say("orders after:", table_identity("orders"), "|", stats_line())

    say("## E. Change text to integer (orders.code; documented to resync the table)")
    sql(con, "alter table orders alter column code type integer using code::integer")
    changed = time.time()
    waited, cols = watch_columns("orders", lambda c: "code int" in c, 2400)
    say(f"target column is int after {waited:.0f} s" if waited is not None else "target column was not int after 40 minutes", "|", [x for x in cols if x.startswith("code")])
    say("orders after:", table_identity("orders"), "|", stats_line())

    say("## F. Drop the primary key (ledger; documented to fail the table)")
    before_errors = (integration().get("Statistics") or {}).get("TablesErrored", 0)
    sql(con, "alter table ledger drop constraint ledger_pkey")
    sql(con, "insert into ledger (id, entry) values (1003, 'entry 1003')")
    errored, waited = wait_for(lambda: (integration().get("Statistics") or {}).get("TablesErrored", 0) > before_errors, 600, every=10)
    say(f"after {waited:.0f} s:", stats_line())
    status_table()
    snaps = snapshots(target("ledger"))
    say("ledger target:", describe(snaps[-1]) if snaps else "gone")
    con.close()


def schema2() -> None:
    """Sections E and F on their own, with DuckDB reading the target during the resync."""
    con = db()
    say("orders now:", table_identity("orders"), "| source rows", sql(con, "select count(*) from orders")[0][0], "| main branch:", describe(main_snapshot("orders")))
    say("## E. Change text to integer (orders.code; documented to resync the table)")
    sql(con, "alter table orders alter column code type integer using code::integer")
    changed = time.time()
    expect = int(sql(con, "select count(*) from orders")[0][0])
    last, done = "", None
    while time.time() - changed < 2400:
        try:
            status = integration()["Status"]
            cols = columns(target("orders"))
            main = main_snapshot("orders")
            try:
                reader = duck()
                seen = reader.execute(f"select count(*), typeof(any_value(code)) from lake.{NAMESPACE}.{target('orders')}").fetchone()
                reader.close()
                read = f"DuckDB reads {seen[0]} rows, code is {seen[1]}"
            except Exception as error:
                read = "DuckDB: " + problem(error)[:140]
            line = f"{status} | target column {[x for x in cols if x.startswith('code ')]} | main {main.get('operation')} total-records {main.get('total-records')} | {read}"
            if line != last:
                say(f"  {time.time() - changed:5.0f} s: {line}")
                last = line
            if status == "active" and "code int" in cols and int(main.get("total-records", 0)) == expect and "INTEGER" in read:
                done = time.time() - changed
                break
        except Exception as error:
            say("  poll failed:", problem(error)[:160])
        time.sleep(15)
    say(f"target complete with the new type {done:.0f} s after the ALTER" if done else "target not complete after 40 minutes")
    say("orders after:", table_identity("orders"), "|", stats_line())

    say("## F. Drop the primary key (ledger; documented to fail the table)")
    before_errors = (integration().get("Statistics") or {}).get("TablesErrored", 0)
    sql(con, "alter table ledger drop constraint ledger_pkey")
    sql(con, "insert into ledger (id, entry) values (1003, 'entry 1003')")
    errored, waited = wait_for(lambda: (integration().get("Statistics") or {}).get("TablesErrored", 0) > before_errors, 600, every=10)
    say(f"after {waited:.0f} s:", stats_line())
    status_table()
    try:
        reader = duck()
        say("ledger in the target through DuckDB:", reader.execute(f"select count(*), max(id) from lake.{NAMESPACE}.{target('ledger')}").fetchone(), "| source rows", sql(con, "select count(*), max(id) from ledger")[0])
    except Exception as error:
        say("ledger through DuckDB:", problem(error)[:200])
    con.close()


# ---------------------------------------------------------------- status and teardown

def status() -> None:
    say(stats_line())
    for t in ("customers", "orders", "ledger", "lag_probe"):
        snaps = snapshots(target(t))
        say(f"  {t}: {len(snaps)} snapshots; " + (describe(snaps[-1]) if snaps else "no target table"))
    status_table()


def attempt(label: str, call, tries: int = 30) -> None:
    last = ""
    for _ in range(tries):
        try:
            call()
            return
        except ClientError as error:
            code = error.response["Error"]["Code"]
            if "NotFound" in code or code in ("InvalidGroup.NotFound", "InvalidVpcID.NotFound", "InvalidSubnetID.NotFound", "InvalidInternetGatewayID.NotFound",
                                              "DBClusterNotFoundFault", "DBInstanceNotFound", "DBSubnetGroupNotFoundFault", "DBParameterGroupNotFound",
                                              "IntegrationNotFoundFault", "Gateway.NotAttached"):
                return
            last = problem(error)[:200]
            time.sleep(10)
    print(f"teardown step failed, {label}:", last.replace(ACCOUNT, "111122223333"))


def teardown() -> None:
    st = state()
    if st.get("integration_arn"):
        attempt("integration", lambda: rds.delete_integration(IntegrationIdentifier=st["integration_arn"]), 3)
        for _ in range(90):
            try:
                if not rds.describe_integrations(IntegrationIdentifier=st["integration_arn"])["Integrations"]:
                    break
            except ClientError:
                break
            time.sleep(10)
    if st.get("instance"):
        attempt("instance", lambda: rds.delete_db_instance(DBInstanceIdentifier=st["instance"], SkipFinalSnapshot=True), 3)
    if st.get("cluster"):
        attempt("cluster", lambda: rds.delete_db_cluster(DBClusterIdentifier=st["cluster"], SkipFinalSnapshot=True, DeleteAutomatedBackups=True), 6)
    if st.get("bucket_arn"):
        arn = st["bucket_arn"]
        try:
            for space in s3t.list_namespaces(tableBucketARN=arn).get("namespaces", []):
                name = space["namespace"][0] if isinstance(space["namespace"], list) else space["namespace"]
                for t in s3t.list_tables(tableBucketARN=arn, namespace=name).get("tables", []):
                    attempt(f"table {t['name']}", lambda t=t, name=name: s3t.delete_table(tableBucketARN=arn, namespace=name, name=t["name"]), 3)
                attempt(f"namespace {name}", lambda name=name: s3t.delete_namespace(tableBucketARN=arn, namespace=name), 6)
        except ClientError as error:
            if "NotFound" not in error.response["Error"]["Code"]:
                print("listing the table bucket:", problem(error).replace(ACCOUNT, "111122223333"))
        attempt("table bucket policy", lambda: s3t.delete_table_bucket_policy(tableBucketARN=arn), 2)
        attempt("table bucket", lambda: s3t.delete_table_bucket(tableBucketARN=arn), 6)
    if st.get("instance"):
        try:
            rds.get_waiter("db_instance_deleted").wait(DBInstanceIdentifier=st["instance"], WaiterConfig={"Delay": 20, "MaxAttempts": 90})
        except Exception as error:
            print("waiting for the instance:", problem(error))
    if st.get("cluster"):
        try:
            rds.get_waiter("db_cluster_deleted").wait(DBClusterIdentifier=st["cluster"], WaiterConfig={"Delay": 20, "MaxAttempts": 60})
        except Exception as error:
            print("waiting for the cluster:", problem(error))
    if st.get("param_group"):
        attempt("parameter group", lambda: rds.delete_db_cluster_parameter_group(DBClusterParameterGroupName=st["param_group"]))
    if st.get("subnet_group"):
        attempt("subnet group", lambda: rds.delete_db_subnet_group(DBSubnetGroupName=st["subnet_group"]))
    if st.get("sg"):
        attempt("security group", lambda: ec2.delete_security_group(GroupId=st["sg"]))
    for subnet in st.get("subnets", []):
        attempt("subnet", lambda subnet=subnet: ec2.delete_subnet(SubnetId=subnet))
    if st.get("igw"):
        attempt("gateway detach", lambda: ec2.detach_internet_gateway(InternetGatewayId=st["igw"], VpcId=st["vpc"]), 3)
        attempt("gateway", lambda: ec2.delete_internet_gateway(InternetGatewayId=st["igw"]))
    if st.get("vpc"):
        attempt("VPC", lambda: ec2.delete_vpc(VpcId=st["vpc"]))
    left = {
        "integrations": len([i for i in rds.describe_integrations()["Integrations"] if i["IntegrationName"].startswith("aurora-s3t-lab-")]),
        "clusters": len([c for c in rds.describe_db_clusters()["DBClusters"] if c["DBClusterIdentifier"].startswith("aurora-s3t-lab-")]),
        "instances": len([i for i in rds.describe_db_instances()["DBInstances"] if i["DBInstanceIdentifier"].startswith("aurora-s3t-lab-")]),
        "cluster snapshots": len([s for s in rds.describe_db_cluster_snapshots()["DBClusterSnapshots"] if s["DBClusterIdentifier"].startswith("aurora-s3t-lab-")]),
        "table buckets": len([b for b in s3t.list_table_buckets().get("tableBuckets", []) if b["name"].startswith("aurora-s3t-lab-")]),
        "VPCs": len(ec2.describe_vpcs(Filters=[{"Name": "tag:Name", "Values": ["aurora-s3t-lab-*"]}])["Vpcs"]),
        "secrets": len([s for s in secrets.list_secrets(Filters=[{"Key": "owning-service", "Values": ["rds"]}]).get("SecretList", [])
                        if st.get("secret_arn") and s["ARN"] == st["secret_arn"] and not s.get("DeletedDate")])}
    print("teardown done; what remains:", left)
    if not any(left.values()):
        STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    {"setup": setup, "seed": seed, "integrate": integrate, "lag": lag, "lag2": lag2, "deletes2": deletes2, "dml": dml, "schema": schema, "schema2": schema2, "status": status, "allow": allow, "teardown": teardown}[sys.argv[1]]()
