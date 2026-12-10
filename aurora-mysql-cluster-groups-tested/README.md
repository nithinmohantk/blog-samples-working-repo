# Aurora MySQL database cluster groups, tested

Companion code for the dataa.dev article "Aurora MySQL Database Cluster Groups, Tested: Routing Endpoint, Session Rules and an Online Data Move".

Database cluster groups for Aurora MySQL were announced in preview on 2 December 2026 (Aurora MySQL 8.4, nine Regions). `lab.py` builds a group with routing and two member clusters, then measures routing behaviour, latency through the router and two online data moves under write load. `retry.py` holds the retry rules an application needs at the routing endpoint.

## Files

| File | What it is |
| --- | --- |
| `lab.py` | The lab, one step at a time. Output is appended to `run.txt` with account IDs, addresses and resource IDs masked. |
| `retry.py` | `run_in_transaction(connect, work)`: retries by error code, reconnects when the session is lost, refuses to repeat a non-idempotent transaction whose commit is in doubt. |
| `tests/test_retry.py` | Eight unit tests for the retry rules. No AWS calls. |

## Run it

From AWS CloudShell in a preview Region (the lab uses eu-west-1):

```bash
pip install -U boto3 pymysql cryptography
python3 lab.py shape        # API operations and shapes in your SDK (boto3 1.44.22 was used)
python3 lab.py net          # VPC 10.77.0.0/16, two public subnets, security group, key pair, t4g.nano jump host
python3 lab.py group        # group with routing; about 23 minutes
python3 lab.py members      # two clusters on 8.4.mysql_aurora.8.4.900, joined, one Serverless v2 writer each; about 8 minutes
python3 lab.py tunnel       # SSH tunnel: routing endpoint and both member endpoints on local ports
python3 lab.py route        # mappings, router users, routing rules, session defaults, pinning
python3 lab.py latency      # 1,000 point reads direct and 1,000 through the router
python3 lab.py move         # 400,000-row collocation moved m1 -> m2 under a writer and a reader, automatic cutover
python3 lab.py moveback     # moved back with MANUAL_CUTOVER = 1 while a writer uses retry.py
python3 lab.py status
python3 lab.py teardown     # removes everything, prints a zero-count line
PYTHONPATH=. python3 -m unittest tests/test_retry.py
```

The routing endpoint is private to the VPC (AWS PrivateLink), so the script reaches it through an SSH tunnel on the jump host. Lab passwords are generated locally into `.secrets.json` (mode 600) and never printed; member master passwords stay in Secrets Manager. `teardown` deletes the local secrets and the SSH key.

If CloudShell restarts it gets a new address: run `net` again (it adds the address for SSH) and then `tunnel`.

## What was measured (10 December 2026, eu-west-1, members on 8.4.mysql_aurora.8.4.900, boto3 1.44.22, PyMySQL 2.2.8)

Creation:

| Step | Result |
| --- | --- |
| `create_db_cluster_group` with routing | 0.8 s to return; `available` after 1,383 s |
| VPC endpoints created by the group | 2 interface endpoints, 2 network interfaces each |
| Cluster without instances | Available after 32 s |
| Instance before the cluster joined | `InvalidDBClusterStateFault`: on 8.4.900 instances can be created only in clusters that belong to a group |
| Join | 1 s |
| Two Serverless v2 writers | Available 382 s after the second create call |
| Minimum capacity 0 on a member | `InvalidParameterValue` |
| Delete a group that has members | `InvalidDBClusterGroupState` |
| `describe-db-engine-versions` | Lists 8.4.7, 8.4.8, 8.4.10, 8.4.12; not 8.4.900 |

Routing endpoint (router `version()` 8.4.12; schemas `dbclustergroup_sys` and `dbclustergroup_data_movement`):

| Statement | Result |
| --- | --- |
| Read of a mapped table | Served by the mapped member (`@@aurora_server_id`) |
| `SELECT 1`, `SELECT @@aurora_server_id` | Answered by the router: 1, NULL |
| Unmapped database | 1146 |
| Mapped database missing on the member | Mapping accepted; 1049 at query time |
| Mapping with an unknown alias | 64004 (PyMySQL reported -1532) |
| Join across members | 1235 `Statements across member clusters are not supported` |
| DDL in query routing mode | 1235 |
| Transaction touching a second member | 1235 `Transactions across member clusters are not supported`; `COMMIT` kept the first statement |
| Router user with no member user | Sign-in and `SELECT 1` work; first routed read 1045 `(no matching account on cluster)` |
| Ordinary router user reading `data_mappings` | 1227 |
| Pinned session | Statements pass through to the member; group system tables not reachable (1142) |
| Connection opened with no TLS options in PyMySQL | Accepted (the documentation says error 3159); the session's TLS state could not be read back at the router, so this is unconfirmed |
| Session values seen by a routed statement | `sql_mode` empty, `time_zone` +00:00, `transaction_isolation` REPEATABLE-READ, auto-increment 1/1 |
| 42-character string into `VARCHAR(20)`, 999 into `TINYINT` | Stored truncated / as 127, warning only |

Latency (same SSH tunnel for both paths, 1,000 primary-key reads each):

| Path | p50 | p95 | p99 |
| --- | --- | --- | --- |
| Direct to the member | 0.93 ms | 1.15 ms | 2.24 ms |
| Through the routing endpoint | 3.54 ms | 4.41 ms | 6.87 ms |

Connect plus first read, 15 attempts: median 110 ms direct, 130 ms through the router.

Data moves (one collocation, one database, about 52 MB, writer and reader at about 20 statements a second):

| Measure | m1 to m2, automatic cutover | m2 to m1, `MANUAL_CUTOVER = 1`, writer on `retry.py` |
| --- | --- | --- |
| Phases seen | Initializing 0 s, Seeding 380 s, Cdc 395 s, CutoverFlip/Completed 401 s, cleanup Complete 404 s | Initializing 0 s, Precheck 362 s, Seeding 364 s, Cdc 378 s, cutover statement 408 s, Completed 410 s, cleanup Complete 414 s |
| Rows seeded | 400,000 in 12 s | 412,032 in 14 s |
| Writer | 6,401 acknowledged, 4 errors (63927) | 6,613 succeeded, 0 failed, 2 retries (63927), slowest 0.30 s |
| Reader | 6,261 reads, 4 errors (63927) | not run |
| Acknowledged writes missing on the target | 0 | 0 |
| Binary log on the source | Off before; enabled by the job (warning in `move_info`); `log_bin` 0 afterwards | same warning |
| Second move while one is active | 1221 `Only 1 active data movement job is allowed` | |

## What has not been verified

- Scaleout tables, routing functions, table-level mappings, collocation keys.
- Wave upgrades, group snapshots, point-in-time restore of a group.
- The `ReaderEndpoint` name the API returns, and changing routing endpoint parameters such as `sql_mode`.
- Large or busy collocations, provisioned members, more than two members.
- Whether the routing endpoint really accepted an unencrypted session: the driver was given no TLS options, but `SHOW SESSION STATUS LIKE 'Ssl_version'` returned nothing at the router.
- Every figure is a single run on an idle system.

## Cost

Two Serverless v2 clusters with I/O-Optimized storage at 0.5 to 2 ACU for about an hour and a half, a t4g.nano instance, two interface endpoints, two managed secrets. A few US dollars. `teardown` removes all of it.
