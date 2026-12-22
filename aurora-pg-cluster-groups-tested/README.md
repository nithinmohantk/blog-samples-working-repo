# aurora-pg-cluster-groups-tested

Sample code for the dataa.dev article [Aurora PostgreSQL Database Cluster Groups, Tested: Enrolment Rule, Schema-Level Routing and Session Behaviour](https://www.dataa.dev/2026/12/20/aurora-postgresql-database-cluster-groups-tested-enrolment-schema-routing-sessions/). It follows [`aurora-mysql-cluster-groups-tested`](../aurora-mysql-cluster-groups-tested).

`lab.py` builds a throwaway VPC with a small jump host, a database cluster group with routing and two Aurora PostgreSQL 19.0 member clusters in the **RDS Database Preview Environment** (US East (Ohio), API endpoint `rds-preview.us-east-2.amazonaws.com`), runs the checks and removes everything.

## Cost and safety

- Two `db.r8g.large` writers, two interface VPC endpoints and a `t4g.nano` instance, for as long as the lab is up. Budget well under 1 USD per hour and run `teardown` when you finish.
- Everything is named `pgcg-*` and tagged `purpose=blogtest`. `teardown` ends with a line of zero counts; `count` prints the same line on its own.
- Creating the first cluster in the preview environment makes RDS create the service-linked role `AWSServiceRoleForRDSPreview` in the account. Teardown does not remove it.
- Output goes to `run.txt` with account ids, addresses, resource ids and endpoint ids masked. Lab passwords are generated locally into `.secrets.json` (mode 0600) and deleted by teardown.

## Run it (AWS CloudShell in us-east-2)

```bash
pip install -U boto3 "psycopg[binary]"
python3 lab.py shape        # operations, engine versions, instance classes on the preview endpoint
python3 lab.py net          # VPC, subnets, security group, key pair, jump host
python3 lab.py group        # cluster group with routing (about 15 minutes)
LAB_CLASS=db.r8g.large python3 lab.py members
python3 lab.py tunnel       # SSH tunnel: router and both members on local ports
python3 lab.py explore      # what the routing endpoint exposes
python3 lab.py seed         # tenant_a on member 1, tenant_b on member 2, app_user
python3 lab.py route        # mapping table columns, database-level mappings
python3 lab.py users        # member role for the group admin, appdb split by schema, schema-level mappings
python3 lab.py routed       # routing, transactions, session behaviour, users
python3 lab.py latency
python3 lab.py passthrough && python3 lab.py passcheck
python3 lab.py teardown
```

If the group call fails because the service-linked role does not exist, create one cluster in the preview environment first (the `members` step does this) and run `group` again. If CloudShell restarts, run `net` and `tunnel` again: its public address changes.

## What was verified

One run on 21 and 22 December 2026, Aurora PostgreSQL 19.0 (`aurora_version()` 19.0.2), psycopg 3, boto3 current on that day.

| Check | Result |
| --- | --- |
| Group with routing | `available` after 896 s; two interface VPC endpoints; routing endpoint on port 5432 |
| Enabling routing without the service-linked role | `InvalidParameterValue: Aurora can't enable routing because the service-linked role ... AWSServiceRoleForRDSPreview doesn't exist` |
| Adding a cluster that has an instance | `InvalidDBClusterStateFault: ... the DB cluster has DB instances. Delete the DB instances, add the DB cluster to the DB cluster group, then create the DB instances again.` |
| Timings | cluster without instances 31 s; join about 1 s; db.r8g.large writer 90 s (two together 342 s); instance delete 542 s |
| Routing endpoint without TLS | `FATAL: This Aurora DB Cluster Group requires TLS connections` |
| Database `postgres` at the router | does not exist; hint names `postgres_dbclustergroup` |
| Catalog queries on `postgres_dbclustergroup` | SQLSTATE 0A000, not supported |
| Mapping table | columns for database, schema and table on both sides; unknown alias 42704; duplicate router database 42710; second router name for a mapped database 0A000; a database missing on the member is accepted; `ORDER BY` 0A000 |
| Database-level routing | `tenant_a` served by member 1, `tenant_b` by member 2; three-part name to the other tenant: `cross-database references are not implemented` |
| Schema-level routing in one session | `s1.orders` from member 1, `s2.orders` from member 2; cross-member join 0A000; unqualified table 42P01 until `search_path` is set; a statement with no table and a server-side function 0A000 |
| Transaction touching a second member | second statement 0A000 `transactions across member clusters are not supported`; commit returns; neither row kept |
| Sessions | one backend for six autocommit statements; temporary table, `SET`, advisory lock, `LISTEN`, `WITH HOLD` cursor, server-side prepared statement, pipeline mode all work; defaults `read committed`, `UTC`, `ISO, MDY` |
| `pg_stat_ssl` on the member for a routed session | `ssl = false` |
| Users | router user needs a member user of the same name (`connection is not allowed`, `role "..." does not exist`); the member reports the routed user's own name; reading the mapping table needs `DBCLUSTERGROUP_METADATA_READ_ONLY` or `DBCLUSTERGROUP_METADATA_ADMIN` |
| Latency, 1,000 primary-key reads | direct p50 1.48 ms, p95 1.65, p99 1.84; router p50 2.19 ms, p95 2.43, p99 2.75; connect median 71 ms direct, 124 ms router |
| `enable_direct_passthrough=1` | accepted by `ModifyDBClusterGroup`, shown at once, group stays available; no behaviour difference found in these checks |
| Deleting a group with members, deleting a member cluster | both refused until the cluster is removed from the group |

Not tested: table-level mappings, routing functions, scale-out tables, session pinning, online data movement, `COPY` (the check had a bug in the test code), certificate verification (`verify-full`), IAM authentication, member or router failover.

All rows are synthetic.
