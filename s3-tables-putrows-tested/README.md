# S3 Tables PutRows, tested

Sample for the article [S3 Tables PutRows, Tested: Validation Errors, Freshness and Throughput](https://www.dataa.dev/2026/12/02/s3-tables-putrows-tested-validation-freshness-throughput/).

Three files, run from AWS CloudShell. They need a boto3 that has `put_rows` (1.44.17 was used; the CloudShell default was older).

```bash
pip install -q -U boto3
python3 lab.py run        # about 5 minutes; removes what it created when it ends
python3 lab.py producer   # about a minute: producer.py against a new table, with two bad rows in the batch
python3 lab.py teardown   # only needed if a run was interrupted
```

## lab.py

`run` creates a table bucket, a namespace and an Iceberg table with six columns, then:

- **A.** Sends valid and invalid requests and prints what comes back: a wrong type, a JSON array, a missing or null required column, an unknown column, a column name in another case, a number as a string, too many decimal places, a timestamp without a zone, CRLF line endings, an empty payload, 100,001 rows and a 53.8 MiB payload.
- **B.** Sends 1,000 rows three times and times each from the request to the committed snapshot.
- **C.** Times single requests of 1 to 100,000 rows.
- **D.** Runs eight producer threads for 60 seconds with 10,000-row requests, with the SDK's retries switched off so that every refusal would show.
- **E.** Reads the table's Iceberg metadata file and prints each snapshot, then compares the rows PutRows accepted with the rows in the table, and sends one row twice.

It reads snapshots straight from the table's `metadata.json` through the S3 API, so no query engine is needed.

## producer.py

`send(client, table_arn, rows)` batches rows within the request quotas, retries throttling and server errors with exponential backoff and full jitter, and uses the row index in a `SchemaValidationException` to set the bad row aside and send the rest again. `python3 lab.py producer` runs it against a new table.

## extras.py

The cases the first lab left out. It needs more packages:

```bash
pip install -q -U boto3 fastavro "pyiceberg[pyarrow]" duckdb aiohttp
python3 extras.py run                 # about 6 minutes; removes what it created when it ends
python3 extras.py run I K             # only some sections
python3 extras.py schema-wait         # up to 40 minutes; removes what it created when it ends
python3 extras.py compaction-start    # about 9 minutes; leaves a table in place
python3 extras.py compaction-check    # any time later
python3 extras.py compaction-teardown
```

- **G.** Avro object container files: plain, deflate, a wrong type, an unknown field, optional columns left out.
- **H.** A table partitioned by `identity(tenant)`: 50 tenants in a request, then 1,000 and 1,001.
- **I.** Adds a column through PyIceberg straight after a write and retries until it is allowed. `schema-wait` does the same with a longer wait and a control table that PutRows never wrote to.
- **J.** Reads the rows back through the S3 Tables Iceberg REST endpoint with PyIceberg, and removes duplicates from a resent batch with DuckDB.
- **K.** Signs one PutRows request with the SDK and replays it over 400 connections for 15 seconds to pass the request-rate limit, while `producer.send` writes to the same table. This sends about 45,000 requests to your account's PutRows endpoint; other PutRows producers in the same account and Region will be throttled while it runs.

`compaction-start` writes 16 small commits half a minute apart and leaves the table so that maintenance can be watched.

## Cost

One run of `lab.py run` ingests about 5 GiB of JSON at $0.01 per GB in Ireland, so a few cents, plus seconds of storage.

## What has been verified

`examples/run-2026-12-02.txt` holds the output of the second run, the producer demo, the load figures of the first run and the S3 Tables price lines from the AWS Price List API, all from eu-west-1 on 2 December 2026.

`examples/extras-2026-12-02.txt` holds the output of `extras.py` from the same day with boto3 1.44.18.

Not verified: the 10 GB/s table quota, a second writer through the Iceberg REST endpoint, SSE-KMS tables, and an Amazon Data Firehose pipeline for comparison. Compaction had not rewritten the small files when the table was 13 minutes old. There is no CI because the lab needs an AWS account.
