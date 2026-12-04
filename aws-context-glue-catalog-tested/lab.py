"""AWS Context over a small AWS Glue Data Catalog database: what the graph holds, how search, traversal, agentic
retrieval and ExecuteSql answer, what a restricted data access role changes, and the MCP endpoint over SigV4.

    pip install -q -U boto3 pyarrow
    python3 lab.py setup        # bucket, 5 Parquet tables, Glue database, roles, auto-discovery, connections, agent contexts
    python3 lab.py connect      # only the connections and agent contexts (setup calls it; use it to resume)
    python3 lab.py wait         # poll until the graph answers a search; prints the elapsed time
    python3 lab.py graph        # node and edge inventory of each context; repeat later to see enrichment
    python3 lab.py test         # search, traverse, agentic retrieval, SQL against known answers, permissions
    python3 lab.py mcp          # JSON-RPC against the MCP endpoint, signed with SigV4
    python3 lab.py change       # add a column and a table in Glue, time until the graph shows them
    python3 lab.py teardown     # delete everything and put Glue auto-discovery back as it was

The data is synthetic. Account IDs and the bucket name are masked in everything printed.
"""
from __future__ import annotations

import io
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest
from botocore.config import Config
from botocore.exceptions import ClientError

STATE = Path("context-lab-state.json")
session = boto3.session.Session()
REGION = session.region_name
cfg = Config(retries={"max_attempts": 4, "mode": "standard"}, read_timeout=120)
sts, iam, s3, glue = (session.client(n, config=cfg) for n in ("sts", "iam", "s3", "glue"))
ctx = session.client("context", config=cfg)
IDENTITY = sts.get_caller_identity()
ACCOUNT = IDENTITY["Account"]
T0 = time.time()


def mask(text: str) -> str:
    st = state()
    text = text.replace(ACCOUNT, "111122223333")
    return text.replace(st.get("bucket", "\0"), "amzn-s3-demo-bucket")


def say(*parts) -> None:
    print(f"[{time.time() - T0:5.0f} s]", mask(" ".join(str(p) for p in parts)), flush=True)


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**values) -> None:
    current = state()
    current.update(values)
    STATE.write_text(json.dumps(current, indent=1))


def problem(error: Exception) -> str:
    if isinstance(error, ClientError):
        e = error.response
        return f"HTTP {e['ResponseMetadata']['HTTPStatusCode']} {e['Error'].get('Code')}: {e['Error'].get('Message', '')[:400]}"
    return f"{type(error).__name__}: {str(error)[:400]}"


def attempt(label: str, call, *args, **kwargs):
    """Run one API call; print and swallow the error so the rest of the lab still runs."""
    try:
        return call(*args, **kwargs)
    except Exception as error:
        say(f"{label}:", problem(error))
        return None


def flat(properties: dict | None) -> dict:
    """AWS Context returns typed property values; keep the value only."""
    out = {}
    for key, value in (properties or {}).items():
        out[key] = next(iter(value.values())) if isinstance(value, dict) and value else value
    return out


# ---------------------------------------------------------------- data

def tables() -> dict:
    """Five small related tables. orders.cust_id deliberately does not share a name with customers.customer_id."""
    import pyarrow as pa
    rng = random.Random(42)
    countries = ["IE", "GB", "DE", "FR", "NL"]
    categories = ["books", "garden", "kitchen", "audio"]
    statuses = ["NEW", "PAID", "SHIPPED", "CANCELLED"]
    customers = [{"customer_id": i, "full_name": f"Customer {i:04d}", "email": f"customer{i:04d}@example.com",
                  "country": rng.choice(countries), "signup_date": f"2026-{rng.randint(1, 9):02d}-{rng.randint(1, 28):02d}"} for i in range(1, 201)]
    products = [{"product_id": i, "product_name": f"Product {i:03d}", "category": categories[i % 4], "list_price": round(rng.uniform(5, 120), 2)} for i in range(1, 41)]
    orders, items, payments = [], [], []
    for order_id in range(1, 1001):
        status = rng.choice(statuses)
        lines = [(rng.randint(1, 40), rng.randint(1, 4)) for _ in range(rng.randint(1, 4))]
        total = 0.0
        for product_id, quantity in lines:
            price = products[product_id - 1]["list_price"]
            items.append({"order_id": order_id, "product_id": product_id, "quantity": quantity, "unit_price": price})
            total += price * quantity
        orders.append({"order_id": order_id, "cust_id": rng.randint(1, 200), "order_date": f"2026-10-{rng.randint(1, 28):02d}", "status": status, "total_amount": round(total, 2)})
        if status in ("PAID", "SHIPPED"):
            payments.append({"payment_id": len(payments) + 1, "order_id": order_id, "card_last4": f"{rng.randint(0, 9999):04d}", "amount": round(total, 2), "paid_at": f"2026-10-{rng.randint(1, 28):02d}T10:00:00"})
    rows = {"customers": customers, "products": products, "orders": orders, "order_items": items, "payments": payments}
    truth = {"orders_by_status": {s: sum(1 for o in orders if o["status"] == s) for s in statuses},
             "revenue_by_category": {c: round(sum(i["quantity"] * i["unit_price"] for i in items if products[i["product_id"] - 1]["category"] == c), 2) for c in categories},
             "payments": len(payments), "customers": len(customers)}
    return {"rows": rows, "truth": truth, "arrow": {name: pa.Table.from_pylist(data) for name, data in rows.items()}}


COMMENTS = {  # some tables and columns are documented, others are left bare on purpose
    "customers": ("One row per registered customer", {"customer_id": "Primary key of the customer", "email": "Contact email address (personal data)", "country": "ISO 3166-1 alpha-2 country code"}),
    "orders": ("One row per order placed in the web shop", {"order_id": "Primary key of the order", "status": "NEW, PAID, SHIPPED or CANCELLED", "total_amount": "Order total in euro, including tax"}),
    "order_items": ("", {}),
    "products": ("Product catalogue", {"category": "One of books, garden, kitchen, audio"}),
    "payments": ("Card payments received for orders (restricted)", {"card_last4": "Last four digits of the payment card"}),
}
GLUE_TYPES = {"int64": "bigint", "double": "double", "string": "string"}


def columns(arrow_table, name: str) -> list:
    return [{"Name": f.name, "Type": GLUE_TYPES[str(f.type)], **({"Comment": COMMENTS[name][1][f.name]} if f.name in COMMENTS[name][1] else {})} for f in arrow_table.schema]


def table_input(name: str, cols: list, bucket: str) -> dict:
    return {"Name": name, "TableType": "EXTERNAL_TABLE", **({"Description": COMMENTS[name][0]} if COMMENTS.get(name, ("",))[0] else {}),
            "Parameters": {"classification": "parquet"},
            "StorageDescriptor": {"Columns": cols, "Location": f"s3://{bucket}/{name}/",
                                  "InputFormat": "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat",
                                  "OutputFormat": "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat",
                                  "SerdeInfo": {"SerializationLibrary": "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"}}}


# ---------------------------------------------------------------- setup

def role(name: str, trust: dict, policy: dict) -> str:
    try:
        arn = iam.create_role(RoleName=name, AssumeRolePolicyDocument=json.dumps(trust), Tags=[{"Key": "lab", "Value": "aws-context"}])["Role"]["Arn"]
    except ClientError as error:
        if error.response["Error"]["Code"] != "EntityAlreadyExists":
            raise
        arn = iam.get_role(RoleName=name)["Role"]["Arn"]
    iam.put_role_policy(RoleName=name, PolicyName="lab", PolicyDocument=json.dumps(policy))
    return arn


def data_access_policy(database: str, bucket: str, table_names: list[str]) -> dict:
    return {"Version": "2012-10-17", "Statement": [
        {"Sid": "ReadGlueTable", "Effect": "Allow", "Action": ["glue:GetTable", "glue:GetPartitions"],
         "Resource": [f"arn:aws:glue:{REGION}:{ACCOUNT}:catalog", f"arn:aws:glue:{REGION}:{ACCOUNT}:database/{database}"]
         + [f"arn:aws:glue:{REGION}:{ACCOUNT}:table/{database}/{t}" for t in table_names]},
        {"Sid": "ListBucket", "Effect": "Allow", "Action": "s3:ListBucket", "Resource": f"arn:aws:s3:::{bucket}"},
        {"Sid": "ReadTableData", "Effect": "Allow", "Action": "s3:GetObject", "Resource": [f"arn:aws:s3:::{bucket}/{t}/*" for t in table_names]},
        {"Sid": "GetLakeFormationDataAccess", "Effect": "Allow", "Action": "lakeformation:GetDataAccess", "Resource": "*"}]}


def connection(name: str, database: str, ingestion_arn: str, access_arn: str | None) -> dict | None:
    """Create a Glue Data Catalog connection, scoped to the lab database if the API accepts a database selector."""
    base = {"name": name, "dataSource": {"type": "GLUE_DATA_CATALOG", "location": {"arn": f"arn:aws:glue:{REGION}:{ACCOUNT}:catalog"}},
            "ingestionConfig": {"roleArn": ingestion_arn}, "tags": {"lab": "aws-context"}}
    if access_arn:
        base["accessConfig"] = {"iamRole": {"roleArn": access_arn}}
    scopes = [[{"level": "glueService", "id": "GLUE"}, {"level": "glueDatabase", "id": database}]]   # the lab database only
    for path in scopes:
        for wait in (0, 15, 30):                     # new IAM roles take a moment to become usable
            time.sleep(wait)
            try:
                made = ctx.create_connection(**base, scope={"selectors": [{"path": path}]}, clientToken=str(uuid.uuid4()))
                say(f"connection {name}: {made['status']} | scope levels {[p['level'] for p in path]} | data access role: {'yes' if access_arn else 'none (caller credentials)'}")
                return {"id": made["id"], "scope": [p["level"] for p in path]}
            except ClientError as error:
                say(f"connection {name} with scope {[p['level'] for p in path]}:", problem(error))
                if error.response["Error"]["Code"] in ("ValidationException", "ValidationError"):
                    break
    return None


def agent_context(name: str, connection_id: str) -> str | None:
    """A structured source uses the built-in Data ontology and one mapping is required. The short ID "data" was refused
    as a custom ontology when I ran this; the ARN form (no account ID) was accepted."""
    try:
        made = ctx.create_agent_context(name=name, description="Lab: five related shop tables",
                                        connectionMappings=[{"connectionId": connection_id, "ontologyMappings": [{"ontologyId": f"arn:aws:context:{REGION}::ontology/data"}]}],
                                        clientToken=str(uuid.uuid4()), tags={"lab": "aws-context"})
        say(f"agent context {name}: {made['status']} | entity resolution {made.get('entityResolutionConfig')} | MCP URL present: {bool(made.get('mcpServerUrl'))}")
        return made["id"]
    except Exception as error:
        say(f"agent context {name}:", problem(error))
        return None


def connect() -> None:
    """Create the three connections and agent contexts. Safe to run again: it skips what the state file already has."""
    st = state()
    name, database = st["name"], st["database"]
    arn = lambda suffix: f"arn:aws:iam::{ACCOUNT}:role/{name}-{suffix}"
    connections, contexts = st.get("connections", {}), st.get("contexts", {})
    for key, access in (("caller", None), ("full", arn("data-full")), ("limited", arn("data-limited"))):
        if key not in connections:
            made = connection(f"{name}-{key}", database, arn("ingest"), access)
            if not made:
                continue
            connections[key] = made
            save(connections=connections)
        if key not in contexts:
            context_id = agent_context(f"{name}-{key}", connections[key]["id"])
            if context_id:
                contexts[key] = context_id
                save(contexts=contexts, created_at=state().get("created_at") or time.time())
    say("connections and agent contexts ready:", sorted(contexts), "| next: python3 lab.py wait")


def setup() -> None:
    tag = state().get("tag") or uuid.uuid4().hex[:8]
    name, database, bucket = f"ctx-lab-{tag}", f"ctx_lab_{tag}", f"ctx-lab-{tag}-{ACCOUNT}"
    save(tag=tag, name=name, database=database, bucket=bucket)
    say("boto3", boto3.__version__, "| Region", REGION, "| caller type:", IDENTITY["Arn"].split(":")[5].split("/")[0])
    existing = [d["Name"] for page in glue.get_paginator("get_databases").paginate() for d in page["DatabaseList"]]
    say("Glue databases already in the catalog before the lab:", len(existing))

    data = tables()
    import pyarrow.parquet as pq
    s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": REGION})
    s3.put_public_access_block(Bucket=bucket, PublicAccessBlockConfiguration={k: True for k in ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")})
    glue.create_database(DatabaseInput={"Name": database, "Description": "AWS Context lab: synthetic web shop"})
    for table_name, arrow_table in data["arrow"].items():
        buffer = io.BytesIO()
        pq.write_table(arrow_table, buffer)
        s3.put_object(Bucket=bucket, Key=f"{table_name}/part-0.parquet", Body=buffer.getvalue())
        glue.create_table(DatabaseName=database, TableInput=table_input(table_name, columns(arrow_table, table_name), bucket))
    save(truth=data["truth"])
    say("5 tables written:", {n: t.num_rows for n, t in data["arrow"].items()})

    catalog = f"arn:aws:glue:{REGION}:{ACCOUNT}:catalog"
    ingestion = role(f"{name}-ingest",
                     {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "glue.amazonaws.com"}, "Action": "sts:AssumeRole",
                                                              "Condition": {"StringEquals": {"aws:SourceAccount": ACCOUNT}, "ArnLike": {"aws:SourceArn": [catalog, catalog + "/*"]}}}]},
                     {"Version": "2012-10-17", "Statement": [
                         {"Sid": "IngestFromGlueDataCatalog", "Effect": "Allow", "Action": "context:IngestAgentContext", "Resource": "*",
                          "Condition": {"ArnLike": {"context:SourceArn": [catalog, catalog + "/*", f"arn:aws:glue:{REGION}:{ACCOUNT}:connection/*"]},
                                        "StringEquals": {"aws:ResourceAccount": "${aws:PrincipalAccount}"}}},
                         {"Sid": "SendGlueMetadata", "Effect": "Allow", "Action": "glue:SendMetadata", "Resource": catalog}]})
    context_trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "context.amazonaws.com"}, "Action": ["sts:AssumeRole", "sts:SetContext"],
                                                             "Condition": {"StringEquals": {"aws:SourceAccount": ACCOUNT}, "ArnLike": {"aws:SourceArn": f"arn:aws:context:{REGION}:{ACCOUNT}:*"}}}]}
    all_tables = list(data["arrow"])
    full = role(f"{name}-data-full", context_trust, data_access_policy(database, bucket, all_tables))
    limited = role(f"{name}-data-limited", context_trust, data_access_policy(database, bucket, [t for t in all_tables if t != "payments"]))
    save(roles=[f"{name}-ingest", f"{name}-data-full", f"{name}-data-limited"])
    say("roles: ingestion (Glue assumes it), data-full (all five tables), data-limited (no Glue or S3 access to payments)")

    before = glue.get_catalog_discovery().get("Mode")
    if "discovery_before" not in state():
        save(discovery_before=before)
    if before != "OPTED_IN":
        changed = glue.put_catalog_discovery(Mode="OPTED_IN")
        say("Glue catalog auto-discovery was", before, "-> now", changed.get("Mode"), "| errors:", changed.get("Errors"))
    time.sleep(20)

    connect()


# ---------------------------------------------------------------- reading the graph

def search(context_id: str, query: str, kind: str = "AUTO", limit: int = 8) -> list:
    found = attempt(f"search '{query}'", ctx.search_agent_context, agentContextId=context_id, query=query, searchType=kind, maxResults=limit)
    return (found or {}).get("items", [])


def describe(item: dict) -> str:
    p = flat(item.get("properties"))
    label = p.get("name") or p.get("displayName") or p.get("qualifiedName") or item.get("nodeId") or item.get("edgeId")
    kind = p.get("type") or p.get("nodeType") or p.get("entityType") or item.get("entityType")
    return f"{kind}:{label} ({item.get('score', 0):.2f})"


def wait() -> None:
    st = state()
    for key, context_id in st["contexts"].items():
        got = attempt("get agent context", ctx.get_agent_context, agentContextId=context_id) or {}
        say(f"context {key}: status {got.get('status')}")
    first = next(iter(st["contexts"].values()))
    for _ in range(90):
        items = search(first, "orders", "KEYWORD")
        if items:
            elapsed = time.time() - st["created_at"]
            say(f"first search result {elapsed:.0f} s after the agent context was created:", [describe(i) for i in items[:5]])
            save(first_result_s=round(elapsed))
            return
        time.sleep(20)
    say("no search result after 30 minutes of polling")


def graph() -> None:
    """Inventory of each context: nodes by type, and the edge kinds around every table node. Run it again later:
    enrichment (join paths, entity resolution) happens in the background."""
    st = state()
    for key, context_id in st["contexts"].items():
        nodes = {}
        for query in ("customers", "orders", "order_items", "products", "payments", "id", "amount date status", st["database"]):
            for kind in ("KEYWORD", "SEMANTIC"):
                for item in search(context_id, query, kind, 50):
                    if item.get("nodeId"):
                        nodes[item["nodeId"]] = flat(item.get("properties"))
        by_type = {}
        for node_id, p in nodes.items():
            by_type.setdefault(node_id.split(":")[0], []).append(str(p.get("name") or p.get("sourceId") or node_id)[-40:])
        age = time.time() - st["created_at"]
        say(f"[{key}] about {age / 60:.0f} min after creation: {len(nodes)} distinct nodes found by search:", {t: len(v) for t, v in sorted(by_type.items())})
        for t, names in sorted(by_type.items()):
            say(f"   {t}: {sorted(names)[:40]}")
        edge_kinds, joins = {}, []
        for node_id in [n for n in nodes if n.startswith("glueTable")]:
            page = attempt("traverse", ctx.traverse_agent_context, agentContextId=context_id, nodeId=node_id, maxResults=100, traversalStrategy={"direction": "BOTH", "maxDepth": 1}) or {}
            for item in page.get("items", []):
                for edge in item.get("pathEdges") or []:
                    ep = flat(edge.get("properties"))
                    kind = str(ep.get("type") or ep.get("edgeType") or ep.get("label") or "?")
                    other = item["nodeId"].split(":")[0]
                    edge_kinds[f"{kind} <-> {other}"] = edge_kinds.get(f"{kind} <-> {other}", 0) + 1
                    if other == "glueTable" or "join" in json.dumps(ep, default=str).lower():
                        joins.append(json.dumps({"from": edge["edgeId"]["from"][-30:], "to": edge["edgeId"]["to"][-30:], **ep}, default=str)[:400])
        say(f"   edges around table nodes: {edge_kinds}")
        for line in sorted(set(joins))[:12]:
            say("   table-to-table or join edge:", line)
        if key == "caller" and nodes:
            for prefix in ("glueTable", "glueColumn"):
                one = next((n for n in nodes if n.startswith(prefix)), None)
                if one:
                    say(f"   one {prefix} node: id {one[:120]} | properties {json.dumps(nodes[one], default=str)[:900]}")


def sql_section(st: dict, truth: dict, database: str) -> None:
    say("## 4. ExecuteSql through each connection")
    arn = lambda t: f"arn:aws:glue:{REGION}:{ACCOUNT}:table/{database}/{t}"
    q = lambda t: f'"{arn(t)}"'
    # Unquoted identifiers are folded to upper case by the engine, so lower-case Glue column names need double quotes.
    statements = {
        "unquoted column": (f"SELECT status, COUNT(*) AS n FROM {q('orders')} GROUP BY status", ["orders"]),
        "orders by status": (f'SELECT "status", COUNT(*) AS n FROM {q("orders")} GROUP BY "status" ORDER BY "status"', ["orders"]),
        "revenue by category": (f'SELECT p."category", ROUND(SUM(i."quantity" * i."unit_price"), 2) AS revenue FROM {q("order_items")} i JOIN {q("products")} p ON p."product_id" = i."product_id" GROUP BY p."category" ORDER BY p."category"', ["order_items", "products"]),
        "payments count": (f"SELECT COUNT(*) AS n FROM {q('payments')}", ["payments"]),
        "customers joined to payments": (f'SELECT COUNT(DISTINCT o."cust_id") AS n FROM {q("orders")} o JOIN {q("payments")} pay ON pay."order_id" = o."order_id"', ["orders", "payments"]),
        "table not declared": (f"SELECT COUNT(*) AS n FROM {q('customers')}", ["orders"]),
        "write attempt": (f"DELETE FROM {q('orders')}", ["orders"]),
    }
    for key in st["contexts"]:
        for label, (sql, used) in statements.items():
            started = time.time()
            try:
                got = ctx.execute_sql(agentContextId=st["contexts"][key], connectionId=st["connections"][key]["id"],
                                      query={"sql": {"statement": sql, "tables": [{"glueTableArn": arn(t)} for t in used]}})
                rows = [[next(iter(v.values())) for v in r["values"]] for r in got["rows"][:8]]
                say(f"  [{key}] {label}: {time.time() - started:.2f} s | {rows}")
            except Exception as error:
                say(f"  [{key}] {label}: {time.time() - started:.2f} s | {problem(error)}")



def test() -> None:
    st = state()
    truth, database = st["truth"], st["database"]
    main = st["contexts"].get("caller") or next(iter(st["contexts"].values()))
    main_connection = st["connections"].get("caller", next(iter(st["connections"].values())))["id"]

    only = sys.argv[2] if len(sys.argv) > 2 else ""
    if only == "sql":
        return sql_section(st, truth, database)
    say("## 1. Search")
    node_ids = {}
    for query, kind in (("orders", "KEYWORD"), ("customer email address", "SEMANTIC"), ("payment card", "AUTO"), ("how much did a customer spend", "SEMANTIC"), ("cust_id", "KEYWORD")):
        started = time.time()
        items = search(main, query, kind)
        say(f"  {kind} '{query}': {len(items)} items in {time.time() - started:.2f} s:", [describe(i) for i in items[:6]])
        for item in items:
            p = flat(item.get("properties"))
            node_ids.setdefault(str(p.get("name") or ""), item.get("nodeId"))
    sample = (search(main, "orders", "KEYWORD") or [{}])[0]
    say("  one item in full:", json.dumps({"entityType": sample.get("entityType"), "summary": (sample.get("summary") or "")[:300], "properties": flat(sample.get("properties"))}, default=str)[:1500])

    say("## 2. Traverse from the orders table, both directions, depth 2")
    start = node_ids.get("orders") or sample.get("nodeId")
    if start:
        seen, token, edges = [], None, {}
        for _ in range(5):
            page = attempt("traverse", ctx.traverse_agent_context, agentContextId=main, nodeId=start, maxResults=50,
                           traversalStrategy={"direction": "BOTH", "maxDepth": 2}, **({"nextToken": token} if token else {}))
            if not page:
                break
            for item in page["items"]:
                p = flat(item.get("properties"))
                seen.append(f"d{item['depth']} {p.get('type') or p.get('nodeType')}:{p.get('name')}")
                for edge in item.get("pathEdges") or []:
                    ep = flat(edge.get("properties"))
                    kind = str(ep.get("type") or ep.get("edgeType") or ep.get("label") or sorted(ep)[:4])
                    edges[kind] = edges.get(kind, 0) + 1
                    if "join" in json.dumps(ep, default=str).lower():
                        say("  join-like edge:", json.dumps(ep, default=str)[:500])
            token = page.get("nextToken")
            if not token:
                break
        say(f"  {len(seen)} nodes reached; edge kinds: {edges}")
        say("  nodes:", seen[:40])

    say("## 3. Agentic retrieval (answers compared with the generator's ground truth below)")
    for question in ("Which tables and columns do I join to get revenue by product category?",
                     "How many orders have the status SHIPPED?",
                     "Which column links an order to the customer who placed it?",
                     "Which tables hold personal or payment data?"):
        started = time.time()
        got = attempt("agentic retrieve", ctx.agentic_retrieve, agentContextId=main, messages=[{"role": "USER", "content": question}])
        if got:
            say(f"  Q: {question} | {time.time() - started:.1f} s | context items {len(got.get('retrievedContext', []))} | citations {len(got.get('citations') or [])}")
            say("     A:", (got.get("answer") or "(no answer field)").replace("\n", " ")[:700])
    say("  ground truth:", json.dumps(truth))

    sql_section(st, truth, database)

    say("## 5. What the limited connection's graph still shows about payments")
    if "limited" in st["contexts"]:
        for query in ("payments", "card_last4"):
            items = search(st["contexts"]["limited"], query, "KEYWORD")
            say(f"  search '{query}' in the limited context: {len(items)} items:", [describe(i) for i in items[:5]])
            for item in items[:2]:
                say("    summary:", (item.get("summary") or "")[:200], "| properties:", json.dumps(flat(item.get("properties")), default=str)[:400])
        got = attempt("agentic retrieve (limited)", ctx.agentic_retrieve, agentContextId=st["contexts"]["limited"], messages=[{"role": "USER", "content": "What columns does the payments table have, and how many payments are there?"}])
        if got:
            say("  agentic answer in the limited context:", (got.get("answer") or "").replace("\n", " ")[:600])


# ---------------------------------------------------------------- MCP

def rpc(url: str, body: dict, session_id: str | None = None) -> tuple[int, dict, dict]:
    data = json.dumps(body).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    request = AWSRequest(method="POST", url=url, data=data, headers=headers)
    SigV4Auth(session.get_credentials().get_frozen_credentials(), "context-mcp", REGION).add_auth(request)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=dict(request.headers), method="POST"), timeout=90) as response:
            raw, status, response_headers = response.read().decode(), response.status, dict(response.headers)
    except urllib.error.HTTPError as error:
        return error.code, {"error": error.read().decode()[:400]}, dict(error.headers)
    if "text/event-stream" in response_headers.get("Content-Type", ""):
        payloads = [json.loads(line[5:]) for line in raw.splitlines() if line.startswith("data:")]
        return status, (payloads[-1] if payloads else {}), response_headers
    return status, (json.loads(raw) if raw.strip() else {}), response_headers


def mcp() -> None:
    st = state()
    main = st["contexts"].get("caller") or next(iter(st["contexts"].values()))
    url = f"https://context-mcp.{REGION}.api.aws/mcp"
    say("endpoint", url, "| SigV4 signing name context-mcp")
    unsigned = urllib.request.Request(url, data=b'{"jsonrpc":"2.0","id":0,"method":"tools/list"}', headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}, method="POST")
    try:
        urllib.request.urlopen(unsigned, timeout=30)
        say("unsigned request: accepted (unexpected)")
    except urllib.error.HTTPError as error:
        say("unsigned request: HTTP", error.code, error.read().decode()[:200])
    started = time.time()
    status, body, headers = rpc(url, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "context-lab", "version": "1.0"}}})
    result = body.get("result", {})
    session_id = headers.get("Mcp-Session-Id") or headers.get("mcp-session-id")
    say(f"initialize: HTTP {status} in {time.time() - started:.2f} s | protocol {result.get('protocolVersion')} | server {result.get('serverInfo')} | capabilities {list(result.get('capabilities', {}))} | session header: {bool(session_id)} | content type {headers.get('Content-Type')}")
    if body.get("error"):
        say("  error:", str(body["error"])[:400])
    rpc(url, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session_id)
    cursor, page, names = None, 0, []
    while page < 12:
        page += 1
        status, body, _ = rpc(url, {"jsonrpc": "2.0", "id": 10 + page, "method": "tools/list", "params": ({"cursor": cursor} if cursor else {})}, session_id)
        tools = body.get("result", {}).get("tools", [])
        cursor = body.get("result", {}).get("nextCursor")
        say(f"tools/list page {page}: HTTP {status} | {len(tools)} tools: {[t['name'] for t in tools]} | nextCursor: {bool(cursor)}")
        names += [t["name"] for t in tools]
        if page == 1 and tools:
            say("  first tool input schema keys:", list(tools[0].get("inputSchema", {}).get("properties", {})))
        if not cursor:
            break
    say(f"{len(names)} tools over {page} pages")
    for tool, arguments in (("context___SearchAgentContext", {"agentContextId": main, "query": "orders", "searchType": "KEYWORD", "maxResults": 3}),
                            ("context___AgenticRetrieve", {"agentContextId": main, "messages": [{"role": "USER", "content": "Which column links an order to its customer?"}]})):
        if tool not in names:
            say(tool, "is not in the tool list")
            continue
        started = time.time()
        status, body, _ = rpc(url, {"jsonrpc": "2.0", "id": 50, "method": "tools/call", "params": {"name": tool, "arguments": arguments}}, session_id)
        result = body.get("result", {})
        text = " ".join(c.get("text", "") for c in result.get("content", []) if isinstance(c, dict))
        say(f"tools/call {tool}: HTTP {status} in {time.time() - started:.2f} s | isError {result.get('isError')} | content blocks {len(result.get('content', []))} | {len(text)} characters | error {str(body.get('error'))[:300]}")
        say("  start of the text:", text[:400].replace("\n", " "))


# ---------------------------------------------------------------- change, teardown

def change() -> None:
    st = state()
    database, bucket = st["database"], st["bucket"]
    main = st["contexts"].get("caller") or next(iter(st["contexts"].values()))
    current = glue.get_table(DatabaseName=database, Name="customers")["Table"]
    cols = current["StorageDescriptor"]["Columns"] + [{"Name": "loyalty_tier_zq", "Type": "string", "Comment": "Loyalty programme tier"}]
    glue.update_table(DatabaseName=database, TableInput=table_input("customers", cols, bucket))
    glue.create_table(DatabaseName=database, TableInput={**table_input("orders", [{"Name": "refund_id", "Type": "bigint"}, {"Name": "order_id", "Type": "bigint"}, {"Name": "refund_amount", "Type": "double"}], bucket),
                                                          "Name": "refunds_zq", "Description": "Refunds issued against orders"})
    changed_at = time.time()
    say("added column customers.loyalty_tier_zq and table refunds_zq in Glue; polling the graph")
    pending = {"loyalty_tier_zq", "refunds_zq"}
    for _ in range(90):
        for word in sorted(pending):
            if any(word in json.dumps(i, default=str) for i in search(main, word, "KEYWORD", 5)):
                say(f"  '{word}' found in the graph {time.time() - changed_at:.0f} s after the Glue change")
                pending.discard(word)
        if not pending:
            return
        time.sleep(20)
    say("  not found after 30 minutes:", sorted(pending))


def teardown() -> None:
    st = state()
    for key, context_id in (st.get("contexts") or {}).items():
        attempt(f"delete context {key}", ctx.delete_agent_context, agentContextId=context_id)
    for _ in range(40):
        left = [c for c in (attempt("list contexts", ctx.list_agent_contexts) or {}).get("items", []) if st.get("name", "\0") in str(c.get("name"))]
        if not left:
            break
        time.sleep(15)
    for key, made in (st.get("connections") or {}).items():
        attempt(f"delete connection {key}", ctx.delete_connection, connectionId=made["id"], deletionMode="DELETE")
    time.sleep(20)
    if st.get("discovery_before") and st["discovery_before"] != "OPTED_IN":
        back = attempt("restore auto-discovery", glue.put_catalog_discovery, Mode=st["discovery_before"])
        say("Glue auto-discovery put back to", (back or {}).get("Mode"))
    attempt("delete database", glue.delete_database, Name=st["database"])
    for role_name in st.get("roles", []):
        attempt("delete role policy", iam.delete_role_policy, RoleName=role_name, PolicyName="lab")
        attempt("delete role", iam.delete_role, RoleName=role_name)
    listed = attempt("list objects", s3.list_objects_v2, Bucket=st["bucket"]) or {}
    if listed.get("Contents"):
        s3.delete_objects(Bucket=st["bucket"], Delete={"Objects": [{"Key": o["Key"]} for o in listed["Contents"]]})
    attempt("delete bucket", s3.delete_bucket, Bucket=st["bucket"])
    name = st.get("name", "\0")
    remains = {
        "agent contexts": len([c for c in (attempt("list contexts", ctx.list_agent_contexts) or {}).get("items", []) if name in str(c.get("name"))]),
        "connections": len([c for c in (attempt("list connections", ctx.list_connections) or {}).get("items", []) if name in str(c.get("name"))]),
        "roles": len([r for page in iam.get_paginator("list_roles").paginate() for r in page["Roles"] if r["RoleName"].startswith(name)]),
        "Glue databases": len([d for page in glue.get_paginator("get_databases").paginate() for d in page["DatabaseList"] if d["Name"] == st.get("database")]),
        "buckets": len([b for b in s3.list_buckets()["Buckets"] if b["Name"] == st.get("bucket")]),
        "Glue auto-discovery": glue.get_catalog_discovery().get("Mode"),
    }
    say("teardown done; what remains:", remains)


if __name__ == "__main__":
    {"setup": setup, "connect": connect, "wait": wait, "graph": graph, "test": test, "mcp": mcp, "change": change, "teardown": teardown}[sys.argv[1]]()
