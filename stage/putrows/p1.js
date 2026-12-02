(()=>{const G=window.G,P=window.PARTS=[];
const FOLDER='s3-tables-putrows-tested';
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const c=t=>'<code>'+t+'</code>';
const DOC='https://docs.aws.amazon.com/AmazonS3/latest/userguide/';
P.push(G.p('On 29 November 2026 AWS announced '+A('https://aws.amazon.com/about-aws/whats-new/2026/11/amazon-s3-tables-direct-streaming-ingestion/','direct streaming ingestion for Amazon S3 Tables')+'. One API call, '+c('PutRows')+', takes rows as JSON or Avro, checks them against the schema of an Apache Iceberg table, and commits them as Parquet. There is no delivery stream, no connector and no Flink job between the producer and the table.'));
P.push(G.p('The announcement says rows are queryable in about a minute and gives no limits. The documentation has since filled in the limits. What it does not show is what a producer sees when a row is wrong, how long a commit really takes, or what the table looks like after a burst. I tested those in Ireland. A bad row fails the whole request and the error names the row by position. Rows were in a committed snapshot 28 seconds after the request. Eight threads in a CloudShell session wrote 750,000 to 900,000 rows a second without one refusal, and every accepted row was in the table afterwards.'));
P.push(IM(1,'S3 Tables PutRows tested in eu-west-1: validation outcomes, commit timing, request time by batch size and the load test result','Two runs in eu-west-1 on 2 December 2026.'));

P.push(G.h2('Test Setup'));
P.push(G.p('One script runs from AWS CloudShell with boto3 1.44.17. It creates a table bucket, a namespace and an unpartitioned Iceberg table with six columns: three required ('+c('event_id')+' string, '+c('event_time')+' timestamptz, '+c('user_id')+' long) and three optional ('+c('amount')+' decimal(10,2), '+c('event_type')+' string, '+c('note')+' string). It sends newline-delimited JSON with the SDK\'s automatic retries switched off, so every answer from the service is visible. To see what was committed it reads the table\'s Iceberg metadata file through the S3 API and lists the snapshots, so no query engine is involved.'));
P.push(G.mer(G.MF+`
flowchart TD
    A["Producers:<br>PutRows, NDJSON or Avro"] --> B{"Every row matches<br>the table schema?"}
    B -->|No| R["HTTP 400:<br>whole request rejected"]
    B -->|Yes| C["Rows accepted and<br>durably buffered"]
    C --> D["Commit, about every<br>20 to 30 seconds"]
    D --> E["Parquet files and a<br>new Iceberg snapshot"]
    E --> F["Background compaction<br>by S3 Tables"]
    classDef compute fill:#FFF3E0,stroke:#FF9900,stroke-width:2px,color:#232F3E
    classDef store fill:#F0FFF4,stroke:#1D8102,stroke-width:2px,color:#145202
    classDef bad fill:#FEF2F2,stroke:#D13212,stroke-width:2px,color:#991B1B
    class A,B,D compute
    class C,E,F store
    class R bad`));

P.push(G.h2('Request and Response Behaviour'));
P.push(G.p('A successful call returns one field, '+c('acceptedRows')+'. A failed call returns HTTP 400 and accepts nothing. These are the cases I sent, with the answers as returned.'));
P.push(G.table(['Request','Result'],[
['Two valid rows','Accepted, '+c('acceptedRows: 2')],
['Three rows, the second with text in a long column',c('SchemaValidationException')+': Row at index 1 does not match the table schema: a value does not match its column\'s type'],
['A required column left out, or sent as null',c('SchemaValidationException')+': a required column is missing or null'],
['A column the table does not have',c('SchemaValidationException')+': it has a column the table does not define'],
['A column name in another case ('+c('User_Id')+')','The same: it has a column the table does not define'],
['A long sent as the string '+c('"42"'),'Accepted'],
['A decimal(10,2) sent as '+c('14.201'),c('SchemaValidationException')+': a value exceeds the limits of its column\'s type'],
['A timestamptz with no zone',c('SchemaValidationException')+': a value does not match its column\'s type'],
['The rows wrapped in a JSON array, or separated by CRLF',c('BadRequestException')+': the payload is not valid JSON'],
['100,001 rows',c('BadRequestException')+': payload exceeds the maximum of 100000 rows'],
['A payload of 53.8 MiB',c('BadRequestException')+': The request body exceeds the maximum allowed size'],
[c('GetChannel')+' before the first PutRows','404 '+c('NotFoundException')+'. The channel appears with the first write']]));
P.push(IM(2,'AWS CloudShell output: what PutRows returned for valid and invalid requests','CloudShell output of the request tests.'));

P.push(G.h2('Schema Validation Rules'));
P.push(G.ul([
'<strong>One bad row rejects the request.</strong> The two good rows sent with the bad one were not in the table afterwards. This is documented, and it is the opposite of a delivery stream that sets bad records aside and carries on.',
'<strong>The error names the row, not the column.</strong> It gives the position of the first bad row in the payload and a general reason. It does not say which column, and it reports one row at a time.',
'<strong>The error does not repeat the data.</strong> None of the messages contained a value from the row. For personal or clinical data that is the right behaviour: the rejected value does not reach an application log through the exception text.',
'<strong>Matching is exact.</strong> An extra column is an error, and so is a column name that differs only in case. Producers that send a superset of fields have to trim them first.',
'<strong>Types are checked, with a little tolerance.</strong> A whole number in a string is accepted for a long. Extra decimal places and a timestamp without a zone are not.',
'<strong>Rejections are quick.</strong> A schema rejection took 5 to 6 ms, against roughly 55 ms for an accepted request, so the check runs before anything is stored.']));

P.push(G.h2('Commit Interval and Freshness'));
P.push(G.p('Three times I sent 1,000 rows to an idle table and waited for a snapshot that contained them. The snapshot was stamped 28.5, 28.3 and 28.5 seconds after the request was sent. The first commit of the run took 29 seconds too. For a table with a trickle of data, plan on about half a minute from a successful call to queryable rows, which is inside the "about a minute" AWS states.'));
P.push(G.p('Under load the commits came closer together. During the 60-second test the table received snapshots 28, 20 and 18 seconds apart. The documentation says a busy table can commit in as little as 10 seconds.'));
P.push(G.callout('warning','BUFFERED ROW COUNT ACCURACY',c('GetChannel')+' returns '+c('approximateNumberOfBufferedRows')+', and approximate is the right word. Straight after the first two rows were accepted it read 0, while they were still 29 seconds from a commit. At the end of the load test it read 7,060,000 when the table already held every row. Use it as a rough signal for an alarm. To know that rows are committed, read the table.'));

P.push(G.h2('Request Latency by Batch Size'));
P.push(G.table(['Rows in the request','Payload','Request time, three calls'],[
['1','0.1 KiB','219, 57, 62 ms'],
['100','11 KiB','58, 53, 54 ms'],
['1,000','116 KiB','55, 57, 54 ms'],
['10,000','1.2 MiB','57, 62, 59 ms'],
['100,000','11.8 MiB','318, 330, 384 ms']]));
P.push(G.p('Up to about a megabyte the request time is flat at 55 to 60 ms, measured from CloudShell in the same Region, so the cost of a call is the round trip and not the rows. A producer that sends one row per call pays that round trip per row and reaches about 17 rows a second on one connection. The same connection sending 10,000 rows per call reaches about 175,000. Batch before you call.'));

P.push(G.h2('Sustained Load Results'));
P.push(G.p('Eight threads sent the same 10,000-row request as fast as they could for 60 seconds.'));
P.push(G.table(['Measure','First run','Second run'],[
['Requests accepted','6,367','4,576'],
['Rows accepted','63,670,000','45,760,000'],
['Rows per second','908,083','749,011'],
['JSON sent','100.8 MiB/s','83.1 MiB/s'],
['Request time, median','63 ms','63 ms'],
['Request time, 99th percentile','239 ms','1,081 ms'],
['Requests refused','None','None']]));
P.push(G.p('This is the ceiling of a CloudShell session, not of PutRows. At about 100 requests a second and 0.1 GB a second, the test was at a tenth of the documented account limit of 1,000 requests a second and a hundredth of the table limit of 10 GB a second. I never saw a '+c('TooManyRequestsException')+', so I cannot describe throttling from experience. The difference between the two runs is the client\'s, and the slower tail in the second run is a reminder that one figure from one minute is not a benchmark.'));
P.push(IM(3,'AWS CloudShell output: commit timing, request time by batch size, the 60-second load test and the snapshots in the table','CloudShell output of the timing and load tests in the second run.'));

P.push(G.h2('Snapshots and Data Files'));
P.push(G.p('After the second run the table had seven snapshots, all appends: one per commit. Across the whole run PutRows accepted 46,096,306 rows and the latest snapshot reported 46,096,306 records. The first run agreed in the same way at 64,006,306. Nothing was lost and nothing was added.'));
P.push(G.ul([
'<strong>Busy table:</strong> each commit wrote one to three Parquet files of 12 to 50 MiB, holding 7 to 29 million rows. The data was highly repetitive test data, so 5.1 GiB of JSON became 78 MiB of Parquet; real events will not compress like that.',
'<strong>Quiet table:</strong> each batch of 1,000 rows became its own snapshot and its own file of 7.8 KB.']));
P.push(G.p('The quiet case is the one to think about. A table that receives a few rows every half minute collects close to 3,000 small files and 3,000 snapshots a day, by arithmetic from the 28-second interval. S3 Tables maintenance is on by default for a new table, with compaction to a 512 MB target and snapshot expiry after 120 hours, and both are billed. The documentation also sets a 45 MB limit on the table metadata file that PutRows can work with, and says to keep snapshot management on for that reason. I did not wait to watch compaction run.'));

P.push(G.h2('Delivery Semantics'));
P.push(G.p('PutRows is documented as at-least-once and does not deduplicate. I sent the same single-row payload twice and the table grew by two rows. There is no idempotency token in the request. A producer that times out and retries a request that had in fact been accepted writes those rows twice.'));
P.push(G.p('The fix is in the data model: give every row a unique key from the producer, such as an event ID, and deduplicate when reading or in a periodic merge. For a ledger, an audit trail or anything clinical, that key is a requirement and not a nicety.'));

P.push(G.h2('Quotas and Pricing'));
P.push(G.table(['Item','Value','Source'],[
['Request payload','50 MiB','User Guide quotas'],
['Rows per request','100,000','User Guide quotas'],
['Distinct partition values per request','1,000','User Guide quotas'],
['Requests per second','1,000 per account','User Guide quotas'],
['Data throughput','10 GB/s per table','User Guide quotas'],
['PutRows ingestion','$0.01 per GB in Ireland','AWS Price List API'],
['Table storage','$0.0265 per GB-month, first 50 TB, Ireland','AWS Price List API'],
['Object monitoring','$0.025 per 1,000 objects a month','AWS Price List API'],
['Compaction','$0.002 per 1,000 objects and $0.005 per GB processed','AWS Price List API']]));
P.push(G.p('None of the quotas is adjustable. The pricing page says PutRows charges for the uncompressed data inserted and not for the input encoding or the field names, so the billed size is smaller than the JSON you send. The rate did not load on the pricing page when I read it, so the figures are from the AWS Price List API for eu-west-1.'));

P.push(G.h2('Comparison with Amazon Data Firehose'));
P.push(G.p('I did not run a Firehose pipeline for this article. The comparison below is from the Firehose documentation and pricing page beside what I measured for PutRows.'));
P.push(G.table(['Aspect','PutRows','Amazon Data Firehose to Iceberg tables'],[
['What you run','Nothing. One API call from the producer','A stream, its IAM role and the catalog integration'],
['Price for delivery','$0.01 per GB of row data in Ireland','$0.045 per GB in the pricing page example, with no Region named'],
['A record that does not match','The whole request is refused at once, with the row position','Sent to an S3 error bucket; the producer is not told'],
['An extra field','Rejected','Skipped'],
['Updates and deletes','No. Appends only','Yes'],
['Transformation on the way','None','An AWS Lambda function'],
['Throughput','10 GB/s per table','5 MiB/s per stream with Direct PUT in Ireland, more in append-only mode']]));
P.push(G.p('At those two rates PutRows costs 78% less for delivery, which is where the "up to 80%" in the announcement comes from. The bigger change is where errors go. With Firehose a bad record is an operations problem found later in a bucket. With PutRows it is an exception in the producer, now. That is better for data quality and it moves work into every producer.'));

P.push(G.h2('Producer Design Guidance'));
P.push(G.p('Because one bad row blocks its whole batch, a producer needs a plan for it. The error gives the position of the row, which is enough: take that row out, keep it somewhere for inspection, and send the rest again.'));
P.push(G.mer(G.MS+`
sequenceDiagram
    participant P as Producer
    participant T as S3 Tables PutRows
    participant D as Dead-letter store
    P->>T: PutRows, 5,000 rows
    T-->>P: 400, row at index 17
    P->>D: Row 17 and the reason
    P->>T: PutRows, 4,999 rows
    T-->>P: 400, row at index 4320
    P->>D: That row and the reason
    P->>T: PutRows, 4,998 rows
    T-->>P: acceptedRows 4998`));
P.push(G.p('This is the module that did it in the test. It also splits batches at the request quotas and retries throttling and server errors with exponential backoff and full jitter. No retryable error occurred during the test, so that branch has not been exercised against the service.'));
P.push(G.code('python',`MAX_ROWS = 100_000                      # PutRows quota: rows per request
MAX_BYTES = 48 * 1024 * 1024            # kept under the 50 MiB request quota
RETRYABLE = {"TooManyRequestsException", "InternalServerErrorException", "ServiceUnavailableException", "InvalidStateException"}
ROW_INDEX = re.compile(r"Row at index (\\d+)")

# The SDK's own retries are switched off so that this module is the only place that retries.
CLIENT_CONFIG = Config(retries={"max_attempts": 1}, read_timeout=120)


@dataclass
class Result:
    accepted: int = 0
    requests: int = 0
    retries: int = 0
    dead_letters: list = field(default_factory=list)    # (row, reason)


def batches(rows: list[dict]):
    """Splits rows into payloads that respect the row and size quotas."""
    lines, size = [], 0
    for row in rows:
        line = json.dumps(row, separators=(",", ":")).encode()
        if lines and (len(lines) >= MAX_ROWS or size + len(line) + 1 > MAX_BYTES):
            yield lines
            lines, size = [], 0
        lines.append(line)
        size += len(line) + 1
    if lines:
        yield lines


def send(client, table_arn: str, rows: list[dict], max_attempts: int = 6, max_bad_rows: int = 100) -> Result:
    result = Result()
    for lines in batches(rows):
        attempt = 0
        while lines:
            try:
                result.requests += 1
                response = client.put_rows(tableARN=table_arn, payloadFormat="JSON", payload=b"\\n".join(lines))
                result.accepted += response["acceptedRows"]
                break
            except ClientError as error:
                code = error.response["Error"].get("Code", "")
                message = error.response["Error"].get("Message", "")
                found = ROW_INDEX.search(message)
                if code == "SchemaValidationException" and found and len(result.dead_letters) < max_bad_rows:
                    bad = lines.pop(int(found.group(1)))          # set the named row aside and send the rest again
                    result.dead_letters.append((json.loads(bad), message.split(": ", 1)[-1]))
                    continue
                if code in RETRYABLE and attempt < max_attempts - 1:
                    attempt += 1
                    result.retries += 1
                    time.sleep(random.uniform(0, min(20.0, 0.2 * 2 ** attempt)))   # full jitter
                    continue
                raise
    return result`));
P.push(G.p('Against a new table, with two bad rows planted among 5,000, it made three requests in 538 ms, set the two rows aside with their reasons, and 4,998 rows were in the table 29 seconds later. Each bad row costs one extra round trip, so a cap on bad rows per batch stops a broken upstream from turning into thousands of calls.'));
P.push(G.ul([
'<strong>Batch by time and size.</strong> A few hundred milliseconds or a megabyte, whichever comes first, costs nothing in freshness against a 20 to 30 second commit.',
'<strong>Validate before you send where you can.</strong> The service check is the backstop, not the first line.',
'<strong>Carry a unique key in every row.</strong> It is the only defence against duplicates from retries.',
'<strong>Send exactly the table\'s columns.</strong> Extra fields and wrong case are errors.',
'<strong>Pause producers for schema changes.</strong> The documentation says changes are blocked while rows are buffered. I did not test this.',
'<strong>Keep table maintenance on,</strong> and watch object counts on quiet tables.']));

P.push(G.h2('Recommendation'));
P.push(G.p('For append-only events going into a table, such as audit records, telemetry and clickstream, PutRows removes a moving part and reports bad data to the party that produced it. I would use it for new pipelines of that kind now, with the producer module above or its equivalent in front of it. I would keep Firehose or Flink where records need transforming, where updates and deletes flow through, or where producers cannot be changed to send clean rows. This launch is in my '+A('https://www.dataa.dev/2026/11/30/aws-reinvent-2026-adopt-pilot-watch-architect-review/','re:Invent 2026 adopt, pilot and watch list')+' under Pilot, with its limits and its error behaviour as open questions. Both now have an answer.'));

P.push(G.p('<em>A note on testing: I ran the script from AWS CloudShell in eu-west-1 on 2 December 2026 with boto3 1.44.17, twice in full, plus a short run of the producer module. The first run\'s reading of the snapshots was wrong because my script took the last snapshot listed in the metadata file as the latest, and the file does not list them in time order; I corrected the script and the figures here are from the second run, except the first-run column of the load table. The load figures measure one CloudShell session over one minute. I did not test Avro, partitioned tables, throttling, schema changes during writes, a second writer, SSE-KMS, compaction afterwards, a query engine reading the rows, or a Firehose pipeline. The CloudShell screenshots show the saved output printed again afterwards, with the console header cropped. Everything the script created was deleted when it finished.</em>'));
P.push('<!-- wp:html -->\n<div class="callout callout-tip sample-code-link" style="background: #e8f5e9; border-left: 4px solid #4caf50; padding: 16px 20px; margin: 20px 0; border-radius: 4px;"><div style="display: flex; align-items: start;"><span style="font-size: 24px; margin-right: 12px;">💡</span><div><strong style="color: #388e3c; display: block; margin-bottom: 8px;">GET THE CODE</strong><p style="margin: 0; color: #333;">The complete sample for this article is on GitHub: <a href="https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER+'" target="_blank" rel="noopener">nithinmohantk/blog-samples-working-repo/'+FOLDER+'</a>. Clone it with <code>git clone https://github.com/nithinmohantk/blog-samples-working-repo.git</code> and open the <code>'+FOLDER+'</code> folder. Its README says how to run it and what has been verified.</p></div></div></div>\n<!-- /wp:html -->');
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://aws.amazon.com/about-aws/whats-new/2026/11/amazon-s3-tables-direct-streaming-ingestion/','Amazon S3 Tables now support writing rows directly into Apache Iceberg tables','The AWS announcement, 29 November 2026'),
G.ref(DOC+'s3-tables-putrows.html','Directly ingest data into S3 Tables using PutRows','User Guide: overview, file layout and freshness'),
G.ref(DOC+'s3-tables-putrows-setting-up.html','Setting up PutRows','User Guide: permissions, table requirements, considerations and Regions'),
G.ref(DOC+'s3-tables-putrows-json.html','Writing rows in JSON','User Guide: the payload format and how each Iceberg type is written'),
G.ref(DOC+'s3-tables-putrows-monitoring.html','Best practices, monitoring, and troubleshooting PutRows','User Guide: error codes, retries and channel states'),
G.ref(DOC+'s3-tables-regions-quotas.html','S3 Tables Regions, endpoints, and quotas','User Guide: the PutRows quotas'),
G.ref('https://aws.amazon.com/s3/pricing/','Amazon S3 pricing','What PutRows charges for'),
G.ref('https://aws.amazon.com/firehose/pricing/','Amazon Data Firehose pricing','The Iceberg tables example used in the comparison'),
G.ref('https://docs.aws.amazon.com/firehose/latest/dev/apache-iceberg-considerations.html','Firehose considerations and limitations for Iceberg tables','Throughput, schema mismatch handling and supported operations'),
G.ref('https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER,'Sample code for this article','The lab script, the producer module and the recorded output')]));
window.HTML=P.join('\n\n');
})();
