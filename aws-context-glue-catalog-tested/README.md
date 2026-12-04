# AWS Context over an AWS Glue Data Catalog database, tested

Sample for the article **AWS Context over a Glue Catalog, Tested: Graph Contents, MCP Access and Permissions** on [dataa.dev](https://www.dataa.dev/).

`lab.py` creates five small synthetic tables in a new Glue database, connects them to AWS Context three times (with the
caller's credentials, with a role that reads everything, and with a role that cannot read `payments`), and then checks what
the graph holds and what each retrieval call returns. Because the data generator is seeded, the script knows the right
answer to every query it runs.

## What it creates and changes

- An S3 bucket with five Parquet files, a Glue database with five tables (a sixth after `change`)
- Three IAM roles: `-ingest` (Glue assumes it to send metadata), `-data-full` and `-data-limited` (AWS Context assumes them to query)
- Three AWS Context connections scoped to the lab database, and three agent contexts on the built-in Data ontology
- **One account-level setting:** Glue catalog auto-discovery is set to `OPTED_IN` for the Region. The script records the
  previous value and `teardown` puts it back.

## Running it

From AWS CloudShell in a Region where AWS Context is available (N. Virginia, Oregon or Ireland on 4 December 2026):

```
pip install -q -U boto3 pyarrow     # the "context" client needs a recent boto3; I used 1.44.18
python3 lab.py setup                # bucket, tables, roles, auto-discovery, connections, agent contexts
python3 lab.py wait                 # status of each graph, then polls until search answers
python3 lab.py graph                # nodes by type and the edges around each table; repeat later
python3 lab.py test                 # search, traverse, agentic retrieval, ExecuteSql, permissions ("test sql" for SQL only)
python3 lab.py mcp                  # JSON-RPC against the MCP endpoint, signed with SigV4
python3 lab.py change               # add a column and a table in Glue, time until the graph shows them
python3 lab.py teardown             # delete everything, restore auto-discovery, print what remains
```

`connect` is the second half of `setup` (connections and agent contexts) and can be run again after a partial failure.
State is kept in `context-lab-state.json`.

## What was verified

One run in eu-west-1 on 4 December 2026; the output is in `examples/run-2026-12-04.txt`.

- The graph held the database, 5 tables, 23 columns and 10 lineage nodes; it was incomplete at about 10 minutes and whole at about 20
- No table-to-table or join edge at about 10, 20 and 35 minutes
- `ExecuteSql` results equal the generator's ground truth; unquoted lower-case column names are rejected
- Four agentic retrieval questions answered correctly; joins were described by the service as inferred from column names
- The limited role was refused on `payments`, while the same graph still returned that table's column names and descriptions
- MCP: 18 tools over two pages (4 on the first); one agentic retrieval result was 25,148 characters
- A new column and a new table appeared in the graph 21 and 41 seconds after the Glue change (20-second polling)

## What was not verified

Lake Formation permissions and filters, a caller with fewer permissions than the account root user, S3 Tables, Redshift
and document sources, custom ontologies, curation, data dictionary and verified query imports, streaming retrieval, the
row and size limits of `ExecuteSql`, an MCP client library, pricing, and anything at scale.

Things that went wrong and are fixed in the script as it stands: the scope level for a database is `glueDatabase`, not
`database`; the built-in Data ontology has to be passed as an ARN (`arn:aws:context:<region>::ontology/data`), because
the short ID `data` was refused for a Glue connection; the first version of `wait` hung inside a search call, so the run
has no exact time to the first search result.
