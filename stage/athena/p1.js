(()=>{const G=window.G,P=window.PARTS=[];
const FOLDER='athena-duckdb-vs-v3';
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const c=t=>'<code>'+t+'</code>';
P.push(G.p('On 1 December 2026, at re:Invent, AWS put '+A('https://aws.amazon.com/about-aws/whats-new/2026/12/amazon-athena-now-powered-by-duckdb/','Amazon Athena powered by DuckDB')+' into preview. It is a second SQL engine for Athena, beside the Trino-based engine version 3, and the announcement says queries run up to 2x faster and cost up to 50% less on large datasets. You switch a workgroup to it and carry on.'));
P.push(G.p('The announcement does not say what happens to the SQL you already have. So I took 45 statements written the way a team on engine version 3 writes them, ran each on both engines over the same tables, and compared the answers. Then I timed 13 queries on both. Three results stand out. 23 of the 45 statements fail on DuckDB. Five more run on both engines and return a different answer, with no error to warn you. And on 200 million rows, engine version 3 was the faster engine on 11 of the 13 queries.'));
P.push(IM(1,'Athena powered by DuckDB beside engine version 3: of 45 statements 17 gave the same answer, 5 a different answer and 23 failed on DuckDB; engine version 3 was faster on 11 of 13 queries over 200 million rows','One run in eu-west-1 on 2 December 2026: 45 statements and 13 timed queries on both engines.'));

P.push(G.h2('The test'));
P.push(G.p('One script, run from AWS CloudShell in Ireland, creates a private bucket, a Glue database and two workgroups, one per engine. Engine version 3 generates the data, so both engines read exactly the same files: 200 million orders as a Hive table in Parquet partitioned by month, 1 million customers, 20,000 products, and an Iceberg table holding the first three months, 49 million rows. It comes to 3.25 GB on S3. That is small, and I come back to what it means for the speed result.'));
P.push(G.mer(G.MF+`
flowchart TD
    L["lab.py in CloudShell:<br>45 statements, 13 timed queries"] --> V["Workgroup on<br>Athena engine version 3"]
    L --> D["Workgroup on<br>DuckDB, preview"]
    V --> C["Glue Data Catalog:<br>one database, four tables"]
    D --> C
    C --> S["Amazon S3:<br>3.25 GB of Parquet, Hive and Iceberg"]
    style L fill:#FFF3E0,stroke:#FF9900,stroke-width:2px,color:#232F3E
    style V fill:#EBF8FF,stroke:#0073BB,stroke-width:2px,color:#004C74
    style D fill:#F3E8FF,stroke:#7C3AED,stroke-width:2px,color:#4C1D95
    style C fill:#EBF8FF,stroke:#0073BB,stroke-width:2px,color:#004C74
    style S fill:#F0FFF4,stroke:#1D8102,stroke-width:2px,color:#145202`));
P.push(G.p('Choosing the engine is one setting on the workgroup. '+c('list-engine-versions')+' in Ireland returned five names, and the new one is simply '+c('DuckDB')+'. Both workgroups saw the existing Glue tables with no extra setup, which is what the documentation promises.'));
P.push(G.code('bash','python3 lab.py setup      # bucket, Glue database, two workgroups, generated tables\npython3 lab.py compat     # short statements written for engine version 3, tried on both\npython3 lab.py perf       # the timed queries, three runs each on each engine\npython3 lab.py extra      # DuckDB rewrites of the statements that failed, and what a query reports about DPUs\npython3 lab.py teardown   # removes everything setup created'));

P.push(G.h2('SQL that does not carry over'));
P.push(G.table(['Outcome on DuckDB','Statements'],[
['Ran, same answer as engine version 3','17'],
['Ran, different answer','5'],
['Failed','23']]));
P.push(G.p('DuckDB on Athena speaks DuckDB\'s SQL, and the documentation says so plainly. What it means in practice is that the Trino function library most Athena SQL leans on is not there. These are the failures, each with the rewrite I then ran on DuckDB to confirm it returns what engine version 3 returned.'));
P.push(G.table(['Engine version 3','Error on DuckDB','Rewrite that worked'],[
[c('approx_distinct(x)'),'not recognized',c('approx_count_distinct(x)')],
[c('approx_percentile(x, 0.5)'),'not recognized',c('approx_quantile(x, 0.5)')],
[c("date_add('day', 7, d)"),'does not support the supplied arguments',c('d + 7')],
[c("date_format(ts, '%Y-%m')"),'not recognized',c("strftime(ts, '%Y-%m')")],
[c("date_parse(s, '%d/%m/%Y')"),'not recognized',c("strptime(s, '%d/%m/%Y')")],
[c('from_iso8601_timestamp(s)'),'not recognized',c('cast(s AS timestamptz)')],
[c('from_unixtime(n)'),'not recognized',c('to_timestamp(n)')],
[c('to_unixtime(ts)'),'not recognized',c('epoch(ts)')],
[c("json_extract_scalar(j, '$.a')"),'not recognized',c("json_extract_string(j, '$.a')")],
[c('cast(... AS array(integer))'),'syntax error at "array"',c('cast(... AS integer[])')],
[c('regexp_like(s, p)'),'not recognized',c('regexp_matches(s, p)')],
[c('element_at(arr, 2)'),'no function matches',c('arr[2]')],
[c('array_join(arr, sep)'),'not recognized',c('array_to_string(arr, sep)')],
[c('transform(arr, x -> ...)'),'deprecated lambda arrow',c('list_transform(arr, lambda x: ...)')],
[c('filter(arr, x -> ...)'),'deprecated lambda arrow',c('list_filter(arr, lambda x: ...)')],
[c('sequence(1, 10)'),'not recognized',c('range(1, 11)')],
[c('map_agg(k, v)'),'not recognized','none tested']]));
P.push(G.p('None of these is hard. Each is a find-and-replace once you know the pair. The difficulty is volume: these are among the most used functions in Athena SQL, and they sit inside views, dashboards, dbt models and application code. The lambda row deserves a second look. DuckDB rejected the '+c('->')+' arrow with a message that calls it deprecated and asks for '+c('lambda x: ...')+', so even SQL written for DuckDB a year or two ago may need touching.'));

P.push(G.h2('Silent differences'));
P.push(G.p('The failures are the easy part, because a failure is loud. Five statements ran on both engines and came back different.'));
P.push(G.table(['Statement','Engine version 3','DuckDB','Fix on DuckDB'],[
[c('SELECT 7 / 2'),'3','3.5',c('7 // 2')],
[c('try(1 / 0) IS NULL'),'true','false; '+c('1 / 0')+' is '+c('inf'),'guard the divisor'],
[c("format('%,d', 1234567)"),'1,234,567','the text '+c('%,d'),c("format('{:,}', 1234567)")],
[c("date '2026-03-17' + interval '1' month"),'a date, 2026-04-17','a timestamp, 2026-04-17 00:00:00','cast the result to date'],
[c("ts AT TIME ZONE 'Europe/Dublin'"),'keeps the zone name','prints an offset',c('timezone(zone, ts)')]]));
P.push(G.callout('warning','INTEGER DIVISION','On engine version 3, dividing two integers gives an integer. On DuckDB the same '+c('/')+' gives a decimal. Every ratio, bucket and page-number calculation written as '+c('a / b')+' over integer columns changes its result with no error and no warning. In a financial or clinical report that is a wrong number on a page somebody trusts. Search for it before anything else.'));
P.push(G.p('The '+c('try()')+' row has the same character. On engine version 3, '+c('try(1 / 0)')+' is the standard way to turn a division by zero into NULL. DuckDB accepted the statement and returned a value that is not NULL, because there a division by zero is infinity and not an error. Code that relies on NULL to drop bad rows will keep them.'));

P.push(G.h2('Statements with a different shape'));
P.push(G.p('The housekeeping statements differ as well. Scheduled jobs and infrastructure scripts are where these live.'));
P.push(G.table(['Engine version 3','On DuckDB','What worked'],[
[c('SHOW PARTITIONS orders'),'syntax error',c("SELECT * FROM glue_partitions('awsdatacatalog.duck_lab.orders')")],
[c('MSCK REPAIR TABLE orders'),'syntax error',c("CALL glue_repair_table('duck_lab.orders')")],
[c("UNLOAD (SELECT ...) TO 's3://...'"),'syntax error',c("COPY (SELECT ...) TO 's3://.../part.parquet' (FORMAT parquet)")],
[c('SHOW COLUMNS IN `products`'),'syntax error',c('DESCRIBE products')],
[c('"orders_iceberg$snapshots"'),'metadata tables are not supported',c("iceberg_snapshots('duck_lab.orders_iceberg')")],
[c('FOR TIMESTAMP AS OF ...'),'syntax error','none tested']]));
P.push(G.p('One result went the other way. The documentation lists '+c('MERGE INTO')+' as not supported in the preview, and my '+c('MERGE')+' on the Iceberg table was accepted by both engines. It matched no rows, so it changed nothing, and I did not test one that does. I would not build on it.'));
P.push(G.p('What did carry over unchanged: '+c('date_trunc')+', '+c('date_diff')+', '+c('regexp_extract')+', '+c('cardinality')+', '+c('CROSS JOIN UNNEST')+', '+c('WITH ORDINALITY')+', '+c('GROUPING SETS')+', window frames, '+c('try_cast')+', '+c('if()')+', '+c('max_by')+', '+c('count_if')+', the '+c('"$path"')+' column, and array subscripts starting at 1.'));

P.push(G.h2('Speed at 3 GB'));
P.push(G.p('Thirteen queries, three runs each on each engine, median engine time. All thirteen returned identical results on both.'));
P.push(G.table(['Query','Engine version 3','DuckDB','Scanned'],[
['Count one month','0.47 s','0.94 s','metadata only'],
['Full scan, group by month','1.43 s','1.71 s','0.49 GB'],
['Selective filter on customer','1.15 s','1.80 s','1.01 GB'],
['Join to a small dimension','1.91 s','2.07 s','0.86 GB'],
['Join to a 1 million row dimension','2.13 s','1.80 s','0.28 GB'],
['Group by 1 million customers','2.17 s','2.53 s','1.12 GB'],
['Exact distinct count, one month','0.93 s','1.06 s','0.05 GB'],
['Window: top products per month','1.86 s','2.05 s','0.86 GB'],
['Top 100 by amount','1.40 s','2.00 s','0.80 GB'],
['JSON field from a string column','0.63 s','1.11 s','under 10 MB'],
['Three-way join','1.84 s','1.78 s','0.12 GB'],
['Iceberg aggregate, one month','0.78 s','1.14 s','0.01 GB'],
['Lookup of one product','0.33 s','0.70 s','under 10 MB']]));
P.push(G.p('Engine version 3 won 11 of 13, by 0.1 to 0.6 seconds. DuckDB won the two joins that filter the big table first. The statistics show where DuckDB\'s time goes: on the one-product lookup, 391 of its 722 milliseconds were planning, and on a full scan 1,449 of 2,599. At this size the work itself is quick on either engine and the fixed overhead decides the result.'));
P.push(G.p('This does not contradict AWS. The claim is "up to 2x faster on large datasets", with tens of terabytes given as the example, and the documentation says a query is spread across several workers only when one is not enough. 3 GB never gets there. What the test does show is that the claim does not extend downwards: a dashboard firing one-second queries at a few gigabytes should not expect to get faster by switching.'));

P.push(G.h2('Sixty lookups at once'));
P.push(G.p('AWS also names "high-volume and agentic querying" as a use for the DuckDB engine: many small queries. So the script sent 60 single-row lookups to each engine, 20 at a time.'));
P.push(G.table(['','Engine version 3','DuckDB'],[
['All 60 finished in','3.5 s','9.0 s'],
['Median engine time','304 ms','689 ms'],
['Median total time','452 ms','938 ms'],
['Slowest query, total','812 ms','5,989 ms']]));
P.push(G.p('Nothing failed on either. DuckDB took more than twice as long and had one query near six seconds, which looks like capacity being added under the burst. One burst from one client is thin evidence, and a preview is exactly where this kind of behaviour gets tuned. For now, the many-small-queries case is a claim to test on your own workload and not one to assume.'));

P.push(G.h2('Cost'));
P.push(G.p('The two engines are billed in different units. Engine version 3 charges for bytes scanned, $5 per TB on the '+A('https://aws.amazon.com/athena/pricing/','pricing page')+', with a 10 MB minimum per query. DuckDB charges for compute: the pricing examples use $0.35 per DPU-hour, billed per millisecond with a 100 millisecond minimum.'));
P.push(G.p('The first cost can be read from every query. The second cannot. The DuckDB queries reported their time and the bytes they read, and the workgroup showed a range of 0.25 to 124 DPUs, but nothing in the query statistics said how many DPUs a query used, even with boto3 updated to 1.44.17. So I cannot give you the DuckDB cost of this run. What I can give is the break-even: the number of DPUs at which each DuckDB query would cost the same as it did on engine version 3.'));
P.push(G.table(['Query','Engine version 3 cost','DuckDB time','DuckDB is cheaper below'],[
['Selective filter, 1.01 GB scanned','$0.00507','1.80 s','29 DPUs'],
['Group by 1 million customers, 1.12 GB','$0.00559','2.53 s','23 DPUs'],
['Full scan, group by month, 0.49 GB','$0.00247','1.71 s','15 DPUs'],
['Join to a large dimension, 0.28 GB','$0.00142','1.80 s','8 DPUs'],
['Three-way join, 0.12 GB','$0.00062','1.78 s','3.6 DPUs'],
['Iceberg aggregate, 0.01 GB','$0.00007','1.14 s','0.6 DPUs'],
['Lookup of one product','$0.00005','0.70 s','0.7 DPUs']]));
P.push(G.p('The documentation says a query on a single worker uses at most 4 DPUs. If the scan-heavy queries here ran on one worker, DuckDB was several times cheaper for them, and the "up to 50% less" claim is modest. For the small queries it is the reverse: anything above about two-thirds of a DPU costs more than engine version 3\'s 10 MB minimum. The pricing example for a lookup uses 0.25 DPU, which would make it cheaper, but I could not confirm that is what I was given.'));
P.push(G.p('The shape of the bill changes too. Under per-TB pricing, a badly written query costs more because it scans more, and partitioning and columnar formats are how you save. Under DPU pricing, a slow query costs more because it runs longer, whatever it reads. Cost controls built on "bytes scanned per query" limits do not transfer.'));

P.push(G.h2('Preview limits'));
P.push(G.p('From the documentation, and worth checking against your estate before any trial:'));
P.push(G.ul([
'Tables in S3 locations registered with AWS Lake Formation are not supported, and neither are cross-account catalogs or federated catalogs.',
'Partition projection is not supported. Partitions must be registered in the Glue Data Catalog.',
'ORC, Delta Lake, Hudi and bucketed tables cannot be created.',
c('SET')+', '+c('USE')+', prepared statements and multi-statement requests are not supported, and the session time zone is fixed to UTC.',
'Iceberg '+c('OPTIMIZE')+' and '+c('VACUUM')+' are not supported, and views over Iceberg tables are not either.',
'DuckDB reads and writes Iceberg format version 3. Engine version 3 cannot read version 3 tables, and a table cannot be downgraded, so a table both engines use must stay at version 2.']));
P.push(G.p('The Lake Formation line rules out most governed data lakes for now, healthcare ones included, where Lake Formation is usually how column and row access is enforced.'));

P.push(G.h2('Recommendation'));
P.push(G.p('Treat this as a second engine and not as an upgrade. Do not switch an existing workgroup. Create a new one on DuckDB, point it at the same catalog, and move one workload at a time.'));
P.push(G.ul([
'<strong>Run both and compare answers.</strong> The method in this article is the migration method: the same statement on two workgroups, results compared. A statement that fails is a small job. A statement that succeeds with a different answer is the one that hurts, and only a comparison finds it.',
'<strong>Search for integer division and '+c('try()')+' first.</strong> They are the two that change results without an error.',
'<strong>Start with new work.</strong> A team that already prototypes in local DuckDB gets the best of this: the same SQL, run at scale, with nothing to translate.',
'<strong>Test large scans for cost.</strong> If AWS\'s numbers hold anywhere, it is on scan-heavy queries over a lot of data, and the break-even table suggests the saving there could be large. Read the first bill to find the DPUs.',
'<strong>Leave dashboards on small data where they are.</strong> At a few gigabytes, engine version 3 was faster here.']));
P.push(G.p('This launch came out of the CEO keynote; the rest are in my '+A('https://www.dataa.dev/2026/11/30/aws-reinvent-2026-adopt-pilot-watch-architect-review/','re:Invent 2026 adopt, pilot and watch list')+', where this one sits under Pilot. After testing it, that is still where I would put it.'));

P.push(G.p('<em>A note on testing: I ran the script once from AWS CloudShell in eu-west-1 on 2 December 2026, the day after the preview opened. The tables are generated, 3.25 GB in all, and both engines read the same files. Times are the median of three runs and are the engine time each query reported; the burst of lookups ran once. The DPUs billed were not visible in the query statistics, so the DuckDB costs are break-even figures and not what I was charged. I did not test anything larger, the Arrow and ADBC interfaces, the DuckDB extension for Athena, S3 Tables, or a '+c('MERGE')+' that changes rows. The limits listed are from the documentation.</em>'));
P.push('<!-- wp:html -->\n<div class="callout callout-tip sample-code-link" style="background: #e8f5e9; border-left: 4px solid #4caf50; padding: 16px 20px; margin: 20px 0; border-radius: 4px;"><div style="display: flex; align-items: start;"><span style="font-size: 24px; margin-right: 12px;">💡</span><div><strong style="color: #388e3c; display: block; margin-bottom: 8px;">GET THE CODE</strong><p style="margin: 0; color: #333;">The complete sample for this article is on GitHub: <a href="https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER+'" target="_blank" rel="noopener">nithinmohantk/blog-samples-working-repo/'+FOLDER+'</a>. Clone it with <code>git clone https://github.com/nithinmohantk/blog-samples-working-repo.git</code> and open the <code>'+FOLDER+'</code> folder. Its README says how to run it and what has been verified.</p></div></div></div>\n<!-- /wp:html -->');
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://aws.amazon.com/about-aws/whats-new/2026/12/amazon-athena-now-powered-by-duckdb/','Amazon Athena powered by DuckDB, now available in preview','The AWS announcement, 1 December 2026'),
G.ref('https://docs.aws.amazon.com/athena/latest/ug/use-duckdb.html','Amazon Athena powered by DuckDB','User Guide overview: how it works and how to run queries'),
G.ref('https://docs.aws.amazon.com/athena/latest/ug/duckdb-sql-reference.html','DuckDB SQL reference for Athena','Supported and unsupported statements'),
G.ref('https://docs.aws.amazon.com/athena/latest/ug/duckdb-query-execution.html','Query execution','When a query runs on one worker and when on several'),
G.ref('https://docs.aws.amazon.com/athena/latest/ug/duckdb-glue-catalog.html','Work with the AWS Glue Data Catalog','Table types, partitions, Lake Formation and Iceberg versions'),
G.ref('https://aws.amazon.com/athena/pricing/','Amazon Athena pricing','Per TB scanned for engine version 3, per DPU-hour for DuckDB'),
G.ref('https://www.dataa.dev/2026/11/30/aws-reinvent-2026-adopt-pilot-watch-architect-review/','AWS re:Invent 2026: What to Adopt, Pilot and Watch','Where this launch sits among the others'),
G.ref('https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER,'Sample code for this article','The lab script and the recorded output of the run')]));
window.HTML=P.join('\n\n');
})();
