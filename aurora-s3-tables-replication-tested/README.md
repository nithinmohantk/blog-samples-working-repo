# Aurora PostgreSQL integration with Amazon S3 Tables, tested

Companion code for the dataa.dev article "Aurora PostgreSQL to S3 Tables: Replication Lag, Deletes and Schema Changes, Tested".

`lab.py` builds a small Aurora PostgreSQL cluster and a table bucket, creates the integration (preview, announced 2 December 2026), and measures what a consumer of the Iceberg tables would see.

## Run it

From AWS CloudShell, one step at a time:

```bash
pip install -q -U boto3 pg8000 "pyiceberg[pyarrow]" duckdb
python3 lab.py setup        # about 8 minutes: network, cluster, table bucket and policy, seed data
python3 lab.py integrate    # about 12 minutes: creates the integration and waits for the first sync
python3 lab.py lag2         # about 6 minutes: lag as DuckDB sees it on the main branch
python3 lab.py deletes2     # up to 17 minutes: what PyIceberg and DuckDB return after updates and deletes
python3 lab.py schema       # sections A to D: three in-place changes and one resync
python3 lab.py schema2      # sections E and F: a second resync, read throughout, and a dropped primary key
python3 lab.py status       # any time
python3 lab.py teardown     # about 15 minutes: removes everything
```

`lag` and `dml` are the first versions of the lag and delete steps. They are kept because the recorded run includes them, but their figures are not reliable: they watch every snapshot in the metadata file, including the staging branch that readers cannot see, and count rows from snapshot summaries, which count each upsert twice. Use `lag2` and `deletes2`.

## What it creates

A VPC with two public subnets, a security group that admits only the CloudShell address on port 5432, an Aurora PostgreSQL 18.6 cluster with one `db.r6g.large` instance that is publicly accessible behind that security group, a table bucket with a resource policy for `export.rds.amazonaws.com`, and one integration. The master password is managed by Aurora in Secrets Manager; the script reads it to connect and never prints it. Connections are verified against the Amazon RDS certificate bundle.

This is a lab layout. Do not copy the public instance into anything real.

## The table bucket policy

The Aurora User Guide described the policy the integration needs but did not print it when this was written (3 December 2026). The one in `seed()` was written from that description and worked. It may grant more than is needed; prefer the official policy once it is published.

## Cost

One `db.r6g.large` Aurora instance for as long as you leave it, plus Aurora storage and I/O and a little S3 Tables storage. The preview does not charge for ongoing replication; the first sync and each resync use Aurora export, which is charged. The recorded run lasted about two and a quarter hours. Run `teardown` when you finish and check that its last line shows zeros.

## What has been verified

`examples/run-2026-12-03.txt` is the output of one run from CloudShell in eu-west-1 on 3 December 2026, including the two places where a step stopped and the checks made by hand afterwards.

Not verified: Athena, EMR and Redshift as readers; `pg_columnmask` masking; tables larger than a million rows; heavy sustained write load; more than one integration on a bucket; cross-account targets; customer managed KMS keys. There is no CI because the lab needs an AWS account.
