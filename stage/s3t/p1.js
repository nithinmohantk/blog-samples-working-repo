(()=>{const G=window.G,P=window.PARTS=[];
const FOLDER='s3-getpart-tested';
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const A=(u,t)=>'<a href="'+u+'" target="_blank" rel="noopener">'+t+'</a>';
const c=t=>'<code>'+t+'</code>';
const SHORT='https://www.dataa.dev/2026/11/30/amazon-s3-getpart-reading-multipart-upload-parts-in-progress/';
P.push(G.p('On 30 November I wrote '+A(SHORT,'a short note on Amazon S3 GetPart')+', the new API that reads one part of a multipart upload while the upload is still open. That note came from the documentation alone and left questions it could not answer: what a reader sees when a part is uploaded twice, what happens at completion, abort and delete, and what the new part event carries.'));
P.push(G.p('This is the tested follow-up. I ran one script against a new bucket in Ireland. A 5 MiB part was readable in the first request after '+c('UploadPart')+' returned, with a response in about 30 ms. A replaced part is served with its new bytes and new ETag, and the request has no conditional header to pin the version you meant. The event names the upload, the part number, the part size and the part ETag, and it reached a queue 0.4 to 1.2 seconds after the upload call returned.'));
P.push(IM(1,'S3 GetPart tested in eu-west-1: what GetPart returned in each state of a multipart upload, and the fields of the part event','One script in eu-west-1 on 2 December 2026. Status codes and messages are as returned.'));

P.push(G.h2('The test'));
P.push(G.p('The script runs from AWS CloudShell with boto3 1.44.17. It creates a private general purpose bucket with default settings, sends the bucket\'s events to two SQS queues, one through S3 Event Notifications and one through an Amazon EventBridge rule, and then works through five small scenarios with random 5 MiB parts. Every response is printed with its status code and the headers that matter. At the end it deletes everything it made.'));
P.push(G.mer(G.MF+`
flowchart TD
    U["Uploader thread:<br>CreateMultipartUpload, UploadPart"] --> B["S3 bucket,<br>upload in progress"]
    B --> N["S3 Event Notification:<br>PartUploaded"]
    B --> E["EventBridge:<br>Part Created"]
    N --> Q1["SQS queue 1"]
    E --> Q2["SQS queue 2"]
    Q1 --> R["Reader:<br>GetPart, compare ETag"]
    R --> B
    classDef compute fill:#FFF3E0,stroke:#FF9900,stroke-width:2px,color:#232F3E
    classDef store fill:#F0FFF4,stroke:#1D8102,stroke-width:2px,color:#145202
    classDef bus fill:#F3E8FF,stroke:#7C3AED,stroke-width:2px,color:#4C1D95
    class U,R compute
    class B,Q1,Q2 store
    class N,E bus`));

P.push(G.h2('Reads during the upload'));
P.push(G.p('With the upload open and one part in the bucket, these are the requests and what came back.'));
P.push(G.table(['Request','Response'],[
['GetPart, part 1, straight after '+c('UploadPart')+' returned','200 in 33 ms. '+c('x-amz-multipart-upload-status: IN_PROGRESS')+', the same ETag that '+c('UploadPart')+' returned, a '+c('x-amz-checksum-crc64nvme')+' header, and the bytes that were sent.'],
['GetPart, part 1, '+c('Range: bytes=0-1023'),'206 in 28 ms. '+c('Content-Range: bytes 0-1023/5242880')+'. The range is counted inside the part, not inside the future object.'],
['GetPart, part 1, two ranges','400 '+c('InvalidArgument')+': The requested range is not valid.'],
['GetPart, part 2, not uploaded yet','404 '+c('NoSuchPart')+'.'],
['GetPart with an upload ID that does not exist','404 '+c('NoSuchUpload')+'.'],
['GetObject on the key','404 '+c('NoSuchKey')+'. The object does not exist until the upload completes.'],
['GetPart, part 3, uploaded before part 2','200 in 27 ms. Parts are readable in whatever order they arrive.']]));
P.push(G.p('Two details are worth keeping. '+c('NoSuchPart')+' and '+c('NoSuchUpload')+' are different errors, so a reader can tell "not here yet" from "this upload is gone". And the ETag of a part is the same value in three places: the '+c('UploadPart')+' response, the GetPart response and '+c('ListParts')+'.'));

P.push(G.h2('A replaced part'));
P.push(G.p('The API reference warns that a part of an open upload can be overwritten by another '+c('UploadPart')+' with the same part number. I uploaded part 1 a second time with different bytes. The next GetPart returned the new bytes and the new ETag. '+c('ListParts')+' showed one part 1, with the new ETag. The old bytes are no longer reachable.'));
P.push(G.p('The request side gives a reader nothing to guard against this. In boto3 1.44.17 the GetPart operation accepts eight parameters: '+c('Bucket')+', '+c('Key')+', '+c('UploadId')+', '+c('PartNumber')+', '+c('Range')+', '+c('ChecksumMode')+', '+c('ExpectedBucketOwner')+' and '+c('RequestPayer')+'. There is no '+c('IfMatch')+'. You cannot ask for "part 1, but only if it is still the version I was told about". The check has to happen after the response, by comparing the ETag you received with the one you expected.'));
P.push(G.callout('warning','A RANGE READ CAN SPAN TWO VERSIONS','I did not test this case, but it follows from the result above: a reader that fetches one part in several range requests can receive the first ranges from one upload of the part and the later ranges from its replacement. Each response carries the part ETag. Compare it on every range, and start the part again when it changes.'));

P.push(G.h2('Completion, abort and delete'));
P.push(G.table(['State of the upload','GetPart returned'],[
['Completed with parts 1, 2, 3','200, '+c('x-amz-multipart-upload-status: COMPLETED')+', same ETag and bytes as before completion. The upload ID stays valid for reading.'],
['Completed with parts 1 and 3 only','405 '+c('UnsupportedOperation')+': GetPart is not supported for this object because its multipart upload was completed with non-consecutive part numbers. Use GetObject instead.'],
['Aborted','404 '+c('NoSuchUpload')+' on the first request after '+c('AbortMultipartUpload')+' returned.'],
['Completed, then the object deleted','404 '+c('NoSuchUpload')+'.']]));
P.push(G.p('After a normal completion, GetPart with the upload ID and '+c('GetObject')+' with '+c('partNumber')+' returned the same bytes for part 2. The responses differ: '+c('GetObject')+' answers 206 with a '+c('Content-Range')+' inside the whole object, the object ETag and '+c('x-amz-mp-parts-count')+'; GetPart answers 200 with the part ETag and the status header. The '+c('x-amz-checksum-crc64nvme')+' header that every in-progress read carried was absent from the completed reads.'));
P.push(G.p('The non-consecutive case has a consequence for a reader that falls behind. Parts 1 and 3 were both readable while the upload was open. The moment the upload completed without a part 2, both returned 405. On that object '+c('GetObject')+' with '+c('partNumber=2')+' returned the bytes that had been uploaded as part 3, because completion renumbers the parts. A reader that is still working through such an upload when it completes loses GetPart, and the part numbers it holds no longer mean the same thing.'));

P.push(G.h2('Permissions, encryption and access points'));
P.push(G.ul([
'<strong>'+c('s3:GetIncompleteUpload')+' is enforced.</strong> A bucket policy that denies this one action was accepted, and GetPart on the open upload then returned 403 '+c('AccessDenied')+', with the action named in the message. I tested the deny only. I did not test a principal that holds '+c('s3:GetObject')+' without it.',
'<strong>SSE-KMS needs nothing extra.</strong> A part of an upload encrypted with the AWS managed key came back with a plain GetPart call and '+c('x-amz-server-side-encryption: aws:kms')+'. The caller was the account root, so this says nothing about which KMS permissions a narrower role needs.',
'<strong>SSE-C was not reached.</strong> The bucket, created with default settings, refused the SSE-C upload itself with '+c('AccessDenied')+'. The documentation says GetPart does not support SSE-C; I could not confirm it.',
'<strong>Access points are refused, on the read only.</strong> I started an upload and sent a part through an access point, and that worked. GetPart through the same access point returned 400 '+c('InvalidRequest')+': Access points are not supported for this operation. The same part read through the bucket name returned 200.']));
P.push(G.p('The last point matters for an estate that uses access points as its permission boundary. The uploader can stay on its access point. The reader needs a route through the bucket name, and a bucket policy that restricts access to access points has to make room for it.'));

P.push(G.h2('The event payload'));
P.push(G.p('The S3 notification configuration accepted the event name '+c('s3:MultipartUpload:PartUploaded')+'. When I read the S3 User Guide on 2 December, the page of supported event types did not list it, and the EventBridge page listed the field names for the part event without an example. These are the two shapes as they arrived, with identifying values masked and the upload IDs shortened.'));
P.push(G.p('Through S3 Event Notifications:'));
P.push(G.code('json',`{
  "eventVersion": "2.7",
  "eventSource": "aws:s3",
  "awsRegion": "eu-west-1",
  "eventTime": "2026-12-02T12:31:46.807Z",
  "eventName": "MultipartUpload:PartUploaded",
  "userIdentity": { "principalId": "<masked>" },
  "requestParameters": { "sourceIPAddress": "<masked>" },
  "responseElements": { "x-amz-request-id": "<masked>", "x-amz-id-2": "<masked>" },
  "s3": {
    "s3SchemaVersion": "1.0",
    "configurationId": "<masked>",
    "bucket": {
      "name": "amzn-s3-demo-bucket",
      "ownerIdentity": "<masked>",
      "arn": "arn:aws:s3:::amzn-s3-demo-bucket"
    },
    "object": { "key": "demo/completed.bin", "sequencer": "<masked>" }
  },
  "multipartUploadEventData": {
    "uploadId": "X__4s6K4...Zgn9Q--",
    "partNumber": 1,
    "partSize": 5242880,
    "partETag": "66abd0645d10747a9dbc81b6a87edd21"
  }
}`));
P.push(G.p('Through EventBridge:'));
P.push(G.code('json',`{
  "version": "0",
  "id": "5e1a2553-931e-2411-c6d9-c101c1deee41",
  "detail-type": "Object Multipart Upload Part Created",
  "source": "aws.s3",
  "account": "<masked>",
  "time": "2026-12-02T12:31:47Z",
  "region": "eu-west-1",
  "resources": ["arn:aws:s3:::amzn-s3-demo-bucket"],
  "detail": {
    "version": "0",
    "event-version": "1.3",
    "bucket": { "name": "amzn-s3-demo-bucket" },
    "object": { "key": "demo/kms.bin", "sequencer": "<masked>" },
    "multipart-upload-event-data": {
      "upload-id": "n3RWCho1...9hAHg--",
      "part-number": 1,
      "part-size": 5242880,
      "part-etag": "a291d0a416ee4f5901e9a5f13d4fd4f3"
    },
    "request-id": "<masked>",
    "requester": "<masked>",
    "source-ip-address": "<masked>",
    "reason": "UploadPart"
  }
}`));
P.push(G.p('What to take from them:'));
P.push(G.ul([
'<strong>The event is enough to make the call.</strong> Bucket, key, upload ID and part number are all there, so the consumer needs no lookup before GetPart.',
'<strong>The part ETag is in the event.</strong> That is the value to compare with the GetPart response, and it is what makes a replaced part detectable.',
'<strong>The '+c('object')+' block is thin.</strong> It holds the key and a sequencer. There is no object size and no object ETag, because there is no object yet. Code written for '+c('ObjectCreated')+' events that reads '+c('s3.object.size')+' will not find it.',
'<strong>The part data sits in a different place in each shape.</strong> In the S3 notification, '+c('multipartUploadEventData')+' is beside the '+c('s3')+' block, not inside it, with camel-case names. In EventBridge it is '+c('multipart-upload-event-data')+' inside '+c('detail')+', with hyphenated names.',
'<strong>EventBridge also reports the end of an upload.</strong> The run aborted three uploads and completed three. EventBridge delivered three '+c('Object Multipart Upload Aborted')+' events and three '+c('Object Created')+' events. I subscribed the S3 notification queue to the part event and to '+c('s3:ObjectCreated:CompleteMultipartUpload')+' only, so I cannot say whether S3 Event Notifications have an abort event.']));
P.push(G.p('Every '+c('UploadPart')+' produced one event on each path: 16 calls and 16 EventBridge events in the last run, including the part sent through the access point, and no notification arrived twice. Sixteen events show that the wiring works. They say nothing about ordering or duplicates at volume, so design the consumer to tolerate repeats, as with any S3 event.'));

P.push(G.h2('An event-driven reader'));
P.push(G.p('The last scenario puts the pieces together. One thread uploads six 5 MiB parts, two seconds apart, and uploads part 2 twice in a row with different bytes, as a client retry would. A second thread polls the notification queue and reads each announced part.'));
P.push(G.mer(G.MS+`
sequenceDiagram
    participant U as Uploader
    participant S as Amazon S3
    participant R as Reader
    U->>S: UploadPart 2, first attempt
    U->>S: UploadPart 2, again
    S-->>R: PartUploaded, first ETag
    R->>S: GetPart 2
    S-->>R: Bytes with the second ETag
    Note over R: ETag differs from the event: skip
    S-->>R: PartUploaded, second ETag
    R->>S: GetPart 2
    S-->>R: Bytes with the second ETag
    Note over R: ETag matches: process`));
P.push(G.p('This is the function the reader calls for each record, as it ran:'));
P.push(G.code('python',`def read_part_for_event(record: dict):
    """Reads the part that one s3:MultipartUpload:PartUploaded record announces.

    Returns ("ok", etag, bytes, upload status), or ("stale", ...) when the part has been uploaded again since the
    event was sent, or ("gone", ...) when the upload was aborted or the part is not there. A stale event needs no
    retry: the later upload of the same part number sends its own event.
    """
    info = record["multipartUploadEventData"]
    try:
        response = s3.get_part(
            Bucket=record["s3"]["bucket"]["name"],
            Key=unquote_plus(record["s3"]["object"]["key"]),
            UploadId=info["uploadId"],
            PartNumber=info["partNumber"],
        )
    except ClientError as error:
        if error.response["Error"]["Code"] in ("NoSuchUpload", "NoSuchPart"):
            return "gone", None, b"", None
        raise
    etag = response["ETag"].strip('"')
    if etag != info["partETag"].strip('"'):
        response["Body"].close()
        return "stale", etag, b"", None
    status = response["ResponseMetadata"]["HTTPHeaders"].get("x-amz-multipart-upload-status")
    return "ok", etag, response["Body"].read(), status`));
P.push(G.p('Seven events arrived for six parts. The reader processed six and skipped one as stale, the first event for part 2. Every ETag it kept matched '+c('ListParts')+' at the end, and the six pieces it read were byte for byte the object that '+c('CompleteMultipartUpload')+' produced.'));
P.push(G.table(['Measure','Result'],[
['S3 Event Notification, from '+c('UploadPart')+' returning to SQS accepting the message','0.41 to 1.12 s, median 0.76 s (7 events)'],
['EventBridge rule to SQS, same measure','0.45 to 1.22 s, median 0.73 s (15 events)'],
['Reader holds part 1','1.31 s after the upload began'],
['Upload finishes','10.60 s after it began']]));
P.push(G.p('The reader had the first part nine seconds before the upload ended, and in a real pipeline that gap grows with the size of the file. The delay figures compare a clock in CloudShell with a clock in SQS, so read them to a tenth of a second. The two paths were equally quick here.'));

P.push(G.h2('Design consequences'));
P.push(G.ul([
'<strong>Treat the part ETag as the version of the part.</strong> Store it with whatever you derive from the part. Compare it on every read, and compare your stored ETags with '+c('ListParts')+' or the completed object before you commit a result.',
'<strong>Skip stale events, do not retry them.</strong> When the ETag in the response differs from the ETag in the event, a newer event is already on its way.',
'<strong>Handle three endings.</strong> '+c('NoSuchUpload')+' means aborted, or completed and deleted. 405 '+c('UnsupportedOperation')+' means completed with gaps in the part numbers: switch to '+c('GetObject')+' and discard the part numbers you held. Status '+c('COMPLETED')+' means the parts can no longer change.',
'<strong>Subscribe to the end of the upload too.</strong> A reader driven only by part events never learns that the upload was aborted. The EventBridge abort event, or a timeout on the upload ID, closes that gap.',
'<strong>Plan the reader\'s route to the bucket.</strong> Access points do not serve GetPart. Grant '+c('s3:GetIncompleteUpload')+' to the reader role only, and remember that a deny on it switches the feature off for a bucket.',
'<strong>Keep event parsing separate for the two shapes.</strong> The field names differ, and neither is the '+c('ObjectCreated')+' shape.']));
P.push(G.p('In a health data pipeline the same points carry more weight. A part of a half-uploaded study or export is patient data from the moment it lands, readable by any principal with the two permissions, and it disappears without trace for the reader if the upload is aborted. Anything derived from parts should stay provisional until the upload completes and the ETags have been reconciled.'));

P.push(G.h2('Recommendation'));
P.push(G.p('GetPart behaved as the documentation describes in every case I could reach, and the event carries what a consumer needs. I would now build early validation, previews and first-pass indexing on it. For work with side effects, build the ETag check and the three endings first; the function above is a starting point. Two gaps remain before I would call it settled for a regulated workload: the behaviour of the events under real volume, and the KMS permissions a narrow reader role needs. Both are cheap to test in your own account. This launch is in my '+A('https://www.dataa.dev/2026/11/30/aws-reinvent-2026-adopt-pilot-watch-architect-review/','re:Invent 2026 adopt, pilot and watch list')+'.'));

P.push(G.p('<em>A note on testing: I ran the script from AWS CloudShell in eu-west-1 on 2 December 2026 with boto3 1.44.17, as the account root, against a new general purpose bucket with default settings. It ran four times while I corrected how it measured event delay and added the ETag check to the reader. The status codes and messages are from the third run and matched the first; the reader results, event counts and delays are from the fourth. Request times are to the response headers, measured once each. I did not test SSE-C, DSSE-KMS, a customer managed key, a narrow IAM role, versioned or directory buckets, archive storage classes, UploadPartCopy, cross-account access, parts larger than 5 MiB, other Regions, or events at volume. The statements about the documentation are from the pages listed below as I read them that day. Everything the script created was deleted when it finished.</em>'));
P.push('<!-- wp:html -->\n<div class="callout callout-tip sample-code-link" style="background: #e8f5e9; border-left: 4px solid #4caf50; padding: 16px 20px; margin: 20px 0; border-radius: 4px;"><div style="display: flex; align-items: start;"><span style="font-size: 24px; margin-right: 12px;">💡</span><div><strong style="color: #388e3c; display: block; margin-bottom: 8px;">GET THE CODE</strong><p style="margin: 0; color: #333;">The complete sample for this article is on GitHub: <a href="https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER+'" target="_blank" rel="noopener">nithinmohantk/blog-samples-working-repo/'+FOLDER+'</a>. Clone it with <code>git clone https://github.com/nithinmohantk/blog-samples-working-repo.git</code> and open the <code>'+FOLDER+'</code> folder. Its README says how to run it and what has been verified.</p></div></div></div>\n<!-- /wp:html -->');
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://aws.amazon.com/about-aws/whats-new/2026/11/amazon-s3-supports-reading-parts-multipart-uploads/','Amazon S3 now supports reading parts of multipart uploads in progress','The AWS announcement, 29 November 2026'),
G.ref('https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetPart.html','GetPart','API reference: request, response headers and limits'),
G.ref('https://docs.aws.amazon.com/AmazonS3/latest/userguide/download-objects.html','Downloading objects','S3 User Guide: reading parts of a multipart upload'),
G.ref('https://docs.aws.amazon.com/AmazonS3/latest/userguide/ev-events.html','EventBridge event message structure','S3 User Guide: field names for the multipart upload events'),
G.ref('https://docs.aws.amazon.com/AmazonS3/latest/userguide/notification-how-to-event-types-and-destinations.html','Event notification types and destinations','S3 User Guide: the supported event types for S3 Event Notifications'),
G.ref(SHORT,'Amazon S3 GetPart: Reading a Multipart Upload While It Is Still Arriving','The earlier short note, written from the documentation'),
G.ref('https://github.com/nithinmohantk/blog-samples-working-repo/tree/main/'+FOLDER,'Sample code for this article','The lab script and the recorded output')]));
window.HTML=P.join('\n\n');
})();
