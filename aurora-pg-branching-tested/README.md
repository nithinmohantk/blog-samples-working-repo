# Aurora PostgreSQL database branching, tested

Companion code for the dataa.dev article "Aurora PostgreSQL Database Branching, Tested: Encryption Limit, Branch Point, Isolation and Time-to-Live Rules".

Database branching for Aurora PostgreSQL was announced in preview on 2 December 2026 (PostgreSQL 17 and later; us-east-2, eu-central-1, ap-south-1). `lab.py` builds a small cluster, creates branches and records what the service does. `ci_branch.py` is a create/delete helper for a branch-per-pull-request pipeline.

## Files

| File | What it is |
| --- | --- |
| `lab.py` | The measurements, one step at a time. Output is appended to `run.txt` with account IDs, addresses and endpoint IDs masked. |
| `ci_branch.py` | `create` (idempotent, with a preflight for encryption, engine version and quota) and `delete`. Prints only the endpoint on stdout. |

## Run it

From AWS CloudShell (any Region; the lab uses eu-central-1):

```bash
pip install -U boto3 "psycopg[binary]"     # needs an SDK with create_branch (boto3 1.44.22 was used)
python3 lab.py setup        # about 6 minutes: security group, subnet group, Serverless v2 cluster on the default key
python3 lab.py seed         # about 1 minute: 200,000 customers, 3,000,000 orders, two roles
python3 lab.py kms          # only if an earlier KMS-encrypted cluster is in state.json: records the refusal
python3 lab.py branch       # API shapes, first branch, then three at once
python3 lab.py cut          # where in time a branch starts
python3 lab.py isolation    # writes on the parent and on a branch, checked from the other side
python3 lab.py limits       # time to live, capacity, names, child and grandchild branches
python3 lab.py auth         # IAM database authentication, the managed master secret, TLS, CloudWatch dimensions
python3 lab.py pause        # first statement on an idle branch, twice (7 minutes idle in between)
python3 lab.py status
python3 lab.py teardown     # deletes everything and prints a zero-count line
```

The cluster is publicly accessible behind a security group that admits only the CloudShell address. This is a lab layout. If CloudShell restarts it gets a new address; `setup` adds it to the security group when run again.

## What was measured (10 December 2026, eu-central-1, Aurora PostgreSQL 17.11, boto3 1.44.22, AWS CLI 2.43.3)

| Question | Result |
| --- | --- |
| Parent created with `StorageEncrypted=True` (key `aws/rds`) | `InvalidBranchSource: The DB cluster ... can't be branched because its storage is encrypted with a customer managed key or the AWS managed key aws/rds.` |
| Parent created with no encryption arguments | `StorageEncryptionType: sse-rds`, no KMS key; branches created |
| `create_branch` call | 0.4 s, status `creating` |
| Time to `available` | 122 s, 112 s, 113 s (child), 99 s (`ci_branch.py`); three requested together: 129 s |
| First statement after `available` | 0.4 s |
| Branch point | Last parent row on the branch written 3.2 s after the call returned; 108.6 s before `available` |
| Parent write after branching | Not visible on the branch |
| Branch DDL, 750,000-row update, drop, create | Parent and sibling branch unchanged (checksum equal); update took 56.9 s at a 2 ACU cap |
| `pg_database_size` | Parent 871 MB, changed branch 1155 MB, untouched branch 871 MB |
| Role created on the parent after branching | Not on the branch |
| IAM database authentication on a branch | Works; same grants and denials as on the parent |
| Parent's Secrets Manager master password on a branch | Works |
| TLS | TLSv1.3 |
| CloudWatch | Dimension `BranchName`; metrics seen: ACUUtilization, CPUUtilization, DatabaseConnections, EngineUptime, FreeableMemory, ReadThroughput, ServerlessDatabaseCapacity, WriteThroughput |
| No `TtlSeconds` | Accepted; expiry 24 hours ahead; MaxCapacity 16, auto-pause 300 s |
| `TtlSeconds` 1800 or 91 days | `InvalidParameterValue`: between 3600 and 7776000 |
| `MaxCapacity` 128 | `InvalidParameterValue`: between 1.0 and 64.0, default 16.0 |
| Duplicate name | `BranchAlreadyExists` |
| Child branch with `TtlSeconds` | `InvalidParameterCombination`: a branch created from a branch expires with its source |
| Child branch without `TtlSeconds` | Accepted; same expiry as its source; MaxCapacity 16 (source had 2) |
| Child of a branch with under an hour left | `InvalidBranchState`: source must expire in at least 3600 seconds |
| Grandchild | `InvalidBranchSource`: a branch created from a branch can't be branched |
| Delete a branch that has a child | `InvalidBranchState`: delete the child branches first |
| First statement on an idle branch | 17.3 s (never used, about 7 minutes old) and 14.8 s (after 7 more idle minutes); API status `available` both times |
| Delete the parent instance and cluster with 7 branches present | Both calls accepted; all branches went to `deleting`, including one whose own delete had been refused |
| `ci_branch.py` | create 99 s; second create immediate; delete 52 s; exit 2 with a message on the KMS-encrypted cluster |

Endpoint form: `<id>.branch.eu-central-1.rds.amazonaws.com`. Branch ARN form: `arn:aws:rds:<region>:<account>:branch:cluster-<resource id>/br-<id>`. A branch does not appear in `describe-db-clusters`.

## What has not been verified

- Dynamic data masking on a branch, provisioned parents, large databases, parents under write load.
- us-east-2 and ap-south-1, and the console.
- Whether deleting the parent removes branches without separate delete calls (six of seven had been requested in the same minute).
- Storage billed per branch. No storage metric appeared under `BranchName` in the time the lab ran.
- Timings are single measurements from a client in another Region.

## Cost

Two Serverless v2 clusters at their minimum for under an hour, eight short-lived branches, a managed secret. A few US dollars at most. `teardown` removes the branches, clusters, subnet group and security group.
