(()=>{const G=window.G,P=window.PARTS=[];
const FOLDER='aws-context-glue-catalog-tested';
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const c=t=>'<code>'+t+'</code>';
const UG='https://docs.aws.amazon.com/context/latest/userguide/';
P.push(G.p('AWS Context became '+A('https://aws.amazon.com/about-aws/whats-new/2026/12/aws-context-is-now-generally-available/','generally available')+' on 1 December 2026 in N. Virginia, Oregon and Ireland. It builds a graph from the metadata of your data sources and gives agents one MCP endpoint to search that graph, ask questions of it and run read-only SQL. The pitch is that an agent stops guessing what your tables mean.'));
P.push(G.p('I pointed it at a small AWS Glue Data Catalog database to see what the graph holds, what it works out for itself, how an agent reaches it over MCP, and whether table permissions are respected. Short version: the catalog arrives in the graph in minutes and stays current within a minute; SQL and question answering returned correct numbers; data access followed the IAM role I gave it. Two things did not match the pitch. Nothing in the graph related one table to another after 35 minutes, so joins were inferred by the answering model at question time. And a role that could not read a table could still see that the table exists, its columns and their descriptions.'));
P.push(IM(1,'AWS Context over an AWS Glue Data Catalog database tested in eu-west-1: graph contents, search, agentic retrieval, ExecuteSql, permissions and the MCP endpoint','One Glue database, five tables, three graphs, eu-west-1.'));

P.push(G.h2('Test Setup'));
P.push(G.p('One script, run from AWS CloudShell in eu-west-1 with boto3 1.44.18 (the client is named '+c('context')+'). It writes five small Parquet tables of synthetic web shop data to S3 and registers them in a new Glue database: '+c('customers')+' (200 rows), '+c('products')+' (40), '+c('orders')+' (1,000), '+c('order_items')+' (2,454) and '+c('payments')+' (482). Some tables and columns carry Glue descriptions and some are left bare. The column that links an order to its customer is named '+c('cust_id')+' in '+c('orders')+' and '+c('customer_id')+' in '+c('customers')+', on purpose. Because the generator is seeded, the script knows the right answer to every question it asks.'));
P.push(G.p('I was signed in as the account root user, which cannot assume roles, so I tested permissions through the connection and not through the caller. Three connections point at the same database, each with its own graph:'));
P.push(G.table(['Connection','Data access role','Purpose'],[
[c('caller'),'None; queries run with the caller\'s credentials','Default behaviour'],
[c('full'),'A role that can read all five tables','Fixed role with full access'],
[c('limited'),'A role with no Glue or S3 access to '+c('payments'),'What a restricted role can query and see']]));

P.push(G.h2('Prerequisites the Console Hides'));
P.push(G.p('Three things stood between an empty account and a first graph when using the API, and each cost me a failed call.'));
P.push(G.p('<strong>Glue auto-discovery is an account setting.</strong> Glue pushes catalog metadata to AWS Context only when auto-discovery is on, and it was off in my account. The '+A(UG+'glue-data-catalog-source.html','user guide')+' describes a console switch. The API behind it is in Glue:'));
P.push(G.code('python',`before = glue.get_catalog_discovery()["Mode"]            # "OPTED_OUT" in my account
glue.put_catalog_discovery(Mode="OPTED_IN")                # account-wide for the Region; reversible`));
P.push(G.p('<strong>The scope selector has its own vocabulary.</strong> A connection to the whole catalog uses one path element, '+c('glueService = GLUE')+'. To limit it to one database I tried the level name '+c('database')+' and was refused; the error lists the accepted levels, and '+c('glueDatabase')+' is the one that works. Scope matters here because auto-discovery is account-wide: without a selector, every database in the catalog is in play.'));
P.push(G.p('<strong>An ontology mapping is mandatory, and the documented ID did not work.</strong> '+c('CreateAgentContext')+' rejects a connection mapping with no ontology. The '+A(UG+'ontology-built-in.html','built-in ontologies page')+' says to refer to the built-in Data ontology by the ID '+c('data')+'. With a Glue connection that returned "Custom ontologies are supported only on Bedrock Knowledge Base connections". '+c('GetOntology')+' for '+c('data')+' returns an ARN with an empty account field, and passing that ARN was accepted:'));
P.push(G.code('python',`made = ctx.create_connection(
    name=f"{name}-limited",
    dataSource={"type": "GLUE_DATA_CATALOG", "location": {"arn": f"arn:aws:glue:{REGION}:{ACCOUNT}:catalog"}},
    scope={"selectors": [{"path": [{"level": "glueService", "id": "GLUE"}, {"level": "glueDatabase", "id": database}]}]},
    ingestionConfig={"roleArn": ingestion_role_arn},          # Glue assumes this role to send metadata
    accessConfig={"iamRole": {"roleArn": limited_role_arn}},  # omit to query with the caller's credentials
    clientToken=str(uuid.uuid4()),
)
graph = ctx.create_agent_context(
    name=f"{name}-limited",
    connectionMappings=[{"connectionId": made["id"],
                         "ontologyMappings": [{"ontologyId": f"arn:aws:context:{REGION}::ontology/data"}]}],
    clientToken=str(uuid.uuid4()),
)`));
P.push(G.p(c('CreateConnection')+' returns '+c('ACTIVE')+' immediately, which the guide notes means the connection exists and not that anything has been ingested. The three graphs were '+c('ACTIVE')+' when I checked six to seven minutes after creating them. Until then, search returns HTTP 409 with "The context graph is being allocated and is not ready yet".'));

P.push(G.h2('Graph Contents'));
P.push(G.p('About ten minutes after creation I listed every node I could reach by search and walked the edges around each table.'));
P.push(G.table(['Node type','Count','Source'],[
['Database (node ID prefix '+c('glueDatabase')+')','1','The Glue database'],
[c('AWS::CONTEXT::TABLE'),'5','Glue tables, with description, database name and table ARN'],
[c('AWS::CONTEXT::COLUMN'),'23','Glue columns, with data type and description'],
[c('AWS::CONTEXT::JOB'),'5','Lineage that Glue generated itself, one per table, named '+c('glue_manual.&lt;database&gt;.&lt;table&gt;')],
[c('AWS::CONTEXT::LINEAGE_DATASET'),'5','The S3 location of each table']]));
P.push(G.p('The edges were '+c('HAS_TABLE')+', '+c('HAS_COLUMN')+', '+c('PRODUCES')+' and '+c('CONSUMES')+'. That is the catalog and its storage lineage, faithfully copied. Every description I had written in Glue was there. The '+c('summary')+' field on each node was empty.'));
P.push(G.p('The first inventory was not complete. One of the three graphs was missing the five columns of '+c('orders')+', and all three had four '+c('HAS_TABLE')+' edges for five tables. Ten minutes later all three were whole. A graph that reports '+c('ACTIVE')+' can still be filling in, and I found no field that says ingestion has finished.'));
P.push(G.mer(G.MF+`
flowchart TD
    A["Glue Data Catalog<br>database, tables, columns"] -->|"auto-discovery pushes metadata<br>with the ingestion role"| B["AWS Context connection<br>scoped to one database"]
    B --> C["Agent Context (graph)<br>Data ontology"]
    C --> D["Nodes: database, table, column,<br>lineage job, lineage dataset"]
    C --> E["MCP endpoint<br>search, traverse, retrieve, SQL"]
    E -->|"ExecuteSql with the data access role<br>or the caller's credentials"| F["Table data in Amazon S3"]
    classDef compute fill:#FFF3E0,stroke:#FF9900,stroke-width:2px,color:#232F3E
    classDef db fill:#EBF8FF,stroke:#0073BB,stroke-width:2px,color:#004C74
    classDef store fill:#F0FFF4,stroke:#1D8102,stroke-width:2px,color:#145202
    classDef mesh fill:#F3E8FF,stroke:#7C3AED,stroke-width:2px,color:#4C1D95
    class A,D db
    class B,C compute
    class E mesh
    class F store
`));

P.push(G.h2('Inferred Relationships'));
P.push(G.p('This is the part I most wanted to see. The '+A(UG+'how-it-works-architecture-flow.html','architecture page')+' describes background enrichment that discovers join paths between tables. I checked at about 10, 20 and 35 minutes after creation, in all three graphs, by walking every edge around every table node. There was no edge between two tables and nothing with a join in it. At 35 minutes I asked the service directly whether a join between orders and customers was defined. It replied that none was, that the orders table had edges only to its columns, its schema and its lineage job, and that the likely key pair rested on column names and types. Entity resolution was enabled by default on each graph.'));
P.push(G.p('The answering model said the same thing in its own words. Asked which tables and columns to join for revenue by product category, it gave the right join and added: "No relationship between the two tables is defined in your context, so I inferred the join key from matching column names." Asked which column links an order to its customer, it found '+c('cust_id')+' by sampling the table and described the match to '+c('customer_id')+' as its own inference from names and sample values, which it had not tested.'));
P.push(G.callout('warning','JOIN PATHS ABSENT AFTER 35 MINUTES','In this test the graph held no relationship between tables. Joins came from the answering model matching column names at question time. That worked for product_id and for cust_id on five tidy tables. I would not assume it on a warehouse where the same name means different things in different schemas. The guide does not say how long join discovery takes or what triggers it, and I did not wait longer than 35 minutes. The API can import a data dictionary and verified queries, which are the obvious place to state relationships; I did not test either.'));

P.push(G.h2('Search and Traversal'));
P.push(G.p(c('SearchAgentContext')+' answered in 0.2 to 0.4 seconds. Semantic search behaved well: "customer email address" returned the '+c('customers')+' table first and the '+c('email')+' column third. Keyword search surprised me. The query '+c('orders')+' returned the lineage job and the S3 dataset for that table and then the '+c('payments')+' table; the '+c('orders')+' table node was not among the three results. On a catalog with thousands of tables, the lineage nodes that Glue adds for every table will compete with the tables themselves in keyword results, and a filter on node type is worth adding to every call.'));
P.push(G.p(c('TraverseAgentContext')+' takes a node ID, a direction and a depth, and returns the nodes reached with the edges on the path. Node IDs are readable and built from the source, for example '+c('glueTable:')+' followed by the URL-encoded table ARN, so an agent that knows a table ARN can go straight to its node.'));

P.push(G.h2('Agentic Retrieval'));
P.push(G.p(c('AgenticRetrieve')+' takes a conversation and returns an answer, the context items it used and citations into them. I asked four questions.'));
P.push(G.table(['Question','Time','Result'],[
['Which tables and columns do I join to get revenue by product category?','14.5 s','Correct join on '+c('product_id')+'; stated that it was inferred. 49 context items, 10 citations'],
['How many orders have the status SHIPPED?','About 13 s','250, which is correct. It ran a count on the table itself'],
['Which column links an order to the customer who placed it?','9.3 s',c('cust_id')+', found by sampling rows; match to '+c('customer_id')+' flagged as inference'],
['Which tables hold personal or payment data?','About 6 s',c('customers')+' and '+c('payments')+', quoting my Glue column descriptions']]));
P.push(G.p('Two things stand out. The service does more than retrieve: for the count it queried the data and returned the number. And the last answer was only as good as the catalog. It identified personal data because a column description said "personal data". The tables I had left without descriptions were reported as having no such markings, which is true of the metadata and says nothing about the data. Column descriptions in Glue are now input to every agent answer, and worth the effort they have rarely received.'));
P.push(G.p('The answers were candid about gaps. When the '+c('orders')+' columns had not been ingested yet, the answer said it had no column details for that table and could not check it.'));

P.push(G.h2('ExecuteSql'));
P.push(G.p(c('ExecuteSql')+' runs one read-only statement on a built-in engine. Tables are referenced by their full Glue table ARN in double quotes, and each one must also be listed in the request. The '+A(UG+'query-tables-with-executesql.html','guide')+' gives the limits: SELECT or WITH only, 1 to 10 tables, 50,000 rows with silent truncation, 5 MiB, 30 seconds, and two concurrent queries per account.'));
P.push(G.code('python',`arn = f"arn:aws:glue:{REGION}:{ACCOUNT}:table/{database}/orders"
got = ctx.execute_sql(
    agentContextId=context_id, connectionId=connection_id,
    query={"sql": {"statement": f'SELECT "status", COUNT(*) AS n FROM "{arn}" GROUP BY "status" ORDER BY "status"',
                   "tables": [{"glueTableArn": arn}]}},
)
rows = [[next(iter(v.values())) for v in r["values"]] for r in got["rows"]]`));
P.push(G.table(['Statement','Time','Result'],[
['Orders by status','0.8 to 1.0 s','275 / 243 / 232 / 250, equal to the generator'],
['Revenue by category, two-table join','0.9 to 1.1 s','Four totals, equal to the generator to the cent'],
['Count of payments','0.8 to 0.9 s','482, correct'],
['Same query with '+c('status')+' unquoted','0.4 s','Rejected: "Column \'STATUS\' not found in any table; did you mean \'status\'"'],
['Table used but not listed in the request','0.4 s','Rejected: object not found'],
[c('DELETE FROM ...'),'0.1 s','Rejected: "Only read-only SELECT or WITH statements are supported"']]));
P.push(G.callout('warning','QUOTED COLUMN NAMES REQUIRED','The engine folds unquoted identifiers to upper case, and Glue column names are lower case. Every column reference needs double quotes, or the query fails with a "did you mean" error. An agent that writes SQL in the usual unquoted style will fail on its first attempt against every Glue table; put this in the tool description or system prompt.'));

P.push(G.h2('Data Access and Metadata Visibility'));
P.push(G.p('Data access did what the '+A(UG+'source-native-permissions.html','documentation')+' says. Through the '+c('limited')+' connection, queries on the four permitted tables worked and both queries that touched '+c('payments')+' were refused with a specific message: "Failed to resolve the Glue table ... is not authorized to perform: glue:GetTable". The session name in that message shows AWS Context assuming the connection\'s role for the query. Through the '+c('caller')+' connection the same queries ran with my own credentials.'));
P.push(G.p('Metadata is a different matter. In the graph built on the limited connection, a search for '+c('card_last4')+' returned the column node with its description, "Last four digits of the payment card", and a search for '+c('payments')+' returned the table\'s lineage nodes. Asked about the payments table, the answering model listed its columns and then reported that its row count failed because of the role.'));
P.push(G.callout('warning','GLUE METADATA NOT FILTERED BY TABLE PERMISSIONS','Anyone who can call the graph can see the names and descriptions of every table and column in the connection scope, whatever the data access role or their own Glue permissions allow. The documentation states this for Glue sources; the test confirms it. If table or column names are themselves sensitive, the controls are the connection scope (which databases are ingested at all) and who may call each graph. Lake Formation column and row filters were not part of this test.'));

P.push(G.h2('MCP Endpoint'));
P.push(G.p('There is one endpoint per Region, '+c('https://context-mcp.eu-west-1.api.aws/mcp')+', speaking Streamable HTTP with SigV4 and the signing name '+c('context-mcp')+'. I called it with plain JSON-RPC so that nothing sat between the test and the wire.'));
P.push(G.code('python',`def rpc(url: str, body: dict) -> tuple[int, dict]:
    data = json.dumps(body).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    request = AWSRequest(method="POST", url=url, data=data, headers=headers)
    SigV4Auth(session.get_credentials().get_frozen_credentials(), "context-mcp", REGION).add_auth(request)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=dict(request.headers), method="POST"), timeout=90) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as error:
        return error.code, {"error": error.read().decode()[:400]}`));
P.push(G.p('The block above is the core of the function in the sample, which also handles an event-stream reply and a session header; the endpoint used neither.'));
P.push(G.table(['Call','Result'],[
['Unsigned request','HTTP 401, JSON-RPC error -32001 "Authentication failed"'],
[c('initialize'),'0.04 s; protocol 2025-03-26; server '+c('ContextMcpGateway')+' 1.0.0; tools capability only; plain JSON, no session ID'],
[c('tools/list')+', first page','4 tools: AcceptCurationProposal, AgenticRetrieve, AgenticRetrieveStream, CreateChangeSet'],
[c('tools/list')+', second page','14 more, including ExecuteSql, SearchAgentContext and TraverseAgentContext'],
[c('tools/call')+' SearchAgentContext','0.22 s; 2,803 characters'],
[c('tools/call')+' AgenticRetrieve','9.5 s; 25,148 characters in one content block']]));
P.push(G.mer(G.MS+`
sequenceDiagram
    participant A as Agent (MCP client)
    participant M as Context MCP endpoint
    participant G as Context graph
    participant D as Glue table data
    A->>M: initialize (SigV4, context-mcp)
    M-->>A: Protocol 2025-03-26, tools
    A->>M: tools/list
    M-->>A: 4 tools and a nextCursor
    A->>M: tools/list with cursor
    M-->>A: 14 more tools
    A->>M: tools/call AgenticRetrieve
    M->>G: Search and traverse
    M->>D: Read-only SQL with the data access role
    M-->>A: Answer, context items, citations
`));
P.push(G.p('Three points for anyone wiring an agent to it. The tool list is paged, and the first page holds two curation tools and no search or SQL, so a client that ignores '+c('nextCursor')+' gets an agent that can accept curation proposals and cannot look anything up. The list includes write tools for curation; if the agent should only read, restrict it with IAM, because the endpoint lists every tool to every caller. And one '+c('AgenticRetrieve')+' result was about 25,000 characters, most of it the context items behind the answer. That is several thousand tokens added to the conversation per question, on top of nine seconds of waiting. For simple lookups, '+c('SearchAgentContext')+' followed by '+c('ExecuteSql')+' is faster and far smaller.'));

P.push(G.h2('Freshness After a Schema Change'));
P.push(G.p('With everything running, I added a column to '+c('customers')+' and created a sixth table in Glue, then polled the graph every 20 seconds. The new column was searchable at the first poll, 21 seconds after the change, and the new table at the second, 41 seconds. No sync was requested. For catalog changes, the push model is as quick as I could measure.'));

P.push(G.h2('Design Guidance'));
P.push(G.ul([
'<strong>Scope every connection.</strong> Auto-discovery is account-wide and a connection without a selector covers the whole catalog. Create one connection per data domain with a '+c('glueDatabase')+' selector, and treat the list of databases in scope as a security decision.',
'<strong>Classify names before you connect.</strong> Table and column names and descriptions are visible to every caller of a graph. Where names reveal something (a table called '+c('hiv_test_results')+', a column called '+c('salary')+'), keep that database out of scope or put it in a separate graph with a short list of callers.',
'<strong>Decide whose permissions run the query.</strong> With no data access role, queries run as the caller, which suits a human analyst. With a role on the connection, every caller of that graph reads with that role, which suits a service agent and needs the role to be as narrow as the agent\'s purpose.',
'<strong>Write the descriptions.</strong> Answers about meaning came straight from Glue descriptions. An undocumented column is an unknown column to the agent.',
'<strong>State the joins yourself.</strong> Until join paths appear in your own graph, supply relationships through the data dictionary or verified queries, and test with a column pair that does not share a name.',
'<strong>Give the agent the SQL rules.</strong> Full table ARN in double quotes, every column in double quotes, tables declared in the request, ten tables at most, 50,000 rows without a warning.',
'<strong>Check ingestion yourself.</strong> '+c('ACTIVE')+' does not mean complete. Compare node counts with the catalog before an agent depends on a new graph.']));

P.push(G.h2('Recommendation'));
P.push(G.p('Use it now for what it demonstrably is: a managed, always-current copy of your Glue catalog that agents can search over MCP, with correct read-only SQL and data access governed by IAM. That alone replaces a fair amount of home-built schema retrieval. Do not yet rely on it to know how your tables relate; in this test that knowledge came from the model reading column names. Before connecting a regulated catalog, settle the metadata question, because names and descriptions are not filtered. I would start with one well-described database, a narrow data access role, and a read-only agent, and measure the token cost of '+c('AgenticRetrieve')+' against plain search plus SQL.'));

P.push('<!-- wp:paragraph -->\n<p><em>A note on testing: I ran one script from AWS CloudShell in eu-west-1 on 4 December 2026 with boto3 1.44.18, signed in as the account root user. Every figure is from a single run on five small tables, so the timings show order of magnitude and nothing about scale. My first attempt to time the first search result failed because the polling call hung, so I can only say the graphs were active when I checked six to seven minutes after creation. I looked for join paths for 35 minutes and no longer. I did not test Lake Formation permissions, column or row filters, a caller with fewer permissions than the root user, S3 Tables, Amazon Redshift or document sources, custom ontologies, curation, data dictionary or verified query imports, the streaming retrieval call, the 50,000-row limit, or an MCP client library. I could not open the pricing page, so the article gives no price for retrieval; the announcement says creating and storing graphs for eligible AWS data services has no additional charge. Glue auto-discovery was off before the test and I turned it off again afterwards. The bucket, Glue database, roles, connections and graphs were deleted. Account ID and bucket name are replaced in everything shown.</em></p>\n<!-- /wp:paragraph -->');
P.push('<!-- wp:html -->\n<div class="callout callout-tip sample-code-link" style="background: #e8f5e9; border-left: 4px solid #4caf50; padding: 16px 20px; margin: 20px 0; border-radius: 4px;"><div style="display: flex; align-items: start;"><span style="font-size: 24px; margin-right: 12px;">💡</span><div><strong style="color: #388e3c; display: block; margin-bottom: 8px;">GET THE CODE</strong><p style="margin: 0; color: #333;">The complete sample for this article is on GitHub: <a href="https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER+'" target="_blank" rel="noopener">nithinmohantk/blog-samples-working-repo/'+FOLDER+'</a>. Clone it with <code>git clone https://github.com/nithinmohantk/blog-samples-working-repo.git</code> and open the <code>'+FOLDER+'</code> folder. Its README says how to run it and what has been verified.</p></div></div></div>\n<!-- /wp:html -->');
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://aws.amazon.com/about-aws/whats-new/2026/12/aws-context-is-now-generally-available/','AWS Context is now generally available','The AWS announcement, 1 December 2026: Regions, what is in preview'),
G.ref(UG+'how-it-works-architecture-flow.html','Architecture layers and end-to-end flow','AWS Context User Guide'),
G.ref(UG+'glue-data-catalog-source.html','AWS Glue tables and S3 tables','Auto-discovery, the ingestion role and the data access role'),
G.ref(UG+'ontology-built-in.html','Built-in ontologies','The Data, Enterprise and Business Process ontologies'),
G.ref(UG+'query-tables-with-executesql.html','Query tables with ExecuteSql','Statement rules and limits'),
G.ref(UG+'source-native-permissions.html','Source-native permissions','What is and is not filtered for each source type'),
G.ref(UG+'mcp-server.html','The AWS Context MCP server','Endpoint, tools and paging'),
G.ref('https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER,'Sample code for this article','The lab script and its recorded output')]));
window.HTML=P.join('\n\n');
})();
