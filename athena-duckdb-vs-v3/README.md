# Athena engine version 3 beside Athena powered by DuckDB

Sample for the article [Athena Powered by DuckDB Beside Engine Version 3: Same Queries, Two Engines](https://www.dataa.dev/2026/12/02/athena-duckdb-vs-engine-version-3-same-queries-two-engines/).

One script, `lab.py`, run from AWS CloudShell in a Region where the DuckDB engine is in preview (Ireland was used).

```bash
pip install -q -U boto3        # CloudShell's copy may be older than the preview
python3 lab.py setup           # about ten minutes
python3 lab.py compat
python3 lab.py perf
python3 lab.py extra
python3 lab.py teardown        # removes everything setup created
```

| Step | What it does |
| :--- | :--- |
| `setup` | A private S3 bucket, a Glue database `duck_lab`, one workgroup per engine, and generated tables: 200 million orders (Hive, Parquet, partitioned by month), 1 million customers, 20,000 products, and an Iceberg table of the first three months. Engine version 3 writes all of it, so both engines read the same files. |
| `compat` | 45 statements written for engine version 3, run on both engines, with the answers compared. |
| `perf` | 13 queries, three runs each on each engine; median engine time and bytes scanned. |
| `extra` | A DuckDB rewrite for each statement that failed or changed its answer; what a DuckDB query reports about DPUs; 60 lookups, 20 at a time, on each engine. |
| `teardown` | Drops the tables and deletes the database, the workgroups and the bucket. |

It costs money to run: engine version 3 is billed by bytes scanned and DuckDB by DPU and time. In the run recorded here, engine version 3 scanned about 20 GB in total. All data is generated, and the script prints nothing that identifies the account.

## What has been verified

`examples/` holds the output of one run on 2 December 2026 in eu-west-1, with boto3 1.44.17 for the `extra` step. Not verified: anything larger than 3.25 GB of data, the Arrow and ADBC interfaces, the DuckDB extension for Athena, S3 Tables, and the DPUs actually billed, which the query statistics did not report. There is no CI for this sample because it needs an AWS account.
