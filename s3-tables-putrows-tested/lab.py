"""S3 Tables PutRows, tried against a real table: what a producer gets back, how fresh the rows are, and what lands in the table.

Run from AWS CloudShell with a current boto3:

    pip install -q -U boto3
    python3 lab.py run        # about 7 minutes; removes what it created when it ends
    python3 lab.py producer   # about a minute: producer.py against a new table, with two bad rows in the batch
    python3 lab.py teardown   # only needed if a run was interrupted

It creates one table bucket named putrows-lab-..., one namespace and one Iceberg table, and deletes them at the
end. Rows are made-up events. The account ID and the bucket name are masked in what is printed.
"""
from __future__ import annotations

import json
import random
import statistics
import sys
import threading
import time
import uuid
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

STATE = Path("putrows-lab-state.json")
session = boto3.session.Session()
REGION = session.region_name
ACCOUNT = session.client("sts").get_caller_identity()["Account"]
# No SDK retries: the point is to see every answer the service gives.
tables = session.client("s3tables", config=Config(retries={"max_attempts": 1}, read_timeout=120, max_pool_connections=32))
s3 = session.client("s3")
START = time.time()
BUCKET = ""
BUCKET_ARN = ""
TABLE_ARN = ""
READABLE = True     # set to False if the table's metadata file cannot be read from here


def say(*parts) -> None:
    text = " ".join(str(p) for p in parts).replace(ACCOUNT, "111122223333")
    if BUCKET:
        text = text.replace(BUCKET, "amzn-s3-demo-table-bucket")
    print(f"[{time.time() - START:5.0f} s] {text}", flush=True)


def save(values: dict) -> None:
    STATE.write_text(json.dumps({**(json.loads(STATE.read_text()) if STATE.exists() else {}), **values}))


def ndjson(rows: list[dict]) -> bytes:
    return "\n".join(json.dumps(r, separators=(",", ":")) for r in rows).encode()


def row(i: int, marker: str = "m", pad: int = 0) -> dict:
    out = {"event_id": f"{marker}-{i}", "event_time": "2026-12-02T17:00:00Z", "user_id": 1000 + i % 500,
           "amount": f"{(i % 9000) / 100:.2f}", "event_type": ("page_view", "purchase", "refund")[i % 3]}
    if pad:
        out["note"] = "x" * pad
    return out


def put(payload: bytes, fmt: str = "JSON"):
    """One PutRows call. Returns (accepted rows or None, milliseconds, error text)."""
    started = time.perf_counter()
    try:
        response = tables.put_rows(tableARN=TABLE_ARN, payloadFormat=fmt, payload=payload)
        return response.get("acceptedRows"), (time.perf_counter() - started) * 1000, ""
    except ClientError as error:
        e = error.response
        took = (time.perf_counter() - started) * 1000
        return None, took, f"HTTP {e['ResponseMetadata']['HTTPStatusCode']} {e['Error'].get('Code')}: {e['Error'].get('Message', '')[:330]}"
    except Exception as error:      # for example a client-side refusal of an oversized body
        return None, (time.perf_counter() - started) * 1000, f"{type(error).__name__}: {str(error)[:200]}"


def attempt(label: str, payload: bytes) -> None:
    accepted, took, error = put(payload)
    say(f"{label}: " + (f"accepted {accepted} rows in {took:.0f} ms" if not error else f"{error} ({took:.0f} ms)"))


def channel() -> dict:
    try:
        c = tables.get_channel(tableARN=TABLE_ARN)
        return {k: v for k, v in c.items() if k != "ResponseMetadata"}
    except ClientError as error:
        return {"error": f"HTTP {error.response['ResponseMetadata']['HTTPStatusCode']} {error.response['Error'].get('Code')}"}


def snapshots() -> list[dict]:
    """The table's Iceberg snapshots, read from its current metadata file."""
    global READABLE
    if not READABLE:
        return []
    try:
        where = tables.get_table_metadata_location(tableBucketARN=BUCKET_ARN, namespace="lab", name="events")
        location = where.get("metadataLocation")
        if not location:
            return []
        bucket, key = location[5:].split("/", 1)
        meta = json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
    except ClientError as error:
        READABLE = False
        say("the table's metadata file could not be read from here:", error.response["Error"]["Code"], error.response["Error"].get("Message", "")[:160])
        return []
    found = [{"at": s["timestamp-ms"] / 1000, **{k: s.get("summary", {}).get(k) for k in
             ("operation", "added-records", "total-records", "added-data-files", "total-data-files", "added-files-size", "total-files-size")}}
             for s in meta.get("snapshots", [])]
    return sorted(found, key=lambda s: s["at"])        # the metadata file does not list them in time order


def total_records() -> int:
    snaps = snapshots()
    return int(snaps[-1]["total-records"] or 0) if snaps else 0


def wait_committed(expected: int, timeout: int = 300):
    """Polls until the table holds the expected number of rows. Returns the seconds it took to see it, and the snapshot."""
    started = time.time()
    empty = 0
    while time.time() - started < timeout:
        snaps = snapshots()
        if snaps and int(snaps[-1]["total-records"] or 0) >= expected:
            return time.time() - started, snaps[-1], len(snaps)
        if not READABLE:                 # second best: the channel says nothing is buffered, three polls running
            empty = empty + 1 if channel().get("approximateNumberOfBufferedRows") == 0 and time.time() - started > 20 else 0
            if empty >= 3:
                return time.time() - started, {"at": time.time(), "operation": "unknown", "added-records": None, "added-data-files": None, "added-files-size": None, "total-records": expected, "total-data-files": None, "total-files-size": None}, 0
        time.sleep(2)
    return None, None, len(snapshots())


def run() -> None:
    global BUCKET, BUCKET_ARN, TABLE_ARN
    say("boto3", boto3.__version__, "| put_rows in this SDK:", hasattr(tables, "put_rows"), "| Region", REGION)
    BUCKET = f"putrows-lab-{uuid.uuid4().hex[:12]}"
    BUCKET_ARN = tables.create_table_bucket(name=BUCKET)["arn"]
    save({"bucket_arn": BUCKET_ARN})
    tables.create_namespace(tableBucketARN=BUCKET_ARN, namespace=["lab"])
    schema = {"fields": [{"name": "event_id", "type": "string", "required": True},
                         {"name": "event_time", "type": "timestamptz", "required": True},
                         {"name": "user_id", "type": "long", "required": True},
                         {"name": "amount", "type": "decimal(10,2)", "required": False},
                         {"name": "event_type", "type": "string", "required": False},
                         {"name": "note", "type": "string", "required": False}]}
    created = tables.create_table(tableBucketARN=BUCKET_ARN, namespace="lab", name="events", format="ICEBERG", metadata={"iceberg": {"schema": schema}})
    TABLE_ARN = created["tableARN"]
    say("table created; columns:", ", ".join(f"{f['name']} {f['type']}{' required' if f['required'] else ''}" for f in schema["fields"]))
    try:
        m = tables.get_table_maintenance_configuration(tableBucketARN=BUCKET_ARN, namespace="lab", name="events")["configuration"]
        say("maintenance defaults:", json.dumps(m, default=str)[:400])
    except ClientError as error:
        say("maintenance configuration:", error.response["Error"]["Code"])

    say("## A. What a producer gets back")
    say("GetChannel before the first PutRows:", json.dumps(channel(), default=str))
    attempt("two valid rows", ndjson([row(1, "a"), row(2, "a")]))
    say("GetChannel straight afterwards:", json.dumps(channel(), default=str))
    good = [row(3, "a"), row(4, "a"), row(5, "a")]
    bad = dict(row(4, "a"), user_id="not-a-number")
    attempt("three rows, the second with text in a long column", ndjson([good[0], bad, good[2]]))
    attempt("the rows wrapped in a JSON array", json.dumps(good).encode())
    attempt("a row without a required column (user_id)", ndjson([{k: v for k, v in row(6, "a").items() if k != "user_id"}]))
    attempt("a row with null in a required column", ndjson([dict(row(6, "a"), user_id=None)]))
    attempt("a row with a column the table does not have", ndjson([dict(row(6, "a"), colour="blue")]))
    attempt("a row with the column name in another case (User_Id)", ndjson([{("User_Id" if k == "user_id" else k): v for k, v in row(6, "a").items()}]))
    attempt("a long written as a string (\"42\")", ndjson([dict(row(7, "a"), user_id="42")]))
    attempt("a decimal(10,2) given three decimal places (14.201)", ndjson([dict(row(8, "a"), amount="14.201")]))
    attempt("a timestamptz without a zone", ndjson([dict(row(8, "a"), event_time="2026-12-02T17:00:00")]))
    attempt("rows separated by CRLF", ndjson([row(9, "a"), row(10, "a")]).replace(b"\n", b"\r\n"))
    attempt("an empty payload", b"")
    attempt("100,001 rows in one request", ndjson([row(i, "over") for i in range(100_001)]))
    big = ndjson([row(i, "big", pad=1100) for i in range(46_000)])
    attempt(f"a payload of {len(big) / 2**20:.1f} MiB", big)
    took, snap, count = wait_committed(2)
    say(f"rows in the table after section A: {total_records()} (snapshots: {count}); the first commit was visible {took:.0f} s after polling began" if took is not None else "no commit seen within five minutes")
    time.sleep(45)                   # anything else accepted in section A has time to be committed
    base = total_records()
    say(f"rows in the table 45 s later: {base}")

    say("## B. Time from acceptance to a committed snapshot")
    for round_number in range(1, 4):
        batch = ndjson([row(i, f"fresh{round_number}") for i in range(1000)])
        sent = time.time()
        accepted, took, error = put(batch)
        if error:
            say("freshness batch refused:", error)
            continue
        base += accepted
        seen, snap, count = wait_committed(base)
        if seen is None:
            say(f"round {round_number}: 1,000 rows accepted in {took:.0f} ms, not committed within five minutes; channel {json.dumps(channel(), default=str)}")
            continue
        say(f"round {round_number}: 1,000 rows accepted in {took:.0f} ms; snapshot timestamp {snap['at'] - sent:.1f} s after the request was sent, visible to this script after {seen:.1f} s; "
            f"snapshot: {snap['operation']}, {snap['added-records']} records, {snap['added-data-files']} file(s), {snap['added-files-size']} bytes")
        time.sleep(random.uniform(5, 25))        # so the three rounds do not start at the same point of a commit interval

    say("## C. Request time by batch size")
    for size in (1, 100, 1000, 10_000, 100_000):
        payload = ndjson([row(i, f"size{size}") for i in range(size)])
        times = []
        for _ in range(3):
            accepted, took, error = put(payload)
            if error:
                say(f"{size:,} rows: {error}")
                break
            base += accepted
            times.append(took)
        if times:
            say(f"{size:,} rows, {len(payload) / 1024:,.0f} KiB: {', '.join(f'{t:.0f}' for t in times)} ms; best {size / (min(times) / 1000):,.0f} rows/s in one call")

    say("## D. Eight producers for 60 seconds")
    payload = ndjson([row(i, "load") for i in range(10_000)])
    results: list = []
    stop = time.time() + 60

    def producer() -> None:
        while time.time() < stop:
            accepted, took, error = put(payload)
            results.append((accepted or 0, took, error.split(":")[0] if error else ""))
            if error:
                time.sleep(0.2)

    threads = [threading.Thread(target=producer) for _ in range(8)]
    started = time.time()
    for t in threads:
        t.start()
    during = []
    while any(t.is_alive() for t in threads):
        time.sleep(10)
        c = channel()
        during.append(f"{time.time() - started:.0f}s:{c.get('approximateNumberOfBufferedRows', c)}")
    elapsed = time.time() - started
    ok = [r for r in results if not r[2]]
    rows_sent = sum(r[0] for r in ok)
    errors: dict = {}
    for r in results:
        if r[2]:
            errors[r[2]] = errors.get(r[2], 0) + 1
    lat = sorted(r[1] for r in ok)
    say(f"{len(ok)} requests accepted, {rows_sent:,} rows, {rows_sent * len(payload) / 10_000 / 2**20 / elapsed:.1f} MiB/s, {rows_sent / elapsed:,.0f} rows/s; "
        f"request time median {statistics.median(lat):.0f} ms, p99 {lat[int(len(lat) * 0.99) - 1]:.0f} ms; refused: {errors or 'none'}")
    say("buffered rows reported by GetChannel during the load:", " ".join(during))
    base += rows_sent
    seen, snap, count = wait_committed(base, timeout=420)
    say(f"all rows committed {seen:.0f} s after the load stopped; channel now {json.dumps(channel(), default=str)}" if seen is not None
        else f"not all rows committed within seven minutes: table has {total_records():,} of {base:,}; channel {json.dumps(channel(), default=str)}")

    say("## E. What is in the table")
    snaps = snapshots()
    say(f"rows accepted by PutRows in this run: {base:,}; total-records in the latest snapshot: {total_records():,}")
    say(f"{len(snaps)} snapshots; operations: {sorted({s['operation'] for s in snaps})}")
    for s in snaps[-16:]:
        files, size = int(s["added-data-files"] or 0), int(s["added-files-size"] or 0)
        say(f"  snapshot at +{s['at'] - START:.0f} s: {s['operation']}, {int(s['added-records'] or 0):,} records in {files} file(s), {size / 2**20:.2f} MiB")
    last = snaps[-1] if snaps else {}
    if last:
        say(f"data files in the table: {last['total-data-files']}, {int(last['total-files-size'] or 0) / 2**20:.1f} MiB in Parquet for {base * len(payload) / 10_000 / 2**20:.0f} MiB of JSON at the load test's row size")
    same = ndjson([row(1, "dup")])
    put(same), put(same)
    took, snap, count = wait_committed(base + 2)
    say(f"the same single-row payload sent twice: table grew by {total_records() - base} rows")


def producer_demo() -> None:
    """Runs producer.py against a new table: a batch with two bad rows in it, then a check of what was committed."""
    global BUCKET, BUCKET_ARN, TABLE_ARN
    import producer
    BUCKET = f"putrows-lab-{uuid.uuid4().hex[:12]}"
    BUCKET_ARN = tables.create_table_bucket(name=BUCKET)["arn"]
    save({"bucket_arn": BUCKET_ARN})
    tables.create_namespace(tableBucketARN=BUCKET_ARN, namespace=["lab"])
    schema = {"fields": [{"name": "event_id", "type": "string", "required": True}, {"name": "event_time", "type": "timestamptz", "required": True},
                         {"name": "user_id", "type": "long", "required": True}, {"name": "amount", "type": "decimal(10,2)", "required": False},
                         {"name": "event_type", "type": "string", "required": False}, {"name": "note", "type": "string", "required": False}]}
    TABLE_ARN = tables.create_table(tableBucketARN=BUCKET_ARN, namespace="lab", name="events", format="ICEBERG", metadata={"iceberg": {"schema": schema}})["tableARN"]
    rows = [row(i, "p") for i in range(5000)]
    rows[17] = dict(rows[17], user_id="seventeen")             # wrong type
    del rows[4321]["event_time"]                               # required column missing
    started = time.perf_counter()
    result = producer.send(tables, TABLE_ARN, rows)
    say(f"producer.send with 5,000 rows, two of them bad: accepted {result.accepted}, requests {result.requests}, retries {result.retries}, {(time.perf_counter() - started) * 1000:.0f} ms")
    for bad, reason in result.dead_letters:
        say(f"  set aside: event_id {bad.get('event_id')}: {reason}")
    seen, snap, count = wait_committed(result.accepted)
    say(f"rows in the table: {total_records():,}, committed {seen:.0f} s after polling began" if seen is not None else "not committed within five minutes")


def teardown() -> None:
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    arn = st.get("bucket_arn")
    if arn:
        for call in (lambda: tables.delete_table(tableBucketARN=arn, namespace="lab", name="events"),
                     lambda: tables.delete_namespace(tableBucketARN=arn, namespace="lab"),
                     lambda: tables.delete_table_bucket(tableBucketARN=arn)):
            for _ in range(20):
                try:
                    call()
                    break
                except ClientError as error:
                    if error.response["Error"]["Code"] in ("NotFoundException",):
                        break
                    last = error.response["Error"]["Code"] + ": " + error.response["Error"].get("Message", "")[:120]
                    time.sleep(6)
            else:
                print("teardown step failed:", last.replace(ACCOUNT, "111122223333"))
    left = [b["name"] for b in tables.list_table_buckets().get("tableBuckets", []) if b["name"].startswith("putrows-lab-")]
    print(f"teardown done: {len(left)} lab table buckets remain")
    if not left:
        STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1] == "teardown":
        teardown()
    elif sys.argv[1] == "producer":
        try:
            producer_demo()
        except Exception as error:
            print("producer demo stopped:", type(error).__name__, str(error)[:300].replace(ACCOUNT, "111122223333"))
        finally:
            teardown()
    else:
        try:
            run()
        except Exception as error:
            print("run stopped:", type(error).__name__, str(error)[:300].replace(ACCOUNT, "111122223333"))
        finally:
            teardown()
