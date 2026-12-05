(()=>{const G=window.G,P=window.PARTS=[];
const FOLDER='horizondb-vs-flexible-server-tested';
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const c=t=>'<code>'+t+'</code>';
const HA='https://learn.microsoft.com/en-us/azure/horizondb/high-availability/';
P.push(G.p('Last week I wrote about <a href="PREV_URL">choosing between Azure HorizonDB and Azure Database for PostgreSQL flexible server</a> after HorizonDB reached general availability at Ignite. That article measured HorizonDB alone. This one puts the two services side by side: the same PostgreSQL version, the same table, the same 100,000 vectors, the same queries, and a client that keeps writing while each service fails over.'));
P.push(G.p('The short version. On vector search the two are the same engine and behave the same, to within a fraction of a millisecond. The difference is in what happens when a node dies: the HorizonDB client lost 9 to 10 seconds of writes, the flexible server client 34 to 37. HorizonDB costs about 56 percent more per vCore than a flexible server with the same memory, and getting a cluster running from the command line takes several steps the documentation does not mention.'));
P.push(IM(1,'Azure HorizonDB compared with Azure Database for PostgreSQL flexible server: vector search results, failover time and price per vCore, measured in Sweden Central','Two databases, one schema, one client, Sweden Central.'));

P.push(G.h2('Test Setup'));
P.push(G.p('Both databases ran in Sweden Central with high availability across zones and two vCores per node. The client was Azure Cloud Shell in West Europe, about 25 ms away, which is why every client-side latency in this article starts at 25 ms. Server-side times come from '+c('EXPLAIN ANALYZE')+' and leave the network out.'));
P.push(G.table(['','Flexible server','HorizonDB'],[
['Configuration','General Purpose D2ds_v5 (2 vCores, 8 GiB) with a zone-redundant standby','One pool, 2 nodes of 2 vCores and 16 GiB, zone-redundant'],
['Engine','PostgreSQL 17.11','PostgreSQL 17.11 (HorizonDB build)'],
['pgvector / pg_diskann','0.8.7 / 0.6.6','0.8.7 / 0.7.6'],
[c('max_connections'),'859','128'],
[c('shared_buffers'),'2 GB','9.4 GB'],
[c('maintenance_work_mem'),'211 MB','128 MB'],
['Time to ready','Under 18 minutes, standby included','Cluster in 10 minutes or less, then the pool in 8 or less'],
['Round trip from the client','24.6 ms median','25.2 ms median']]));
P.push(G.p('The two are not memory-equal: a HorizonDB vCore comes with 8 GiB, a General Purpose flexible server vCore with 4. On a 159 MB table that made no difference to query times, and the cost section compares against the memory-optimized tier where it does matter. The low '+c('max_connections')+' on HorizonDB is worth planning for, because built-in PgBouncer is one of the things the service does not have yet.'));
P.push(G.p('Sign-in on both used Microsoft Entra ID with a short-lived token, so the test involved no database passwords at all.'));

P.push(G.h2('Provisioning from the Command Line'));
P.push(G.p('The portal creates a usable HorizonDB cluster in one form. The command line does not, and the gaps are instructive about how the service is put together.'));
P.push(G.table(['Step','Flexible server','HorizonDB'],[
['Create','One command creates server, storage, standby and sign-in','The cluster command creates no compute, no sign-in method and public access disabled'],
['Compute','Part of create','A separate pool; the command fails until a processor type and a compute generation number are supplied, neither marked as required in its help'],
['Entra sign-in','Flags on create, then one command to add an administrator','No command; two calls to the management API'],
['Endpoint host name','Derived from the server name','Not returned by the API or the CLI; read from the portal overview page'],
['Extension allow list','One parameter update, under two minutes','A parameter group created and applied to the pool, 3 minutes 13 seconds'],
['Failover','A CLI command','The portal only, with the CLI extension I had']]));
P.push(G.p('The Entra part is the one most likely to stop an automated deployment. With the CLI extension current at the time, enabling it took two requests against API version '+c('2026-10-01-preview')+':'));
P.push(G.code('bash',`HID=$(az horizondb cluster show -g "$RG" -n "$CLUSTER" --query id -o tsv)
OID=$(az ad signed-in-user show --query id -o tsv)
TID=$(az account show --query tenantId -o tsv)

az rest --method put \\
  --url "$HID/authentications/microsoftEntra?api-version=2026-10-01-preview" \\
  --body '{"properties":{"state":"Enabled"}}'

az rest --method put \\
  --url "$HID/microsoftEntraAdministrators/$OID?api-version=2026-10-01-preview" \\
  --body "{\\"properties\\":{\\"principalName\\":\\"labadmin\\",\\"principalType\\":\\"User\\",\\"tenantId\\":\\"$TID\\"}}"

# The access token is the password; it is the same token for both services.
export PGPASSWORD=$(az account get-access-token --resource-type oss-rdbms --query accessToken -o tsv)`));
P.push(G.p('Until the administrator exists, the login fails with "password authentication failed", which says nothing about Entra. Two smaller things cost me a failed command each. On the flexible server, '+c('--high-availability ZoneRedundant')+' is no longer accepted and the flag is now '+c('--zonal-resiliency Enabled')+'. On HorizonDB, '+c('CREATE EXTENSION vector')+' still fails with an allow-list error that names "Azure Database for PostgreSQL", as it did a week ago.'));

P.push(G.h2('Vector Search with HNSW'));
P.push(G.p('The table holds 100,000 rows with a 384-dimension embedding and a tenant column with 50 values. The script builds the same HNSW index on both ('+c('m = 16')+', '+c('ef_construction = 64')+'), then runs 200 queries for the 10 nearest neighbours and compares each result with an exact scan.'));
P.push(G.table(['Unfiltered, '+c('hnsw.ef_search'),'Flexible: recall','Flexible: server median','HorizonDB: recall','HorizonDB: server median'],[
['40','0.988','0.73 ms','0.978','0.63 ms'],
['100','0.993','1.10 ms','0.983','1.01 ms'],
['400','0.993','2.15 ms','0.988','1.77 ms']]));
P.push(G.p('Index build took 29.4 seconds on the flexible server and 21.9 on HorizonDB, for a 195 MB index on each. The small recall difference is the two HNSW graphs being built independently, not a property of either service. HorizonDB was 10 to 20 percent faster on the server side in every row, which amounts to a tenth to a third of a millisecond and disappears behind a 25 ms round trip. With one run of each, I read these as "the same".'));
P.push(G.p('Add a tenant filter and both show the behaviour that catches most teams once:'));
P.push(G.table(['One tenant of 50, '+c('ef_search')+' 40','Rows returned (asked for 10)','Recall','Server median'],[
['Flexible, iterative scan off','0.9','0.089','0.75 ms'],
['HorizonDB, iterative scan off','0.9','0.088','0.66 ms'],
['Flexible, '+c('relaxed_order'),'10','0.992','3.09 ms'],
['HorizonDB, '+c('relaxed_order'),'10','0.985','2.60 ms']]));
P.push(G.callout('warning','FILTERED HNSW RETURNS TOO FEW ROWS BY DEFAULT','With a selective filter and iterative scans off, the index returns its nearest candidates and the filter then discards most of them. A query for 10 rows returned fewer than one on average, on both services, with no error. Set hnsw.iterative_scan to relaxed_order (pgvector 0.8 or later) for filtered queries, and test with your real filter selectivity.'));

P.push(G.h2('Vector Search with DiskANN'));
P.push(G.p('Both services ship Microsoft\'s '+c('pg_diskann')+', and here the versions differ. The flexible server had 0.6.6, with two settings. HorizonDB had 0.7.6, with a dozen or more, among them a filter hook and selectivity thresholds for filter-aware search.'));
P.push(G.table(['','Flexible server','HorizonDB'],[
['Index build (178 MB)','21.8 s','33.6 s'],
['Unfiltered, search list 40: recall / server median','1.000 / 0.84 ms','1.000 / 1.00 ms'],
['Unfiltered, search list 400','1.000 / 2.36 ms','1.000 / 2.50 ms'],
['One tenant of 50, search list 40','10 rows, 0.999, 3.32 ms','10 rows, 1.000, 3.43 ms'],
['Plan for the filtered query','Index scan with iterative search','Custom scan (filter-aware DiskANN)']]));
P.push(G.p('DiskANN returned all 10 rows under the tenant filter on both services without any setting changed, because its iterative search is on by default. The newer extension on HorizonDB planned the filtered query differently and produced the same answer in about the same time. A 2 percent filter over 100,000 rows may be too easy to separate the two approaches; I would expect a gap to appear, if it does, at millions of rows and tighter filters, and I did not test that.'));
P.push(G.p('Build times went the other way from HNSW: the flexible server was faster here. Taken together, the two index builds say the services are comparable at this size and nothing more.'));

P.push(G.h2('Failover from the Client'));
P.push(G.p('This is where the architectures differ. A flexible server standby is a second PostgreSQL server kept current by synchronous replication, and failover promotes it. HorizonDB nodes share a zone-redundant log and storage service; the '+A(HA+'concepts-high-availability-failover','documentation')+' says a replica does not receive the log from the primary, so a promoted node has no replay backlog of its own.'));
P.push(G.p('The probe is a loop that commits one small insert every 250 ms, with a 3-second connect timeout and no pooling, and logs how long it went without a successful write.'));
P.push(G.code('python',`while time.time() < end:
    tick = time.time()
    try:
        if conn is None or conn.closed:
            conn = connect(target, timeout=3)
        n += 1
        conn.execute("insert into lab_probe (n) values (%s)", (n,))        # autocommit: one committed write
        if outage_started is not None:
            outages.append(time.time() - last_ok)                          # the gap a client actually saw
            outage_started, failures = None, 0
        last_ok = time.time()
    except Exception as error:
        failures += 1
        outage_started = outage_started or time.time()
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass
        conn = None                                                        # reconnect through the same endpoint
    time.sleep(max(0.0, 0.25 - (time.time() - tick)))`));
P.push(G.p('That is the core of the function in the sample with its logging removed.'));
P.push(G.table(['Run','No successful write for','Failed attempts','Management operation'],[
['Flexible server, forced','37.3 s','81','5 min 13 s'],
['Flexible server, forced','36.7 s','74','5 min 11 s'],
['Flexible server, planned','34.4 s','56','5 min 10 s'],
['HorizonDB','9.9 s','16','More than a minute'],
['HorizonDB','8.7 s','12','Not timed']]));
P.push(G.mer(G.MS+`
sequenceDiagram
    participant C as Client (write every 250 ms)
    participant E as Read-write endpoint
    participant N as New primary
    C->>E: INSERT, committed
    Note over E: Failover starts
    C-xE: Connection dropped (SSL EOF)
    C-xE: Reconnect refused or timed out
    Note over N: Standby promoted, endpoint moved
    C->>E: Reconnect
    E->>N: Routed to the new primary
    N-->>C: INSERT, committed
    Note over C: Gap: 9 to 10 s HorizonDB, 34 to 37 s flexible server
`));
P.push(G.p('On both services the connection string did not change, the client reconnected through the same host name, and no acknowledged write was lost: every row the probe had been told was committed was there afterwards, and the only missing sequence numbers were attempts that had failed. That matches what both sets of documentation promise.'));
P.push(G.p('Three observations from the runs:'));
P.push(G.ul([
'<strong>Planned was not gentler than forced on the flexible server.</strong> The planned failover cost 34.4 seconds of writes against 36.7 and 37.3 for forced. A maintenance window is a 35-second outage for writers either way.',
'<strong>The management operation is not the outage.</strong> The flexible server command took over five minutes to return each time, while the client was writing again after 37 seconds. The HorizonDB '+A(HA+'how-to-perform-failover','failover page')+' makes the same point and tells you to measure from the application. Do that, and do not put the portal\'s duration in a recovery-time report.',
'<strong>HorizonDB offered one kind of failover.</strong> The documentation describes planned and forced operations. The portal dialog I got had a single action, "Fail over to standby node", described as stopping the read-write node immediately.']));
P.push(G.callout('warning','RETRY LOGIC REQUIRED ON BOTH','Neither service hides a failover from the application. For 9 seconds or for 37, every write fails, first with a dropped connection and then with refused or timed-out reconnects. A client without retry and backoff turns that into user-visible errors on either service; the faster failover only shortens the window.'));

P.push(G.h2('Cost'));
P.push(G.p('List prices for Sweden Central in euro, from Microsoft\'s Retail Prices API. HorizonDB is pay-as-you-go only.'));
P.push(G.table(['Meter','Flexible server','HorizonDB'],[
['Compute per vCore-hour','0.0852 General Purpose (4 GiB per vCore); 0.1171 Memory Optimized (8 GiB per vCore)','0.1832 (8 GiB per vCore)'],
['Storage per GB-month','0.1248, provisioned','0.2357, used'],
['Backup per GB-month','0.0939 (locally redundant)','0.1085'],
['The test configuration, compute per hour','0.34 (2 x 2 vCores, General Purpose)','0.73 (2 x 2 vCores)'],
['The same per 730-hour month','About 249','About 535']]));
P.push(G.p('Per vCore with the same memory, HorizonDB is about 56 percent more than the memory-optimized flexible server. Against the General Purpose tier I actually ran, it is a little over twice the price, for twice the memory. Storage is nearly double per gigabyte, though HorizonDB bills what is used and the flexible server bills what is provisioned, so a half-empty disk narrows the gap.'));
P.push(G.p('Two structural points matter more than the rates. A flexible server standby is paid for and does nothing but wait; a HorizonDB second node also serves reads through the read-only endpoint, so the high-availability premium buys read capacity. And HorizonDB scales readers to 15 nodes on the same storage, where the flexible server needs read replicas with their own storage and replication lag. If the workload has read traffic to move, some of that 56 percent comes back.'));
P.push(G.p('The price list also carries HorizonDB meters named "1 vCore Free Tier" and "Storage - Free Tier" at zero. I found no page describing a free tier and did not try to create one.'));

P.push(G.h2('Decision Guidance'));
P.push(G.mer(G.MF+`
flowchart TD
    A["PostgreSQL workload on Azure"] --> B{"Is a 35-second write outage<br>during failover acceptable?"}
    B -->|No| C["HorizonDB:<br>about 10 s in this test"]
    B -->|Yes| D{"Need VNet injection, PgBouncer,<br>or a region HorizonDB lacks?"}
    D -->|Yes| E["Flexible server"]
    D -->|No| F{"Read traffic that a second<br>node could serve?"}
    F -->|Yes| C
    F -->|No| G["Flexible server:<br>lower cost for the same engine"]
    C --> H["Budget 128 connections per 2 vCores<br>and an external pooler"]
    classDef compute fill:#FFF3E0,stroke:#FF9900,stroke-width:2px,color:#232F3E
    classDef db fill:#EBF8FF,stroke:#0073BB,stroke-width:2px,color:#004C74
    classDef store fill:#F0FFF4,stroke:#1D8102,stroke-width:2px,color:#145202
    classDef mesh fill:#F3E8FF,stroke:#7C3AED,stroke-width:2px,color:#4C1D95
    class A,B,D,F compute
    class C,H db
    class E,G store
`));
P.push(G.ul([
'<strong>Vector search is not the deciding factor.</strong> Same pgvector, near-identical results. Choose on availability, read scaling, networking and cost.',
'<strong>Failover time is.</strong> If the recovery-time target for writes is under 30 seconds, the flexible server did not meet it in three attempts and HorizonDB met it twice.',
'<strong>Connections need a plan on HorizonDB.</strong> 128 on a 2-vCore node, and no built-in pooler. Put PgBouncer or an application-side pool in the design from the start.',
'<strong>Automate HorizonDB with the management API in mind.</strong> The CLI did not cover sign-in, endpoints or failover. Expect to call the API directly, and to revisit the scripts as the extension catches up.',
'<strong>Keep the filtered-search setting in the migration checklist.</strong> It is the same trap on both, so it moves with the application.']));

P.push(G.h2('Recommendation'));
P.push(G.p('For a new system where write availability matters and the region list fits, I would now start with HorizonDB: the failover result is a real, repeatable difference, and the second node earns part of its cost by serving reads. For an existing flexible server that meets its recovery target, there is no query-performance reason to move, and the price and tooling say wait. In both cases, measure failover yourself with a writing client before putting a number in a design document; the figure on the portal is not the one your users will see.'));

P.push('<!-- wp:paragraph -->\n<p><em>A note on testing: I ran everything from Azure Cloud Shell in West Europe against two databases in Sweden Central, each with two vCores per node and high availability across zones. The data set is synthetic: 100,000 vectors with 384 dimensions, built from a 16-dimension mixture so that neighbours have structure, and 200 queries from the same distribution. Query results are from one run on each service; failover was run twice on HorizonDB, and on the flexible server twice forced and once planned. Two faults of my own cost a rerun each. The first query run reported perfect recall because the Python driver had prepared the statement while index scans were disabled, and the cached plan was reused. My first vectors had noise in every dimension, which gave HNSW a recall of 0.2 to 0.4 that described the data and not the databases. Both are fixed in the sample. I did not test larger data, concurrency, write throughput, read scaling on the second node, a zone outage (a requested failover is not one), a HorizonDB planned failover, Private Link, restore, or the free tier meters. Prices are list prices from the Retail Prices API and not from an invoice. Host names, subscription and tenant identifiers are left out, and the resource group was deleted afterwards.</em></p>\n<!-- /wp:paragraph -->');
P.push('<!-- wp:html -->\n<div class="callout callout-tip sample-code-link" style="background: #e8f5e9; border-left: 4px solid #4caf50; padding: 16px 20px; margin: 20px 0; border-radius: 4px;"><div style="display: flex; align-items: start;"><span style="font-size: 24px; margin-right: 12px;">💡</span><div><strong style="color: #388e3c; display: block; margin-bottom: 8px;">GET THE CODE</strong><p style="margin: 0; color: #333;">The complete sample for this article is on GitHub: <a href="https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER+'" target="_blank" rel="noopener">nithinmohantk/blog-samples-working-repo/'+FOLDER+'</a>. Clone it with <code>git clone https://github.com/nithinmohantk/blog-samples-working-repo.git</code> and open the <code>'+FOLDER+'</code> folder. Its README says how to run it and what has been verified.</p></div></div></div>\n<!-- /wp:html -->');
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://learn.microsoft.com/en-us/azure/horizondb/overview','What is Azure HorizonDB?','Microsoft Learn: architecture, limits and regions'),
G.ref(HA+'concepts-high-availability-failover','High availability and failover concepts in Azure HorizonDB','Shared log and storage, failover types, client guidance'),
G.ref(HA+'how-to-perform-failover','Perform failover in Azure HorizonDB','Portal steps and the advice to measure from the application'),
G.ref('https://azure.microsoft.com/en-us/products/horizondb','Azure HorizonDB','Product and pricing page'),
G.ref('https://techcommunity.microsoft.com/blog/AzureSQLBlog/whats-new-in-databases-at-microsoft-ignite-2026-ai-ready-data-for-apps-and-agent/4570764','What\'s new in databases at Microsoft Ignite 2026','Microsoft\'s summary of the database announcements'),
G.ref('https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER,'Sample code for this article','The lab script and its recorded output')]));
window.HTML=P.join('\n\n');
})();
