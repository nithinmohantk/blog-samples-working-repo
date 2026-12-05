# Azure HorizonDB against Azure Database for PostgreSQL flexible server, measured

Sample for the article **Azure HorizonDB Against PostgreSQL Flexible Server, Measured: Vector Search, Failover and Cost** on [dataa.dev](https://www.dataa.dev/).

`lab.py` loads the same table and the same 100,000 vectors into both services, builds the same index on each, compares
recall and latency with and without a tenant filter, and runs a write probe that shows how long a client goes without a
successful write during a failover.

## What you need

Two databases you have created yourself (the script creates none): an Azure HorizonDB cluster with a pool, and an Azure
Database for PostgreSQL flexible server, each reachable from where you run the script and each with `vector` and
`pg_diskann` on the `azure.extensions` allow list. Both cost money while they exist.

The script signs in with whatever is in two environment variables. I used Microsoft Entra ID, so the "password" is a
short-lived access token and no database password exists:

```
pip install -q "psycopg[binary]" numpy
export HDB_HOST=<cluster read-write endpoint> FLEX_HOST=<server>.postgres.database.azure.com PGUSER_LAB=<entra admin role>
export FLEX_PASSWORD=$(az account get-access-token --resource-type oss-rdbms --query accessToken -o tsv)
export HDB_PASSWORD=$FLEX_PASSWORD          # the same token works for both; it expires, so refresh it before long runs

python3 lab.py info                 # version, extension versions, settings, round trip
python3 lab.py load                 # 100,000 rows x 384 dimensions into both
python3 lab.py index hnsw           # or: index diskann
python3 lab.py query                # recall and latency against an exact scan
python3 lab.py probe hdb 300        # start a failover while this runs; also: probe flex 300
python3 lab.py drop
```

Leave `HDB_HOST` or `FLEX_HOST` empty to run against one service only. Nothing secret is printed, and host names are
masked in the output.

## What was verified

One session against two databases in Sweden Central (2 vCores per node, zone-redundant high availability), with the
client in Azure Cloud Shell in West Europe. The output is in `examples/run.txt`.

- Same engine (PostgreSQL 17.11, pgvector 0.8.7); HNSW and DiskANN recall and server-side times within a fraction of a millisecond of each other
- Filtered HNSW with iterative scans off returned 0.9 rows of 10 on both; `relaxed_order` returned 10 on both
- Time without a successful write during failover: flexible server 37.3 s, 36.7 s (forced) and 34.4 s (planned); HorizonDB 9.9 s and 8.7 s
- No acknowledged write was lost in any run

## What was not verified

Larger data, concurrent clients, write throughput, reads on the second HorizonDB node, a real zone outage, a HorizonDB
planned failover, Private Link, restore, and anything about cost beyond list prices.

## Two faults that are fixed in the script as it stands

- psycopg prepares a statement after it has run a few times. The exact baseline and the approximate query have the same
  text, so the plan cached while index scans were disabled was reused and every run reported recall 1.000. The script
  now connects with `prepare_threshold=None`.
- The first test vectors had independent noise in all 384 dimensions. HNSW recall on them was 0.2 to 0.4, which
  describes the data. The generator now projects a 16-dimension mixture into 384 dimensions.
