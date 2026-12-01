"""Athena engine version 3 beside Athena powered by DuckDB (preview): the same queries on two engines.

Run from AWS CloudShell in a Region where the DuckDB engine is in preview:

    python3 lab.py setup      # bucket, Glue database, two workgroups, generated tables
    python3 lab.py compat     # short statements written for engine version 3, tried on both
    python3 lab.py perf       # the timed queries, three runs each on each engine
    python3 lab.py teardown   # removes everything setup created

All data is generated. Costs are worked out from what each query reports: bytes scanned for
engine version 3, DPU and time for DuckDB. Nothing is printed that identifies the account.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
import uuid
from pathlib import Path

import boto3

STATE = Path("lab-state.json")
DB = "duck_lab"
ROWS_MILLIONS = 200          # orders rows; each million is one sequence() pass
V3_PRICE_PER_TB = 5.00       # USD, per TB scanned, 10 MB minimum per query (Athena pricing page)
DPU_HOUR_PRICE = 0.35        # USD, per DPU-hour, 100 ms minimum (Athena pricing page examples)

session = boto3.session.Session()
athena = session.client("athena")
s3 = session.client("s3")
glue = session.client("glue")


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(values: dict) -> None:
    STATE.write_text(json.dumps({**state(), **values}, indent=1))


def run(sql: str, workgroup: str, wait: int = 900) -> dict:
    """Runs one statement and returns its state, statistics and first rows."""
    try:
        qid = athena.start_query_execution(
            QueryString=sql, WorkGroup=workgroup,
            QueryExecutionContext={"Catalog": "AwsDataCatalog", "Database": DB})["QueryExecutionId"]
    except Exception as error:  # rejected before it started
        return {"state": "REJECTED", "error": str(error).split(": ", 1)[-1][:160]}
    deadline = time.monotonic() + wait
    while True:
        execution = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        status = execution["Status"]["State"]
        if status in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        if time.monotonic() > deadline:
            athena.stop_query_execution(QueryExecutionId=qid)
            return {"state": "TIMEOUT"}
        time.sleep(0.4)
    out = {"state": status, "stats": execution.get("Statistics", {})}
    if status != "SUCCEEDED":
        reason = execution["Status"].get("StateChangeReason", "") or str(execution["Status"].get("AthenaError", ""))
        out["error"] = " ".join(reason.split())[:160]
        return out
    try:
        rows = athena.get_query_results(QueryExecutionId=qid, MaxResults=6)["ResultSet"]["Rows"]
        out["rows"] = [[c.get("VarCharValue") for c in r["Data"]] for r in rows]
    except Exception as error:
        out["rows_error"] = str(error)[:120]
    return out


def must(sql: str, workgroup: str) -> dict:
    result = run(sql, workgroup)
    if result["state"] != "SUCCEEDED":
        sys.exit(f"setup statement failed on {workgroup}: {result.get('error')}\n{sql[:200]}")
    return result


# ---------------------------------------------------------------------------------------------
def setup() -> None:
    region = session.region_name
    versions = [v["SelectedEngineVersion"] for v in athena.list_engine_versions()["EngineVersions"]]
    print("engine versions offered here:", versions)
    duck = next((v for v in versions if "duck" in v.lower()), None)
    v3 = next((v for v in versions if v == "Athena engine version 3"), None)
    if not duck or not v3:
        sys.exit("this Region does not offer both engines")

    bucket = state().get("bucket") or f"duck-lab-{uuid.uuid4().hex[:12]}"
    if "bucket" not in state():
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": region})
        s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={
            "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": True, "RestrictPublicBuckets": True})
        save({"bucket": bucket})
    for name, engine in (("duck-lab-v3", v3), ("duck-lab-duckdb", duck)):
        try:
            athena.create_work_group(Name=name, Configuration={
                "ResultConfiguration": {"OutputLocation": f"s3://{bucket}/results/{name}/"},
                "EngineVersion": {"SelectedEngineVersion": engine},
                "EnforceWorkGroupConfiguration": False,
                "PublishCloudWatchMetricsEnabled": False})
            print("created workgroup", name, "on", engine)
        except athena.exceptions.InvalidRequestException as error:
            print("workgroup", name, ":", str(error)[-30:])
        # A workgroup that enforces its own output location refuses CTAS with external_location.
        athena.update_work_group(WorkGroup=name, ConfigurationUpdates={"EnforceWorkGroupConfiguration": False})
    save({"v3": "duck-lab-v3", "duck": "duck-lab-duckdb", "engines": {"v3": v3, "duck": duck}})
    try:
        glue.create_database(DatabaseInput={"Name": DB})
    except glue.exceptions.AlreadyExistsException:
        pass

    wg = "duck-lab-v3"   # engine version 3 writes the data, so both engines read the same files
    loc = f"s3://{bucket}/data"
    must(f"""CREATE TABLE IF NOT EXISTS customers WITH (format='PARQUET', external_location='{loc}/customers/') AS
             SELECT c AS customer_id, 'customer-' || cast(c AS varchar) AS name,
                    element_at(ARRAY['IE','GB','DE','FR','ES','NL','SE','US'], 1 + c % 8) AS country,
                    element_at(ARRAY['retail','trade','public'], 1 + c % 3) AS segment
             FROM (SELECT a * 1000 + b AS c FROM UNNEST(sequence(0, 999)) AS x(a) CROSS JOIN UNNEST(sequence(1, 1000)) AS y(b))""", wg)
    must(f"""CREATE TABLE IF NOT EXISTS products WITH (format='PARQUET', external_location='{loc}/products/') AS
             SELECT p AS product_id, 'product-' || cast(p AS varchar) AS title,
                    element_at(ARRAY['tools','garden','kitchen','office','toys'], 1 + p % 5) AS category,
                    cast(1 + (p * 37) % 400 AS decimal(10,2)) AS list_price
             FROM (SELECT a * 1000 + b AS p FROM UNNEST(sequence(0, 19)) AS x(a) CROSS JOIN UNNEST(sequence(1, 1000)) AS y(b))""", wg)
    must(f"""CREATE EXTERNAL TABLE IF NOT EXISTS orders (order_id bigint, customer_id bigint, product_id bigint, quantity int,
                    amount decimal(12,2), order_ts timestamp, note string)
             PARTITIONED BY (order_month string) STORED AS PARQUET LOCATION '{loc}/orders/'""", wg)
    done = state().get("loaded", 0)
    for m in range(done, ROWS_MILLIONS, 10):
        # Ten million rows per statement, spread over the twelve months of 2026.
        must(f"""INSERT INTO orders
                 SELECT id, 1 + (id * 7919) % 1000000, 1 + (id * 104729) % 20000, cast(1 + id % 5 AS integer),
                        cast(((id * 31) % 50000) / 100.0 AS decimal(12,2)),
                        date_add('second', cast((id * 131) % 31536000 AS bigint), timestamp '2026-01-01 00:00:00'),
                        CASE WHEN id % 50 = 0 THEN '{{"channel":"web","coupon":"C' || cast(id % 97 AS varchar) || '"}}' ELSE '{{"channel":"store"}}' END,
                        date_format(date_add('second', cast((id * 131) % 31536000 AS bigint), timestamp '2026-01-01 00:00:00'), '%Y-%m')
                 FROM (SELECT cast({m} AS bigint) * 1000000 + a * 1000 + b AS id
                       FROM UNNEST(sequence(0, 9999)) AS x(a) CROSS JOIN UNNEST(sequence(1, 1000)) AS y(b))""", wg)
        save({"loaded": m + 10})
        print(f"orders: {m + 10} million rows loaded", flush=True)
    must(f"""CREATE TABLE IF NOT EXISTS orders_iceberg WITH (table_type='ICEBERG', is_external=false, format='PARQUET',
                    location='{loc}/orders_iceberg/', partitioning=ARRAY['month(order_ts)']) AS
             SELECT order_id, customer_id, product_id, quantity, amount, order_ts FROM orders WHERE order_month IN ('2026-01','2026-02','2026-03')""", wg)
    for table in ("customers", "products", "orders", "orders_iceberg"):
        print(table, "rows:", must(f"SELECT count(*) FROM {table}", wg)["rows"][1][0])
    size = sum(o["Size"] for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="data/") for o in page.get("Contents", []))
    print(f"data on S3: {size / 1e9:.2f} GB")


# ---------------------------------------------------------------------------------------------
# Statements as a team on engine version 3 would have written them. Each returns one small row.
COMPAT = [
    ("approx_distinct", "SELECT approx_distinct(customer_id) > 0 FROM customers"),
    ("approx_percentile", "SELECT approx_percentile(list_price, 0.5) > 0 FROM products"),
    ("date_trunc", "SELECT cast(date_trunc('month', timestamp '2026-03-17 10:00:00') AS varchar)"),
    ("date_add", "SELECT cast(date_add('day', 7, date '2026-03-17') AS varchar)"),
    ("date_diff", "SELECT date_diff('day', date '2026-01-01', date '2026-03-17')"),
    ("date_format", "SELECT date_format(timestamp '2026-03-17 10:00:00', '%Y-%m')"),
    ("date_parse", "SELECT cast(date_parse('17/03/2026', '%d/%m/%Y') AS varchar)"),
    ("from_iso8601_timestamp", "SELECT cast(from_iso8601_timestamp('2026-03-17T10:00:00Z') AS varchar)"),
    ("from_unixtime", "SELECT cast(from_unixtime(1773741600) AS varchar)"),
    ("to_unixtime", "SELECT to_unixtime(timestamp '2026-03-17 10:00:00')"),
    ("at time zone", "SELECT cast(timestamp '2026-03-17 10:00:00 UTC' AT TIME ZONE 'Europe/Dublin' AS varchar)"),
    ("interval arithmetic", "SELECT cast(date '2026-03-17' + interval '1' month AS varchar)"),
    ("json_extract_scalar", """SELECT json_extract_scalar('{"channel":"web","coupon":"C5"}', '$.coupon')"""),
    ("json_parse and cast", """SELECT cast(json_extract(json_parse('{"a":[1,2,3]}'), '$.a') AS array(integer))[2]"""),
    ("regexp_like", "SELECT regexp_like('product-1234', '^product-[0-9]+$')"),
    ("regexp_extract", "SELECT regexp_extract('order 7781 shipped', '([0-9]+)', 1)"),
    ("split and element_at", "SELECT element_at(split('a,b,c', ','), 2)"),
    ("array subscript from 1", "SELECT ARRAY[10, 20, 30][1]"),
    ("cardinality", "SELECT cardinality(ARRAY[1, 2, 3])"),
    ("transform lambda", "SELECT array_join(transform(ARRAY[1, 2, 3], x -> cast(x * 2 AS varchar)), '-')"),
    ("filter lambda", "SELECT cardinality(filter(ARRAY[1, 2, 3, 4], x -> x % 2 = 0))"),
    ("cross join unnest", "SELECT sum(v) FROM (SELECT ARRAY[1, 2, 3] AS a) t CROSS JOIN UNNEST(a) AS u(v)"),
    ("sequence", "SELECT cardinality(sequence(1, 10))"),
    ("map_agg", "SELECT cardinality(map_agg(category, list_price)) FROM products"),
    ("array_agg with order", "SELECT array_join(array_agg(category ORDER BY category), ',') FROM (SELECT DISTINCT category FROM products)"),
    ("try_cast", "SELECT try_cast('abc' AS integer) IS NULL"),
    ("try()", "SELECT try(1 / 0) IS NULL"),
    ("if()", "SELECT if(1 > 0, 'yes', 'no')"),
    ("strpos and substr", "SELECT substr('customer-42', strpos('customer-42', '-') + 1)"),
    ("format()", "SELECT format('%,d', 1234567)"),
    ("max_by", "SELECT max_by(title, list_price) IS NOT NULL FROM products"),
    ("count_if", "SELECT count_if(list_price > 200) FROM products"),
    ("integer division", "SELECT 7 / 2"),
    ("varchar concat ||", "SELECT 'a' || cast(1 AS varchar)"),
    ("backquoted DDL name", "SHOW COLUMNS IN `products`"),
    ("$path column", 'SELECT count(DISTINCT "$path") > 0 FROM products'),
    ("with ordinality", "SELECT max(n) FROM UNNEST(ARRAY['a','b','c']) WITH ORDINALITY AS t(v, n)"),
    ("grouping sets", "SELECT count(*) FROM (SELECT category, count(*) c FROM products GROUP BY GROUPING SETS ((category), ()))"),
    ("window frame", "SELECT count(*) FROM (SELECT sum(list_price) OVER (ORDER BY product_id ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) s FROM products) WHERE s > 0"),
    ("show partitions", "SHOW PARTITIONS orders"),
    ("msck repair", "MSCK REPAIR TABLE orders"),
    ("unload", "UNLOAD (SELECT * FROM products LIMIT 10) TO 's3://BUCKET/unload/' WITH (format = 'PARQUET')"),
    ("iceberg time travel", "SELECT count(*) FROM orders_iceberg FOR TIMESTAMP AS OF (current_timestamp - interval '0' second)"),
    ("iceberg $snapshots", 'SELECT count(*) > 0 FROM "orders_iceberg$snapshots"'),
    ("merge into iceberg", "MERGE INTO orders_iceberg t USING (SELECT cast(-1 AS bigint) AS order_id) s ON t.order_id = s.order_id WHEN MATCHED THEN UPDATE SET quantity = 1"),
]


def compat() -> None:
    st = state()
    print("statement | engine version 3 | DuckDB | same answer")
    counts = {"both": 0, "same": 0, "duck_failed": 0, "different": 0}
    for name, sql in COMPAT:
        sql = sql.replace("BUCKET", st["bucket"])
        a, b = run(sql, st["v3"]), run(sql, st["duck"])
        cell = lambda r: (str(r["rows"][1][0] if len(r.get("rows", [])) > 1 else "ok")[:28] if r["state"] == "SUCCEEDED" else "FAIL: " + r.get("error", r["state"])[:90])
        same = ""
        if a["state"] == b["state"] == "SUCCEEDED":
            counts["both"] += 1
            same = "yes" if a.get("rows", [])[1:] == b.get("rows", [])[1:] else "NO"
            counts["same" if same == "yes" else "different"] += 1
        elif a["state"] == "SUCCEEDED":
            counts["duck_failed"] += 1
        print(f"{name} | {cell(a)} | {cell(b)} | {same}", flush=True)
    print(f"{len(COMPAT)} statements: {counts['both']} ran on both, {counts['same']} with the same answer, {counts['different']} with a different answer, {counts['duck_failed']} ran on engine version 3 only")


# ---------------------------------------------------------------------------------------------
# Timed queries. Where the two dialects differ, each engine gets its own text; the note says so.
PERF = [
    ("Q1 count one month", "SELECT count(*) FROM orders WHERE order_month = '2026-03'", None),
    ("Q2 full scan aggregate", "SELECT order_month, count(*), sum(amount), avg(quantity) FROM orders GROUP BY order_month ORDER BY order_month", None),
    ("Q3 selective filter", "SELECT count(*), sum(amount) FROM orders WHERE customer_id = 424242", None),
    ("Q4 join to a small dimension", "SELECT p.category, sum(o.amount) FROM orders o JOIN products p ON p.product_id = o.product_id GROUP BY p.category ORDER BY 2 DESC", None),
    ("Q5 join to a large dimension", "SELECT c.country, c.segment, count(*), sum(o.amount) FROM orders o JOIN customers c ON c.customer_id = o.customer_id WHERE o.order_month IN ('2026-06','2026-07','2026-08') GROUP BY c.country, c.segment ORDER BY 4 DESC", None),
    ("Q6 high-cardinality group by", "SELECT count(*) FROM (SELECT customer_id, sum(amount) s FROM orders GROUP BY customer_id HAVING sum(amount) > 60000)", None),
    ("Q7 distinct count, exact", "SELECT count(DISTINCT customer_id) FROM orders WHERE order_month = '2026-11'", None),
    ("Q8 window: top product per month", "SELECT count(*) FROM (SELECT order_month, product_id, row_number() OVER (PARTITION BY order_month ORDER BY s DESC) r FROM (SELECT order_month, product_id, sum(amount) s FROM orders GROUP BY order_month, product_id)) WHERE r <= 10", None),
    ("Q9 top 100 by amount", "SELECT order_id, amount FROM orders ORDER BY amount DESC, order_id LIMIT 100", None),
    ("Q10 JSON field from a string column",
     "SELECT json_extract_scalar(note, '$.channel') ch, count(*) FROM orders WHERE order_month = '2026-05' GROUP BY 1 ORDER BY 1",
     "SELECT json_extract_string(note, '$.channel') ch, count(*) FROM orders WHERE order_month = '2026-05' GROUP BY 1 ORDER BY 1"),
    ("Q11 three-way join", "SELECT c.country, p.category, sum(o.amount) FROM orders o JOIN customers c ON c.customer_id = o.customer_id JOIN products p ON p.product_id = o.product_id WHERE o.order_month = '2026-09' GROUP BY c.country, p.category ORDER BY 3 DESC LIMIT 20", None),
    ("Q12 Iceberg aggregate", "SELECT count(*), sum(amount) FROM orders_iceberg WHERE order_ts >= timestamp '2026-02-01 00:00:00' AND order_ts < timestamp '2026-03-01 00:00:00'", None),
    ("Q13 tiny lookup", "SELECT title, list_price FROM products WHERE product_id = 777", None),
]


def cost_v3(stats: dict) -> float:
    scanned = max(stats.get("DataScannedInBytes", 0), 10 * 1024 * 1024)
    return scanned / 1e12 * V3_PRICE_PER_TB


def perf() -> None:
    st = state()
    raw = []
    print("query | v3 s | v3 GB scanned | v3 USD | DuckDB s | DuckDB DPU | DuckDB USD | same answer")
    first_stats = None
    differences = []
    for name, v3_sql, duck_sql in PERF:
        cells = {}
        for label, wg, sql in (("v3", st["v3"], v3_sql), ("duck", st["duck"], duck_sql or v3_sql)):
            runs = [run(sql, wg) for _ in range(3)]
            raw.append({"query": name, "engine": label, "runs": runs})
            ok = [r for r in runs if r["state"] == "SUCCEEDED"]
            if not ok:
                cells[label] = {"error": runs[0].get("error", runs[0]["state"])[:80]}
                continue
            if label == "duck" and first_stats is None:
                first_stats = ok[0]["stats"]
            seconds = statistics.median(r["stats"].get("EngineExecutionTimeInMillis", 0) for r in ok) / 1000
            mid = sorted(ok, key=lambda r: r["stats"].get("EngineExecutionTimeInMillis", 0))[len(ok) // 2]["stats"]
            cells[label] = {"s": seconds, "stats": mid, "rows": ok[-1].get("rows")}
        v, d = cells["v3"], cells["duck"]
        if "error" in v or "error" in d:
            print(f"{name} | {v.get('error', 'ok')} | | | {d.get('error', 'ok')} | | |", flush=True)
            continue
        dpu = d["stats"].get("DpuCount") or d["stats"].get("DpuExecutionInMillis", 0) / max(d["stats"].get("EngineExecutionTimeInMillis", 1), 1)
        dpu_ms = d["stats"].get("DpuExecutionInMillis") or dpu * max(d["stats"].get("EngineExecutionTimeInMillis", 0), 100)
        duck_usd = dpu_ms / 3_600_000 * DPU_HOUR_PRICE
        same = "yes" if v["rows"][1:] == d["rows"][1:] else "NO"
        if same == "NO":
            differences.append((name, v["rows"][1:3], d["rows"][1:3]))
        note = " (own SQL)" if duck_sql else ""
        print(f"{name}{note} | {v['s']:.2f} | {v['stats'].get('DataScannedInBytes', 0) / 1e9:.3f} | {cost_v3(v['stats']):.5f} | {d['s']:.2f} | {dpu:.2f} | {duck_usd:.5f} | {same}", flush=True)
    Path("perf-raw.json").write_text(json.dumps(raw, indent=1, default=str))
    for name, a, b in differences:
        print(f"different answer in {name}: v3 {a} | DuckDB {b}")
    print("statistics keys reported by DuckDB:", sorted((first_stats or {}).keys()))
    print("first DuckDB statistics:", json.dumps(first_stats, default=str)[:400])


# ---------------------------------------------------------------------------------------------
def teardown() -> None:
    st = state()
    for table in ("orders_iceberg", "orders", "products", "customers"):
        print("drop", table, run(f"DROP TABLE IF EXISTS {table}", st.get("v3", "primary"))["state"])
    try:
        glue.delete_database(Name=DB)
    except Exception as error:
        print("database:", str(error)[-80:])
    for wg in ("duck-lab-v3", "duck-lab-duckdb"):
        try:
            athena.delete_work_group(WorkGroup=wg, RecursiveDeleteOption=True)
        except Exception as error:
            print("workgroup", wg, ":", str(error)[-80:])
    if st.get("bucket"):
        bucket = boto3.resource("s3").Bucket(st["bucket"])
        bucket.objects.all().delete()
        bucket.delete()
    STATE.unlink(missing_ok=True)
    print("teardown done: tables, database, workgroups and bucket removed")


if __name__ == "__main__":
    {"setup": setup, "compat": compat, "perf": perf, "teardown": teardown}[sys.argv[1]]()
