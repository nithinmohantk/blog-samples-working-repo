"""S3 Tables PutRows, the cases the first lab left out: Avro, a partitioned table, a schema change during writes,
reading the rows back with PyIceberg and DuckDB, and the request-rate limit.

Run from AWS CloudShell:

    pip install -q -U boto3 fastavro "pyiceberg[pyarrow]" duckdb aiohttp
    python3 extras.py run                 # about 6 minutes; removes what it created when it ends
    python3 extras.py run I K             # only some sections: G Avro, H partitions, I schema change, J reading, K rate limit
    python3 extras.py schema-wait         # up to 40 minutes: how long a schema change stays refused after the last write
    python3 extras.py compaction-start    # about 9 minutes: a table with 16 small commits, left in place
    python3 extras.py compaction-check    # any time later: maintenance job status and the table's snapshots
    python3 extras.py compaction-teardown # removes that table
    python3 extras.py teardown            # only needed if "run" was interrupted

Rows are made-up events. The account ID and the bucket name are masked in what is printed.
"""
from __future__ import annotations

import asyncio
import datetime
import decimal
import io
import json
import sys
import threading
import time
import uuid
from pathlib import Path

import boto3
from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import ClientError

import producer

STATE = Path("putrows-extras-state.json")
COMPACT = Path("putrows-compaction-state.json")
session = boto3.session.Session()
REGION = session.region_name
ACCOUNT = session.client("sts").get_caller_identity()["Account"]
tables = session.client("s3tables", config=Config(retries={"max_attempts": 1}, read_timeout=120))
s3 = session.client("s3")
START = time.time()
BUCKET = ""
BUCKET_ARN = ""


def say(*parts) -> None:
    text = " ".join(str(p) for p in parts).replace(ACCOUNT, "111122223333")
    if BUCKET:
        text = text.replace(BUCKET, "amzn-s3-demo-table-bucket")
    print(f"[{time.time() - START:5.0f} s] {text}", flush=True)


def problem(error: Exception) -> str:
    if isinstance(error, ClientError):
        e = error.response
        return f"HTTP {e['ResponseMetadata']['HTTPStatusCode']} {e['Error'].get('Code')}: {e['Error'].get('Message', '')[:300]}"
    return f"{type(error).__name__}: {str(error)[:300]}"


def ndjson(rows: list[dict]) -> bytes:
    return "\n".join(json.dumps(r, separators=(",", ":")) for r in rows).encode()


def row(i: int, marker: str, **extra) -> dict:
    return {"event_id": f"{marker}-{i}", "event_time": "2026-12-02T19:00:00Z", "user_id": 1000 + i % 500,
            "amount": f"{(i % 9000) / 100:.2f}", "event_type": ("page_view", "purchase", "refund")[i % 3], **extra}


def put(arn: str, payload: bytes, fmt: str = "JSON") -> str:
    started = time.perf_counter()
    try:
        accepted = tables.put_rows(tableARN=arn, payloadFormat=fmt, payload=payload)["acceptedRows"]
        return f"accepted {accepted} rows in {(time.perf_counter() - started) * 1000:.0f} ms"
    except Exception as error:
        return problem(error)


def snapshots(name: str) -> list[dict]:
    """The table's Iceberg snapshots, oldest first, read from its current metadata file."""
    location = tables.get_table_metadata_location(tableBucketARN=BUCKET_ARN, namespace="lab", name=name).get("metadataLocation")
    if not location:
        return []
    bucket, key = location[5:].split("/", 1)
    meta = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
    return sorted(({"at": s["timestamp-ms"] / 1000, **s.get("summary", {})} for s in meta.get("snapshots", [])), key=lambda s: s["at"])


def wait_rows(name: str, expected: int, timeout: int = 240):
    started = time.time()
    while time.time() - started < timeout:
        snaps = snapshots(name)
        if snaps and int(snaps[-1].get("total-records", 0)) >= expected:
            return time.time() - started, snaps
        time.sleep(2)
    return None, snapshots(name)


def make_bucket(prefix: str) -> None:
    global BUCKET, BUCKET_ARN
    BUCKET = f"{prefix}-{uuid.uuid4().hex[:12]}"
    BUCKET_ARN = tables.create_table_bucket(name=BUCKET)["arn"]
    tables.create_namespace(tableBucketARN=BUCKET_ARN, namespace=["lab"])


FIELDS = [("event_id", "string", True), ("event_time", "timestamptz", True), ("user_id", "long", True),
          ("amount", "decimal(10,2)", False), ("event_type", "string", False)]


def make_table(name: str, extra_fields=(), partition_on: str | None = None) -> str:
    fields = [{"id": i + 1, "name": n, "type": t, "required": r} for i, (n, t, r) in enumerate(list(FIELDS) + list(extra_fields))]
    metadata = {"schema": {"fields": fields}}
    if partition_on:
        source = next(f["id"] for f in fields if f["name"] == partition_on)
        metadata["partitionSpec"] = {"fields": [{"sourceId": source, "transform": "identity", "name": partition_on}]}
    return tables.create_table(tableBucketARN=BUCKET_ARN, namespace="lab", name=name, format="ICEBERG", metadata={"iceberg": metadata})["tableARN"]


def catalog():
    """PyIceberg on the S3 Tables Iceberg REST endpoint, with this session's credentials."""
    from pyiceberg.catalog import load_catalog
    c = session.get_credentials().get_frozen_credentials()
    return load_catalog("s3tables", **{"type": "rest", "uri": f"https://s3tables.{REGION}.amazonaws.com/iceberg", "warehouse": BUCKET_ARN,
                                      "rest.sigv4-enabled": "true", "rest.signing-name": "s3tables", "rest.signing-region": REGION,
                                      "s3.access-key-id": c.access_key, "s3.secret-access-key": c.secret_key, "s3.session-token": c.token or "", "s3.region": REGION})


def section_avro(arn: str) -> int:
    say("## G. Avro payloads")
    from fastavro import parse_schema, writer

    def ocf(schema: dict, rows: list[dict], codec: str = "null") -> bytes:
        out = io.BytesIO()
        writer(out, parse_schema(schema), rows, codec=codec)
        return out.getvalue()

    when = datetime.datetime(2026, 12, 2, 19, 0, tzinfo=datetime.timezone.utc)
    base = [{"name": "event_id", "type": "string"}, {"name": "event_time", "type": {"type": "long", "logicalType": "timestamp-micros"}},
            {"name": "user_id", "type": "long"},
            {"name": "amount", "type": ["null", {"type": "bytes", "logicalType": "decimal", "precision": 10, "scale": 2}]},
            {"name": "event_type", "type": ["null", "string"]}]
    rows = [{"event_id": f"avro-{i}", "event_time": when, "user_id": 1000 + i, "amount": decimal.Decimal("12.50"), "event_type": "purchase"} for i in range(1000)]
    schema = {"type": "record", "name": "Row", "fields": base}
    plain = ocf(schema, rows)
    say(f"1,000 rows as an Avro object container file, {len(plain) / 1024:.0f} KiB (the same rows as NDJSON: {len(ndjson([row(i, 'x') for i in range(1000)])) / 1024:.0f} KiB):", put(arn, plain, "AVRO"))
    say("the same file with the deflate codec:", put(arn, ocf(schema, rows, "deflate"), "AVRO"))
    wrong = {"type": "record", "name": "Row", "fields": [dict(f, type="string") if f["name"] == "user_id" else f for f in base]}
    say("user_id declared as a string in the writer schema:", put(arn, ocf(wrong, [dict(r, user_id="abc") for r in rows[:3]]), "AVRO"))
    extra = {"type": "record", "name": "Row", "fields": base + [{"name": "colour", "type": "string"}]}
    say("a field the table does not have:", put(arn, ocf(extra, [dict(r, colour="blue") for r in rows[:3]]), "AVRO"))
    fewer = {"type": "record", "name": "Row", "fields": [f for f in base if f["name"] not in ("amount", "event_type")]}
    say("the two optional columns left out of the writer schema:", put(arn, ocf(fewer, [{k: r[k] for k in ("event_id", "event_time", "user_id")} for r in rows[:3]]), "AVRO"))
    say("the Avro bytes sent with payloadFormat JSON:", put(arn, plain, "JSON"))
    return 0


def section_partitions() -> None:
    say("## H. A partitioned table")
    try:
        arn = make_table("by_tenant", extra_fields=[("tenant", "string", True)], partition_on="tenant")
    except Exception as error:
        say("a table partitioned by identity(tenant) could not be created through CreateTable:", problem(error))
        return
    say("table created, partitioned by identity(tenant)")
    say("10,000 rows across 50 tenants:", put(arn, ndjson([row(i, "p50", tenant=f"t{i % 50:04d}") for i in range(10_000)])))
    took, snaps = wait_rows("by_tenant", 10_000)
    if snaps:
        last = snaps[-1]
        say(f"commit after {took:.0f} s of polling: {last.get('added-records')} records in {last.get('added-data-files')} data files, {last.get('changed-partition-count')} partitions changed, {int(last.get('added-files-size', 0)) / 1024:.0f} KiB")
    say("1,000 rows, each for a different tenant:", put(arn, ndjson([row(i, "p1000", tenant=f"u{i:05d}") for i in range(1000)])))
    say("1,001 rows, each for a different tenant:", put(arn, ndjson([row(i, "p1001", tenant=f"v{i:05d}") for i in range(1001)])))
    took, snaps = wait_rows("by_tenant", 11_000)
    if snaps and took is not None:
        last = snaps[-1]
        say(f"commit of the 1,000-tenant request: {last.get('added-records')} records in {last.get('added-data-files')} data files, {last.get('changed-partition-count')} partitions changed; table now has {last.get('total-data-files')} data files")


def section_schema(arn: str, window: int = 180, pause: int = 3) -> None:
    say("## I. A schema change while rows are buffered")
    from pyiceberg.types import StringType
    table = catalog().load_table("lab.events")
    say("PyIceberg loaded the table through the Iceberg REST endpoint; columns:", ", ".join(f.name for f in table.schema().fields))
    say("100 rows sent:", put(arn, ndjson([row(i, "before-change") for i in range(100)])))
    sent = time.time()
    outcome = None
    seen_errors: set = set()
    while time.time() - sent < window:
        try:
            table = catalog().load_table("lab.events")          # a fresh view of the table on every attempt
            with table.update_schema() as update:
                update.add_column("source", StringType())
            outcome = time.time() - sent
            break
        except Exception as error:
            text = problem(error)
            if text not in seen_errors:
                seen_errors.add(text)
                say(f"add column 'source', {time.time() - sent:.1f} s after the rows were accepted:", text)
            time.sleep(pause)
    say(f"add column 'source' succeeded {outcome:.0f} s after the rows were accepted" if outcome is not None else f"the column could not be added within {window // 60} minutes; channel: {json.dumps({k: v for k, v in tables.get_channel(tableARN=arn).items() if k != 'ResponseMetadata'}, default=str)}; snapshots: {len(snapshots('events'))}")
    if outcome is None:
        return
    changed = time.time()
    while time.time() - changed < 60:
        result = put(arn, ndjson([row(1, "after-change", source="mobile")]))
        if result.startswith("accepted"):
            say(f"a row with the new column was accepted {time.time() - changed:.1f} s after the change; earlier attempts were refused" if time.time() - changed > 1.5
                else f"a row with the new column was accepted at once ({time.time() - changed:.1f} s after the change)")
            break
        if not getattr(section_schema, "said2", False):
            say("a row with the new column, straight after the change:", result)
            section_schema.said2 = True
        time.sleep(1)
    say("a row in the old shape, without the new column:", put(arn, ndjson([row(2, "after-change")])))


def section_read(arn: str) -> None:
    say("## J. Reading the rows with PyIceberg and DuckDB")
    import duckdb
    batch = ndjson([row(i, "read") for i in range(500)])
    say("500 rows sent:", put(arn, batch))
    say("the same 500 rows sent again, as a retry after a lost response would:", put(arn, batch))
    sent = time.time()
    table = catalog().load_table("lab.events")
    seen = None
    while time.time() - sent < 120:
        table.refresh()
        data = table.scan(row_filter="event_id >= 'read-' and event_id < 'read.'", selected_fields=("event_id", "event_time", "amount")).to_arrow()
        if data.num_rows >= 1000:
            seen = time.time() - sent
            break
        time.sleep(2)
    if seen is None:
        say("the rows were not readable within two minutes")
        return
    say(f"a PyIceberg scan returned the rows {seen:.0f} s after they were accepted: {data.num_rows} rows")
    con = duckdb.connect()
    con.register("events", data)
    total, distinct = con.execute("select count(*), count(distinct event_id) from events").fetchone()
    kept = con.execute("select count(*) from (select * from events qualify row_number() over (partition by event_id order by event_time) = 1)").fetchone()[0]
    say(f"DuckDB over the scan: {total} rows, {distinct} distinct event_id; after keeping one row per event_id: {kept} rows")
    whole = table.scan(selected_fields=("event_id",)).to_arrow()
    say(f"whole table through PyIceberg: {whole.num_rows:,} rows; total-records in the latest snapshot: {int(snapshots('events')[-1].get('total-records', 0)):,}")


def section_throttle(arn: str) -> None:
    say("## K. The request-rate limit")
    import aiohttp
    captured: dict = {}

    def capture(request, **_):
        # The SDK sends the payload as an aws-chunked stream with a checksum trailer. Reading it here gives the exact
        # bytes for the wire; the SDK's own send is replaced by a canned answer, since the stream is now used up.
        body = request.body.read() if hasattr(request.body, "read") else request.body
        captured.update(url=request.url, headers=dict(request.headers), body=body)
        canned = type("Raw", (), {"stream": lambda self, **_: iter([b'{"acceptedRows":0}']), "read": lambda self, *a: b'{"acceptedRows":0}', "close": lambda self: None})()
        return AWSResponse(request.url, 200, {"content-type": "application/json"}, canned)

    tables.meta.events.register("before-send.s3tables.PutRows", capture)
    put(arn, ndjson([row(1, "rate")]))
    tables.meta.events.unregister("before-send.s3tables.PutRows", capture)
    headers = {k: (v.decode() if isinstance(v, bytes) else v) for k, v in captured["headers"].items() if k.lower() not in ("content-length", "transfer-encoding")}
    host = captured["url"].split("/")[2].replace(ACCOUNT, "111122223333")
    say(f"a one-row request signed by the SDK and not sent; endpoint host {host}; {len(captured['body'])} bytes on the wire")
    per_second: dict = {}
    sample: dict = {}
    stop = time.time() + 15
    began = time.time()

    async def worker(http) -> None:
        while time.time() < stop:
            try:
                async with http.post(captured["url"], data=captured["body"], headers=headers, skip_auto_headers=("User-Agent", "Content-Type")) as response:
                    second = int(time.time() - began)
                    per_second.setdefault(second, {}).setdefault(response.status, 0)
                    per_second[second][response.status] += 1
                    if response.status != 200 and response.status not in sample:
                        sample[response.status] = ((await response.text())[:300], {k: v for k, v in response.headers.items() if k.lower() in ("retry-after", "x-amzn-errortype", "content-type")})
            except Exception as error:
                per_second.setdefault(int(time.time() - began), {}).setdefault(type(error).__name__, 0)
                per_second[int(time.time() - began)][type(error).__name__] += 1
                sample.setdefault(type(error).__name__, (str(error)[:200], {}))
                await asyncio.sleep(0.05)

    async def blast() -> None:
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=400)) as http:
            await asyncio.gather(*(worker(http) for _ in range(400)))

    result: dict = {}

    def with_producer() -> None:
        time.sleep(4)                      # start once the blast is at full rate
        rows = [row(i, "retry") for i in range(200)]
        total = producer.Result()
        for _ in range(10):
            try:
                r = producer.send(tables, arn, rows)
                total.accepted += r.accepted
                total.requests += r.requests
                total.retries += r.retries
            except Exception as error:
                result.setdefault("failed", []).append(problem(error)[:120])
        result["total"] = total

    side = threading.Thread(target=with_producer)
    side.start()
    asyncio.run(blast())
    side.join()
    say("the same signed one-row request replayed over 400 connections for 15 seconds; responses per second by HTTP status:")
    for second in sorted(per_second):
        say(f"  second {second:>2}: " + ", ".join(f"{status}: {count}" for status, count in sorted(per_second[second].items(), key=lambda kv: str(kv[0]))))
    totals: dict = {}
    for counts in per_second.values():
        for status, count in counts.items():
            totals[status] = totals.get(status, 0) + count
    say("totals:", totals, "| best second for accepted requests:", max((c.get(200, 0) for c in per_second.values()), default=0))
    for status, (body, extra) in sample.items():
        say(f"a {status} response: {body} | headers: {json.dumps(extra)}")
    total = result.get("total")
    if total:
        say(f"producer.send during the blast, ten batches of 200 rows: accepted {total.accepted}, requests {total.requests}, retries {total.retries}, batches that gave up: {len(result.get('failed', []))}")
        for failure in result.get("failed", [])[:2]:
            say("  gave up with:", failure)


def run() -> None:
    say("boto3", boto3.__version__, "| Region", REGION)
    make_bucket("putrows-lab")
    STATE.write_text(json.dumps({"bucket_arn": BUCKET_ARN, "tables": ["events", "by_tenant"]}))
    arn = make_table("events")
    wanted = [w.upper() for w in sys.argv[2:]] or ["G", "H", "I", "J", "K"]
    sections = {"G": lambda: section_avro(arn), "H": section_partitions, "I": lambda: section_schema(arn), "J": lambda: section_read(arn), "K": lambda: section_throttle(arn)}
    for letter in wanted:
        try:
            sections[letter]()
        except Exception as error:
            say("section stopped:", problem(error))


def remove(state: Path) -> None:
    st = json.loads(state.read_text()) if state.exists() else {}
    arn = st.get("bucket_arn")
    if arn:
        steps = [lambda n=n: tables.delete_table(tableBucketARN=arn, namespace="lab", name=n) for n in st.get("tables", [])]
        steps += [lambda: tables.delete_namespace(tableBucketARN=arn, namespace="lab"), lambda: tables.delete_table_bucket(tableBucketARN=arn)]
        for call in steps:
            last = ""
            for _ in range(20):
                try:
                    call()
                    break
                except ClientError as error:
                    if error.response["Error"]["Code"] == "NotFoundException":
                        break
                    last = problem(error)[:160]
                    time.sleep(6)
            else:
                print("teardown step failed:", last.replace(ACCOUNT, "111122223333"))
    left = [b["name"] for b in tables.list_table_buckets().get("tableBuckets", []) if b["name"].startswith("putrows-")]
    print(f"teardown done: lab table buckets that remain: {len(left)}")
    state.unlink(missing_ok=True)


SCHEMA = Path("putrows-schema-state.json")


def schema_wait() -> None:
    """How long after the last PutRows request a schema change is refused. Up to 40 minutes; removes what it created."""
    from pyiceberg.types import StringType
    say("boto3", boto3.__version__, "| Region", REGION)
    make_bucket("putrows-schema")
    SCHEMA.write_text(json.dumps({"bucket_arn": BUCKET_ARN, "tables": ["events", "control"]}))
    make_table("control")
    started = time.time()
    try:
        with catalog().load_table("lab.control").update_schema() as update:
            update.add_column("source", StringType())
        say(f"control, a table PutRows never wrote to: add column 'source' succeeded in {time.time() - started:.1f} s")
    except Exception as error:
        say("control, a table PutRows never wrote to: add column 'source':", problem(error))
    section_schema(make_table("events"), window=2400, pause=20)


def compaction_start() -> None:
    make_bucket("putrows-compact")
    COMPACT.write_text(json.dumps({"bucket_arn": BUCKET_ARN, "bucket": BUCKET, "tables": ["events"], "started": time.time()}))
    arn = make_table("events")
    for i in range(16):                              # one small commit every half minute
        say(f"batch {i + 1} of 16:", put(arn, ndjson([row(n, f"c{i}") for n in range(2000)])))
        time.sleep(31)
    took, snaps = wait_rows("events", 32_000)
    say(f"{len(snaps)} snapshots, {snaps[-1].get('total-data-files')} data files, {int(snaps[-1].get('total-files-size', 0)) / 1024:.0f} KiB; the table is left in place for compaction")
    compaction_check()


def compaction_check() -> None:
    global BUCKET, BUCKET_ARN
    st = json.loads(COMPACT.read_text())
    BUCKET, BUCKET_ARN = st["bucket"], st["bucket_arn"]
    say(f"table age: {(time.time() - st['started']) / 60:.0f} minutes")
    try:
        status = tables.get_table_maintenance_job_status(tableBucketARN=BUCKET_ARN, namespace="lab", name="events")["status"]
        say("maintenance job status:", json.dumps(status, default=str))
    except Exception as error:
        say("maintenance job status:", problem(error))
    snaps = snapshots("events")
    operations: dict = {}
    for s in snaps:
        operations[s.get("operation")] = operations.get(s.get("operation"), 0) + 1
    last = snaps[-1]
    say(f"{len(snaps)} snapshots by operation: {operations}; latest: {last.get('operation')} at {datetime.datetime.fromtimestamp(last['at'], datetime.timezone.utc):%H:%M:%S} UTC, "
        f"{last.get('total-data-files')} data files, {last.get('total-records')} records, {int(last.get('total-files-size', 0)) / 1024:.0f} KiB")
    for s in snaps:
        if s.get("operation") != "append":
            say(f"  {s.get('operation')} at {datetime.datetime.fromtimestamp(s['at'], datetime.timezone.utc):%H:%M:%S} UTC: added {s.get('added-data-files')} files, removed {s.get('deleted-data-files')} files, {s.get('total-data-files')} data files afterwards")


if __name__ == "__main__":
    command = sys.argv[1]
    if command == "teardown":
        remove(STATE)
    elif command == "schema-wait":
        try:
            schema_wait()
        finally:
            remove(SCHEMA)
    elif command == "compaction-start":
        compaction_start()
    elif command == "compaction-check":
        compaction_check()
    elif command == "compaction-teardown":
        remove(COMPACT)
    else:
        try:
            run()
        finally:
            remove(STATE)
