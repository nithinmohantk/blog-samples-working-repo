# S3 Tables PutRows, tested

Sample for the article [S3 Tables PutRows, Tested: Validation Errors, Freshness and Throughput](https://www.dataa.dev/2026/12/02/s3-tables-putrows-tested-validation-freshness-throughput/).

Two files, run from AWS CloudShell. They need a boto3 that has `put_rows` (1.44.17 was used; the CloudShell default was older).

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

## Cost

One run of `lab.py run` ingests about 5 GiB of JSON at $0.01 per GB in Ireland, so a few cents, plus seconds of storage.

## What has been verified

`examples/run-2026-12-02.txt` holds the output of the second run, the producer demo, the load figures of the first run and the S3 Tables price lines from the AWS Price List API, all from eu-west-1 on 2 December 2026.

Not verified: Avro payloads, partitioned tables, the per-account limit of 1,000 requests a second (never reached: no request was refused), the 10 GB/s table quota, schema changes while rows are buffered, a second writer through the Iceberg REST endpoint, SSE-KMS tables, compaction of the small files afterwards, a query engine reading the table, retries in `producer.py` (no retryable error occurred), and an Amazon Data Firehose pipeline for comparison. There is no CI because the lab needs an AWS account.
