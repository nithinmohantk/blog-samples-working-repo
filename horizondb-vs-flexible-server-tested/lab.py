"""Azure HorizonDB beside Azure Database for PostgreSQL flexible server: the same schema, data and vector queries
on both, and a write probe to time a failover.

    pip install -q "psycopg[binary]" numpy
    read -s -p "HorizonDB password: " HDB_PASSWORD; export HDB_PASSWORD; echo      # typed by the owner, never echoed
    read -s -p "Flexible server password: " FLEX_PASSWORD; export FLEX_PASSWORD; echo
    export HDB_HOST=... FLEX_HOST=... PGUSER_LAB=labadmin
    python3 lab.py info                 # version, extensions, settings, round trip
    python3 lab.py load                 # same rows into both (seeded)
    python3 lab.py index hnsw           # or: index diskann
    python3 lab.py query                # recall and latency, unfiltered and filtered, at several search settings
    python3 lab.py probe hdb 600        # one small write every 250 ms for 600 s; start a failover while it runs
    python3 lab.py drop                 # remove the lab table from both

Passwords are read from the environment and are never printed. Host names are masked in the output.
"""
from __future__ import annotations

import os
import statistics
import sys
import time

import numpy as np
import psycopg

ROWS, DIMS, TENANTS, QUERIES, K = 100_000, 384, 50, 200, 10
USER = os.environ.get("PGUSER_LAB", "labadmin")
TARGETS = {"hdb": ("HDB_HOST", "HDB_PASSWORD", "Azure HorizonDB"), "flex": ("FLEX_HOST", "FLEX_PASSWORD", "Flexible server")}
T0 = time.time()


def say(*parts) -> None:
    text = " ".join(str(p) for p in parts)
    for key in ("HDB_HOST", "FLEX_HOST"):
        if os.environ.get(key):
            text = text.replace(os.environ[key], f"<{key.split('_')[0].lower()}-host>")
    print(f"[{time.time() - T0:6.1f} s]", text, flush=True)


def targets() -> list[str]:
    return [t for t in TARGETS if os.environ.get(TARGETS[t][0])]


def connect(target: str, autocommit: bool = True, timeout: int = 10) -> psycopg.Connection:
    host_key, password_key, _ = TARGETS[target]
    return psycopg.connect(host=os.environ[host_key], port=5432, dbname=os.environ.get("PGDATABASE_LAB", "postgres"), user=USER,
                           password=os.environ[password_key], sslmode="require", connect_timeout=timeout, autocommit=autocommit,
                           application_name="hdb-vs-flex-lab", prepare_threshold=None)
    # prepare_threshold=None: no server-side prepared statements. With them, the plan cached while index scans were
    # switched off for the exact baseline was reused for the "approximate" runs, which then reported recall 1.000.


def vectors(count: int, seed: int) -> np.ndarray:
    """Unit vectors with low intrinsic dimension, like text embeddings: a 16-dimensional mixture of 64 clusters projected
    into 384 dimensions, plus a little noise. The projection and the cluster centres are fixed, so data (seed 7) and
    queries (seed 99) come from the same distribution. Isotropic noise in all 384 dimensions, which I used first, makes
    every point in a cluster nearly equidistant and gives HNSW recall of 0.2 to 0.4, which tells you about the data."""
    shared = np.random.default_rng(1)
    projection = shared.normal(size=(16, DIMS)).astype(np.float32)
    centres = 3.0 * shared.normal(size=(64, 16)).astype(np.float32)
    rng = np.random.default_rng(seed)
    latent = centres[rng.integers(0, 64, size=count)] + rng.normal(size=(count, 16)).astype(np.float32)
    data = latent @ projection + 0.05 * rng.normal(size=(count, DIMS)).astype(np.float32)
    return data / np.linalg.norm(data, axis=1, keepdims=True)


def literal(v: np.ndarray) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


def info() -> None:
    for target in targets():
        with connect(target) as conn:
            cur = conn.cursor()
            say(f"## {TARGETS[target][2]}")
            say("  version:", cur.execute("select version()").fetchone()[0][:90])
            wanted = ("vector", "pg_diskann", "pg_stat_statements")
            say("  available:", dict(cur.execute("select name, default_version from pg_available_extensions where name = any(%s) order by 1", (list(wanted),)).fetchall()))
            for name in ("max_connections", "shared_buffers", "effective_cache_size", "work_mem", "maintenance_work_mem", "max_parallel_maintenance_workers", "max_wal_size", "synchronous_commit"):
                row = cur.execute("select setting, unit from pg_settings where name = %s", (name,)).fetchone()
                say(f"  {name}: {row[0]} {row[1] or ''}" if row else f"  {name}: not visible")
            say("  in recovery:", cur.execute("select pg_is_in_recovery()").fetchone()[0])
            trips = []
            for _ in range(30):
                started = time.perf_counter()
                cur.execute("select 1").fetchone()
                trips.append((time.perf_counter() - started) * 1000)
            say(f"  round trip for select 1: median {statistics.median(trips):.1f} ms, p95 {sorted(trips)[28]:.1f} ms")


def load() -> None:
    data = vectors(ROWS, 7)
    tenants = np.random.default_rng(11).integers(0, TENANTS, size=ROWS)
    for target in targets():
        with connect(target) as conn:
            cur = conn.cursor()
            for extension in ("vector",):
                try:
                    cur.execute(f"create extension if not exists {extension}")
                except psycopg.Error as error:
                    say(f"  {TARGETS[target][2]}: create extension {extension}: {str(error).strip()[:300]}")
                    raise
            cur.execute("drop table if exists lab_items")
            cur.execute(f"create table lab_items (id bigint primary key, tenant_id int not null, body text not null, embedding vector({DIMS}) not null)")
            started = time.perf_counter()
            with cur.copy("copy lab_items (id, tenant_id, body, embedding) from stdin") as copy:
                for i in range(ROWS):
                    copy.write_row((i, int(tenants[i]), f"document {i}", literal(data[i])))
            loaded = time.perf_counter() - started
            cur.execute("create index lab_items_tenant on lab_items (tenant_id)")
            cur.execute("analyze lab_items")
            size = cur.execute("select pg_size_pretty(pg_total_relation_size('lab_items'))").fetchone()[0]
            say(f"{TARGETS[target][2]}: {ROWS} rows x {DIMS} dimensions loaded with COPY in {loaded:.1f} s ({ROWS / loaded:.0f} rows/s); table {size}")


def index() -> None:
    kind = sys.argv[2] if len(sys.argv) > 2 else "hnsw"
    for target in targets():
        with connect(target) as conn:
            cur = conn.cursor()
            cur.execute("drop index if exists lab_items_ann")
            try:
                if kind == "diskann":
                    cur.execute("create extension if not exists pg_diskann cascade")
                    statement = "create index lab_items_ann on lab_items using diskann (embedding vector_cosine_ops)"
                else:
                    cur.execute("set maintenance_work_mem = '1GB'")
                    statement = "create index lab_items_ann on lab_items using hnsw (embedding vector_cosine_ops) with (m = 16, ef_construction = 64)"
                started = time.perf_counter()
                cur.execute(statement)
                built = time.perf_counter() - started
                size = cur.execute("select pg_size_pretty(pg_relation_size('lab_items_ann'))").fetchone()[0]
                say(f"{TARGETS[target][2]}: {kind} index built in {built:.1f} s; index {size}")
            except psycopg.Error as error:
                say(f"{TARGETS[target][2]}: {kind} index: {str(error).strip()[:300]}")


def query() -> None:
    probes = vectors(QUERIES, 99)
    for target in targets():
        with connect(target) as conn:
            cur = conn.cursor()
            kind = (cur.execute("select indexdef from pg_indexes where indexname = 'lab_items_ann'").fetchone() or ["none"])[0]
            kind = "diskann" if "diskann" in kind else "hnsw" if "hnsw" in kind else "none"
            say(f"## {TARGETS[target][2]} | index: {kind} | {QUERIES} queries, k = {K}")
            for label, where, params in (("unfiltered", "", lambda i: ()), ("one tenant of 50", "where tenant_id = %s", lambda i: (i % TENANTS,))):
                cur.execute("set enable_indexscan = off; set enable_bitmapscan = off") if not where else cur.execute("set enable_indexscan = off")
                exact = []
                for i in range(QUERIES):
                    rows = cur.execute(f"select id from lab_items {where} order by embedding <=> %s::vector limit {K}", (*params(i), literal(probes[i]))).fetchall()
                    exact.append({r[0] for r in rows})
                cur.execute("reset enable_indexscan; reset enable_bitmapscan")
                settings = [("hnsw.ef_search", v) for v in (40, 100, 400)] if kind == "hnsw" else [("diskann.l_value_is", v) for v in (40, 100, 400)] if kind == "diskann" else [("none", 0)]
                for name, value in settings:
                    for mode in (("off", "relaxed_order") if kind == "hnsw" and where else ("off",)):
                        try:
                            if value:
                                cur.execute(f"set {name} = {value}")
                            if kind == "hnsw":
                                cur.execute(f"set hnsw.iterative_scan = {mode}")
                        except psycopg.Error as error:
                            say(f"  setting {name}: {str(error).strip()[:160]}")
                            conn.rollback()
                            continue
                        times, hits, returned, server, scans = [], 0, 0, [], set()
                        for i in range(QUERIES):
                            started = time.perf_counter()
                            rows = cur.execute(f"select id from lab_items {where} order by embedding <=> %s::vector limit {K}", (*params(i), literal(probes[i]))).fetchall()
                            times.append((time.perf_counter() - started) * 1000)
                            returned += len(rows)
                            hits += len({r[0] for r in rows} & exact[i])
                        for i in range(40):          # server-side execution time, which leaves the network out
                            plan = cur.execute(f"explain (analyze, format json) select id from lab_items {where} order by embedding <=> %s::vector limit {K}", (*params(i), literal(probes[i]))).fetchone()[0][0]
                            server.append(plan["Execution Time"])
                            node = plan["Plan"]
                            while node.get("Plans"):
                                node = node["Plans"][0]
                            scans.add(f"{node['Node Type']}{' on ' + node['Index Name'] if node.get('Index Name') else ''}")
                        ordered = sorted(times)
                        say(f"  {label} | {name} {value} | iterative scan {mode} | recall@{K} {hits / (QUERIES * K):.3f} | rows returned {returned / QUERIES:.1f} | "
                            f"client median {statistics.median(times):.1f} ms, p95 {ordered[int(QUERIES * 0.95) - 1]:.1f} ms | "
                            f"server median {statistics.median(server):.2f} ms, max {max(server):.2f} ms | scan: {sorted(scans)}")
            plan = cur.execute(f"explain (analyze, buffers, format text) select id from lab_items order by embedding <=> %s::vector limit {K}", (literal(probes[0]),)).fetchall()
            say("  plan (server side):", " | ".join(r[0].strip() for r in plan if "Scan" in r[0] or "Execution Time" in r[0])[:400])


def probe() -> None:
    """One small committed write every 250 ms. Every failure is logged with its error class; the gap between the last
    success before an outage and the first one after it is the write downtime a client sees. Start the failover while
    this runs."""
    target, seconds = sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 600
    with connect(target) as conn:
        conn.execute("create table if not exists lab_probe (n bigint primary key, at timestamptz not null default clock_timestamp())")
        conn.execute("truncate lab_probe")
    conn, n, last_ok, outage_started, failures, outages = None, 0, time.time(), None, 0, []
    end = time.time() + seconds
    while time.time() < end:
        tick = time.time()
        try:
            if conn is None or conn.closed:
                conn = connect(target, timeout=3)
            n += 1
            conn.execute("insert into lab_probe (n) values (%s)", (n,))
            if outage_started is not None:
                gap = time.time() - last_ok
                outages.append(gap)
                say(f"write {n} succeeded again; no successful write for {gap:.1f} s; {failures} failed attempts; in recovery: {conn.execute('select pg_is_in_recovery()').fetchone()[0]}")
                outage_started, failures = None, 0
            last_ok = time.time()
        except Exception as error:
            failures += 1
            if outage_started is None:
                outage_started = time.time()
                say(f"first failure at write {n}: {type(error).__name__}: {str(error).strip().splitlines()[0][:160]}")
            elif failures % 20 == 0:
                say(f"  still failing after {time.time() - last_ok:.0f} s: {type(error).__name__}: {str(error).strip().splitlines()[0][:120]}")
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
            conn = None
        time.sleep(max(0.0, 0.25 - (time.time() - tick)))
    with connect(target) as check:
        stored = check.execute("select count(*), max(n) from lab_probe").fetchone()
    say(f"{TARGETS[target][2]}: attempted {n} writes, {stored[0]} rows stored, highest {stored[1]}; outages seen: {[round(o, 1) for o in outages]}")


def drop() -> None:
    for target in targets():
        with connect(target) as conn:
            conn.execute("drop table if exists lab_items; drop table if exists lab_probe")
            say(f"{TARGETS[target][2]}: lab tables dropped")


if __name__ == "__main__":
    {"info": info, "load": load, "index": index, "query": query, "probe": probe, "drop": drop}[sys.argv[1]]()
