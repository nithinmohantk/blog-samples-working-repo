"""The same rows through Amazon Data Firehose and through PutRows, into two tables of one S3 table bucket.

Run from AWS CloudShell:

    pip install -q -U boto3
    python3 firehose_lab.py run        # about 8 minutes; removes what it created when it ends
    python3 firehose_lab.py teardown   # only needed if a run was interrupted

What it creates, and removes again: a table bucket with two tables, a general purpose bucket for Firehose errors,
an IAM role for Firehose with one inline policy, a CloudWatch log group, and a Firehose stream. Firehose reaches S3
Tables through the AWS Glue catalog "s3tablescatalog". If the account does not have that catalog in this Region, the
script creates it with IAM access control, as the S3 User Guide describes, and deletes it at the end. If the catalog
is already there, it is used and left alone.

Rows are made-up events. The account ID and the resource names are masked in what is printed.
"""
from __future__ import annotations

import gzip
import json
import sys
import time
import uuid
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

import extras as x

STATE = Path("putrows-firehose-state.json")
REGION, ACCOUNT = x.REGION, x.ACCOUNT
glue = x.session.client("glue")
iam = x.session.client("iam")
logs = x.session.client("logs")
firehose = x.session.client("firehose")
s3 = x.s3
names: list[str] = []


def say(*parts) -> None:
    text = " ".join(str(p) for p in parts)
    for i, name in enumerate(names):
        text = text.replace(name, ("amzn-s3-demo-error-bucket", "ExampleFirehoseRole", "example-stream")[i])
    x.say(text)


def save(**more) -> dict:
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    st.update(more)
    STATE.write_text(json.dumps(st))
    return st


def ensure_catalog() -> None:
    try:
        glue.get_catalog(CatalogId="s3tablescatalog")
        say("Glue catalog s3tablescatalog: already present, used as it is")
        return
    except ClientError as error:
        if error.response["Error"]["Code"] != "EntityNotFoundException":
            raise
    everyone = [{"Principal": {"DataLakePrincipalIdentifier": "IAM_ALLOWED_PRINCIPALS"}, "Permissions": ["ALL"]}]
    glue.create_catalog(Name="s3tablescatalog", CatalogInput={
        "FederatedCatalog": {"Identifier": f"arn:aws:s3tables:{REGION}:{ACCOUNT}:bucket/*", "ConnectionName": "aws:s3tables"},
        "CreateDatabaseDefaultPermissions": everyone, "CreateTableDefaultPermissions": everyone,
        "AllowFullTableExternalDataAccess": "True"})
    save(created_catalog=True)
    say("Glue catalog s3tablescatalog: not present, created with IAM access control")


def make_role(error_bucket: str, group: str) -> str:
    role = f"putrows-fh-role-{uuid.uuid4().hex[:8]}"
    names.append(role)
    save(role=role)
    arn = iam.create_role(RoleName=role, AssumeRolePolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Principal": {"Service": "firehose.amazonaws.com"}, "Action": "sts:AssumeRole",
         "Condition": {"StringEquals": {"sts:ExternalId": ACCOUNT}}}]}))["Role"]["Arn"]
    here = f"{REGION}:{ACCOUNT}"
    iam.put_role_policy(RoleName=role, PolicyName="deliver-to-s3-tables", PolicyDocument=json.dumps({"Version": "2012-10-17", "Statement": [
        {"Sid": "S3TablesAccessPermission", "Effect": "Allow",
         "Action": ["s3tables:GetNamespace", "s3tables:GetTable", "s3tables:GetTableData", "s3tables:GetTableMetadataLocation",
                    "s3tables:PutTableData", "s3tables:UpdateTableMetadataLocation"],
         "Resource": [x.BUCKET_ARN, f"{x.BUCKET_ARN}/table/*"]},
        {"Sid": "S3TableBucketAccessPermission", "Effect": "Allow", "Action": ["s3tables:GetTableBucket"], "Resource": x.BUCKET_ARN},
        {"Sid": "GlueCatalogAccessPermission", "Effect": "Allow",
         "Action": ["glue:GetDatabase", "glue:GetDatabases", "glue:GetTable", "glue:GetTables", "glue:UpdateTable"],
         "Resource": [f"arn:aws:glue:{here}:catalog", f"arn:aws:glue:{here}:catalog/s3tablescatalog", f"arn:aws:glue:{here}:catalog/s3tablescatalog/*",
                      f"arn:aws:glue:{here}:database/*", f"arn:aws:glue:{here}:table/*/*"]},
        {"Sid": "S3DeliveryErrorBucketPermission", "Effect": "Allow",
         "Action": ["s3:AbortMultipartUpload", "s3:GetBucketLocation", "s3:GetObject", "s3:ListBucket", "s3:ListBucketMultipartUploads", "s3:PutObject"],
         "Resource": [f"arn:aws:s3:::{error_bucket}", f"arn:aws:s3:::{error_bucket}/*"]},
        {"Sid": "CloudWatchLogsPermission", "Effect": "Allow", "Action": ["logs:PutLogEvents"],
         "Resource": f"arn:aws:logs:{here}:log-group:{group}:*"}]}))
    return arn


def make_stream(role_arn: str, error_bucket: str, group: str) -> str:
    stream = f"putrows-fh-{uuid.uuid4().hex[:8]}"
    names.append(stream)
    save(stream=stream)
    config = {
        "RoleARN": role_arn,
        "CatalogConfiguration": {"CatalogARN": f"arn:aws:glue:{REGION}:{ACCOUNT}:catalog/s3tablescatalog/{x.BUCKET}"},
        "DestinationTableConfigurationList": [{"DestinationDatabaseName": "lab", "DestinationTableName": "events_firehose"}],
        "BufferingHints": {"IntervalInSeconds": 30, "SizeInMBs": 1},
        "RetryOptions": {"DurationInSeconds": 0},
        "CloudWatchLoggingOptions": {"Enabled": True, "LogGroupName": group, "LogStreamName": "DestinationDelivery"},
        "S3Configuration": {"RoleARN": role_arn, "BucketARN": f"arn:aws:s3:::{error_bucket}"}}
    started = time.time()
    while True:                                    # a new role takes a few seconds to become usable
        try:
            firehose.create_delivery_stream(DeliveryStreamName=stream, DeliveryStreamType="DirectPut", IcebergDestinationConfiguration=config)
            break
        except ClientError as error:
            if time.time() - started > 90 or error.response["Error"]["Code"] != "InvalidArgumentException":
                raise
            time.sleep(6)
    while True:
        d = firehose.describe_delivery_stream(DeliveryStreamName=stream)["DeliveryStreamDescription"]
        if d["DeliveryStreamStatus"] != "CREATING":
            break
        time.sleep(5)
    say(f"stream status {d['DeliveryStreamStatus']} {time.time() - started:.0f} s after the create call; buffer 30 s or 1 MiB, retry duration 0 s")
    if d["DeliveryStreamStatus"] != "ACTIVE":
        say("failure:", json.dumps(d.get("FailureDescription", {}), default=str))
        raise RuntimeError("the stream did not become active")
    return stream


def number(r: dict) -> dict:
    """The row as a Firehose producer would usually send it: the amount as a JSON number, not a string."""
    return dict(r, amount=float(r["amount"])) if isinstance(r.get("amount"), str) and r["amount"].count(".") == 1 and len(r["amount"].split(".")[1]) == 2 else r


def send(stream: str, rows: list) -> str:
    """PutRecordBatch in calls of up to 500 records. A row that is not a dict is sent as the raw string."""
    started = time.perf_counter()
    failed = 0
    codes: set = set()
    for i in range(0, len(rows), 500):
        records = [{"Data": ((json.dumps(r, separators=(",", ":")) if isinstance(r, dict) else r) + "\n").encode()} for r in rows[i:i + 500]]
        out = firehose.put_record_batch(DeliveryStreamName=stream, Records=records)
        failed += out["FailedPutCount"]
        codes |= {r["ErrorCode"] for r in out["RequestResponses"] if r.get("ErrorCode")}
    return f"{len(rows)} records, FailedPutCount {failed}{' ' + str(sorted(codes)) if codes else ''}, {(time.perf_counter() - started) * 1000:.0f} ms"


def show_commit(name: str, expected: int, sent: float, timeout: int = 180) -> None:
    took, snaps = x.wait_rows(name, expected, timeout)
    if took is None:
        say(f"  {name}: {int(snaps[-1].get('total-records', 0)) if snaps else 0} of {expected} rows after {timeout} s; {len(snaps)} snapshots")
        return
    last = snaps[-1]
    say(f"  {name}: snapshot stamped {last['at'] - sent:.1f} s after the send; {last.get('operation')}, {last.get('added-records')} records in "
        f"{last.get('added-data-files')} data files, {int(last.get('added-files-size', 0)) / 1024:.0f} KiB; table total {last.get('total-records')} rows in {len(snaps)} snapshots")


def error_objects(bucket: str) -> list[dict]:
    found = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for obj in page.get("Contents", []):
            body = s3.get_object(Bucket=bucket, Key=obj["Key"])["Body"].read()
            if body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
            for line in body.decode(errors="replace").splitlines():
                if line.strip():
                    try:
                        found.append({"key": obj["Key"], **json.loads(line)})
                    except ValueError:
                        found.append({"key": obj["Key"], "raw": line[:200]})
    return found


def run() -> None:
    say("boto3", boto3.__version__, "| Region", REGION)
    ensure_catalog()
    x.make_bucket("putrows-fh")
    save(bucket_arn=x.BUCKET_ARN, tables=["events_firehose", "events_putrows"])
    fh_arn, pr_arn = x.make_table("events_firehose"), x.make_table("events_putrows")
    error_bucket = f"putrows-fh-errors-{uuid.uuid4().hex[:12]}"
    names.append(error_bucket)
    save(error_bucket=error_bucket)
    s3.create_bucket(Bucket=error_bucket, CreateBucketConfiguration={"LocationConstraint": REGION})
    group = f"/aws/kinesisfirehose/putrows-fh-{uuid.uuid4().hex[:8]}"
    save(log_group=group)
    logs.create_log_group(logGroupName=group)
    logs.create_log_stream(logGroupName=group, logStreamName="DestinationDelivery")
    stream = make_stream(make_role(error_bucket, group), error_bucket, group)

    say("## L. The same 1,000 rows through both paths")
    rows = [x.row(i, "good") for i in range(1000)]
    for round_ in (1, 2, 3):
        sent = time.time()
        say(f"round {round_}: Firehose PutRecordBatch:", send(stream, [number(r) for r in rows]), "| PutRows:", x.put(pr_arn, x.ndjson(rows)))
        show_commit("events_firehose", round_ * 1000, sent)
        show_commit("events_putrows", round_ * 1000, sent)

    say("## M. Records that do not match the table")
    good = [number(x.row(i, "mixed")) for i in range(2)]
    cases = [("user_id is a string of letters", dict(number(x.row(10, "bad-type")), user_id="abc")),
             ("a field the table does not have", dict(number(x.row(11, "extra-field")), colour="blue")),
             ("required event_time missing", {k: v for k, v in number(x.row(12, "missing-required")).items() if k != "event_time"}),
             ("column name in another case", {("Event_Type" if k == "event_type" else k): v for k, v in number(x.row(13, "wrong-case")).items()}),
             ("amount with three decimal places", dict(x.row(14, "three-decimals"), amount=14.201)),
             ("amount as a string, as PutRows takes it", x.row(15, "string-decimal")),
             ("user_id as a string of digits", dict(x.row(16, "digit-string"), user_id="1016")),
             ("not JSON at all", "this is not json")]
    sent = time.time()
    say("Firehose, two good records and eight others, in one PutRecordBatch:", send(stream, good + [c for _, c in cases]))
    for label, case in cases:
        if isinstance(case, dict) and not label.startswith(("amount as a string", "user_id as a string of digits")):
            as_text = lambda r: dict(r, amount=str(r["amount"]) if r["amount"] == 14.201 else f"{r['amount']:.2f}") if isinstance(r.get("amount"), float) else r
            say(f"PutRows, {label}:", x.put(pr_arn, x.ndjson([as_text(r) for r in good + [case]])))
    time.sleep(75)                                 # one buffer interval and the delivery
    table = x.catalog().load_table("lab.events_firehose")
    arrived = [r for r in table.scan().to_arrow().to_pylist() if not r["event_id"].startswith("good-")]
    say(f"rows from that batch in the Firehose table {time.time() - sent:.0f} s later: {len(arrived)}")
    for r in sorted(arrived, key=lambda r: r["event_id"]):
        say(f"  {r['event_id']}: user_id={r['user_id']} amount={r['amount']} event_type={r['event_type']}")
    waited = time.time()
    errors = error_objects(error_bucket)
    while len(errors) < 1 and time.time() - waited < 240:
        time.sleep(15)
        errors = error_objects(error_bucket)
    say(f"records in the error bucket {time.time() - sent:.0f} s after the send: {len(errors)}")
    for e in errors:
        key = "/".join(e["key"].split("/")[:1]) + "/…"
        say(f"  under {key}: errorCode={e.get('errorCode')} | errorMessage={str(e.get('errorMessage'))[:220]} | keys in the error record: {sorted(k for k in e if k != 'key')}")
    try:
        events = logs.get_log_events(logGroupName=group, logStreamName="DestinationDelivery", limit=20)["events"]
        say(f"CloudWatch log events for the stream: {len(events)}")
        for ev in events[:6]:
            say("  ", ev["message"][:300])
    except ClientError as error:
        say("CloudWatch log events:", x.problem(error))

    say("## N. The same record twice")
    twice = [x.row(1, "twice")] * 2
    say("Firehose:", send(stream, [number(r) for r in twice]))
    time.sleep(70)
    table.refresh()
    say("rows with that event_id in the Firehose table:", table.scan(row_filter="event_id == 'twice-1'").to_arrow().num_rows)
    snaps = x.snapshots("events_firehose")
    say(f"Firehose table: {len(snaps)} snapshots, operations {sorted({s.get('operation') for s in snaps})}, {snaps[-1].get('total-data-files')} data files, {snaps[-1].get('total-records')} rows")
    snaps = x.snapshots("events_putrows")
    say(f"PutRows table: {len(snaps)} snapshots, operations {sorted({s.get('operation') for s in snaps})}, {snaps[-1].get('total-data-files')} data files, {snaps[-1].get('total-records')} rows")


def attempt(label: str, call, gone=("ResourceNotFoundException", "NoSuchEntity", "NoSuchBucket", "EntityNotFoundException", "NotFoundException")) -> None:
    last = ""
    for _ in range(20):
        try:
            call()
            return
        except ClientError as error:
            if error.response["Error"]["Code"] in gone:
                return
            last = x.problem(error)[:160]
            time.sleep(6)
    print(f"teardown step failed, {label}:", last.replace(ACCOUNT, "111122223333"))


def remove() -> None:
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    if st.get("stream"):
        attempt("stream", lambda: firehose.delete_delivery_stream(DeliveryStreamName=st["stream"]))
        for _ in range(40):
            try:
                firehose.describe_delivery_stream(DeliveryStreamName=st["stream"])
                time.sleep(5)
            except ClientError:
                break
    if st.get("role"):
        attempt("role policy", lambda: iam.delete_role_policy(RoleName=st["role"], PolicyName="deliver-to-s3-tables"))
        attempt("role", lambda: iam.delete_role(RoleName=st["role"]))
    if st.get("log_group"):
        attempt("log group", lambda: logs.delete_log_group(logGroupName=st["log_group"]))
    if st.get("error_bucket"):
        def empty() -> None:
            for page in s3.get_paginator("list_objects_v2").paginate(Bucket=st["error_bucket"]):
                for obj in page.get("Contents", []):
                    s3.delete_object(Bucket=st["error_bucket"], Key=obj["Key"])
            s3.delete_bucket(Bucket=st["error_bucket"])
        attempt("error bucket", empty)
    if st.get("bucket_arn"):
        arn = st["bucket_arn"]
        for n in st.get("tables", []):
            attempt(f"table {n}", lambda n=n: x.tables.delete_table(tableBucketARN=arn, namespace="lab", name=n))
        attempt("namespace", lambda: x.tables.delete_namespace(tableBucketARN=arn, namespace="lab"))
        attempt("table bucket", lambda: x.tables.delete_table_bucket(tableBucketARN=arn))
    if st.get("created_catalog"):
        attempt("Glue catalog", lambda: glue.delete_catalog(CatalogId="s3tablescatalog"))
    left = {
        "Firehose streams": len([n for n in firehose.list_delivery_streams(Limit=100)["DeliveryStreamNames"] if n.startswith("putrows-fh-")]),
        "IAM roles": len([r for r in iam.list_roles(MaxItems=1000)["Roles"] if r["RoleName"].startswith("putrows-fh-role-")]),
        "error buckets": len([b for b in s3.list_buckets()["Buckets"] if b["Name"].startswith("putrows-fh-errors-")]),
        "log groups": len(logs.describe_log_groups(logGroupNamePrefix="/aws/kinesisfirehose/putrows-fh-")["logGroups"]),
        "table buckets": len([b for b in x.tables.list_table_buckets().get("tableBuckets", []) if b["name"].startswith("putrows-fh-")])}
    try:
        glue.get_catalog(CatalogId="s3tablescatalog")
        catalog = "present"
    except ClientError:
        catalog = "absent"
    print(f"teardown done; what remains: {left}; Glue catalog s3tablescatalog: {catalog}" + (" (created by this run and deleted)" if st.get("created_catalog") and catalog == "absent" else ""))
    STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1] == "teardown":
        remove()
    else:
        try:
            run()
        except Exception as error:
            say("run stopped:", x.problem(error))
        finally:
            remove()
