(()=>{const G=window.G,P=window.PARTS=[];
const IM=(k,alt,cap)=>'<!-- wp:image {"sizeSlug":"full","linkDestination":"none"} -->\n<figure class="wp-block-image size-full"><img src="IMG'+k+'_URL" alt="'+alt+'"/><figcaption class="wp-element-caption">'+cap+'</figcaption></figure>\n<!-- /wp:image -->';
const NEWS='<a href="https://aws.amazon.com/about-aws/whats-new/2026/11/amazon-s3-supports-reading-parts-multipart-uploads/" target="_blank" rel="noopener">AWS announced on 29 November 2026</a>';
P.push(G.p('A multipart upload to Amazon S3 has always been invisible until it finished. The parts sat in the bucket, you paid for them, and nothing could read them until the last part had arrived and <code>CompleteMultipartUpload</code> had turned them into an object. For a 50 GB video or a long recording, that meant the processing pipeline waited for the whole file before it could begin.'));
P.push(G.p(NEWS+' that this has changed. Each part of a multipart upload can now be read as soon as it arrives, through a new API called <code>GetPart</code>, and a new event tells you when a part is there. This is a short note on what was announced, where it helps, and the limits to know before you design around it.'));
P.push(IM(1,'Amazon S3 GetPart at a glance: what it does, where it works, and what it does not support','GetPart at a glance, from the announcement and the API reference.'));

P.push(G.h2('The announcement'));
P.push(G.ul([
'<strong><code>GetPart</code>.</strong> Reads one part of a multipart upload, identified by the upload ID and the part number, or a byte range inside that part. It works while the upload is in progress and after it completes.',
'<strong><code>s3:MultipartUpload:PartUploaded</code>.</strong> A new event, available through S3 Event Notifications or Amazon EventBridge, raised when a part has been uploaded.',
'<strong>No change to the upload side.</strong> The announcement says <code>GetPart</code> works with existing multipart upload workflows. The uploader keeps doing what it does.',
'<strong>Availability.</strong> General purpose buckets in all AWS Regions, with the latest AWS CLI and SDKs.']));

P.push(G.h2('How it works'));
P.push(G.mer(G.MS+`
sequenceDiagram
    participant U as Uploader
    participant S as Amazon S3
    participant W as Processor
    U->>S: CreateMultipartUpload
    U->>S: UploadPart 1
    S-->>W: PartUploaded event
    W->>S: GetPart, part 1
    S-->>W: Part data, status IN_PROGRESS
    U->>S: UploadPart 2 to n
    U->>S: CompleteMultipartUpload
    Note over S: The object exists and its parts can no longer change`));
P.push(G.p('The command in the S3 User Guide is one line:'));
P.push(G.code('bash','aws s3api get-part --bucket amzn-s3-demo-bucket1 --key folder/my_data --upload-id UploadId --part-number 1 my_downloaded_part'));
P.push(G.p('On the wire it is a <code>GET</code> on the object key with <code>?part&amp;partNumber=1&amp;uploadId=...</code>. A full part comes back with <code>200 OK</code>, a byte range with <code>206 Partial Content</code>. Every response carries a header, <code>x-amz-multipart-upload-status</code>, with one of two values: <code>IN_PROGRESS</code> or <code>COMPLETED</code>. The API reference attaches a sentence to the first value that every reader of parts should know: the part data exists, and can be overwritten by a later <code>UploadPart</code> call with the same part number.'));
P.push(G.p('This is different from <code>GetObject</code> with <code>partNumber</code>, which has existed for years and only reads parts of a finished object.'));

P.push(G.h2('Where it helps'));
P.push(G.p('AWS names media ingest, transcoding, analytics and AI transcription. The common thread is a large file, a slow or long upload, and processing that can work on the file in order. A transcription job can start on the first minutes of a recording while the rest is still on its way. A transcoder can begin with the opening segments. A scanner can reject a bad file after the first part instead of after the last.'));
P.push(G.p('Until now there were two ways to get that behaviour. One was to wait. The other was to stop using multipart upload for this purpose: have the client write each chunk as its own object, process the chunks, and stitch them together afterwards. That works, and it means custom client code, a manifest, cleanup of the chunk objects and a second copy of the data. For many pipelines <code>GetPart</code> removes the need for it.'));
P.push(G.p('It does little for small files, or for formats that cannot be understood until the end of the file has been read.'));

P.push(G.h2('Limits'));
P.push(G.table(['Area','What the documentation says'],[
['Buckets','General purpose buckets only. Not directory buckets, not S3 on Outposts, and not through S3 Access Points.'],
['Which uploads','Only multipart uploads initiated after 29 November 2026, 00:00 UTC.'],
['Part numbering','Not supported once an upload has been completed with non-consecutive part numbers. Use <code>GetObject</code> for those.'],
['Encryption','SSE-S3, SSE-KMS and DSSE-KMS work without extra request headers. SSE-C, customer-provided keys, is not supported.'],
['Archive classes','After completion, parts of objects in S3 Glacier Flexible Retrieval, Glacier Deep Archive or S3 Intelligent-Tiering return <code>InvalidObjectState</code>.'],
['Permissions','<code>s3:GetObject</code>, or <code>s3:GetObjectVersion</code> on versioned uploads, plus <code>s3:GetIncompleteUpload</code> for any upload still in progress.'],
['Ranges','One byte range per request.']]));
P.push(G.p('The Access Points line will catch teams that route all access through access points as their permission boundary. Those callers need another path to the bucket for this API.'));

P.push(G.h2('Design points'));
P.push(G.ul([
'<strong>A part can be replaced.</strong> While the status is <code>IN_PROGRESS</code>, the uploader may send the same part number again, after a retry for example. Record the ETag of each part you process, and compare it with the final part list before you trust the result. Make the processing step safe to run twice.',
'<strong>Parts arrive in any order.</strong> Clients upload parts in parallel, so part 7 may land before part 3. A processor that needs the bytes in sequence has to hold back until the earlier parts are there.',
'<strong>A part boundary is a byte boundary.</strong> It will cut through a record, a frame or a line. The reader has to carry the unfinished tail of one part into the next.',
'<strong>Uploads get aborted.</strong> Then the parts are gone and <code>GetPart</code> returns <code>NoSuchUpload</code>. Anything derived from those parts needs a cleanup path, or must be held as provisional until the upload completes.',
'<strong>Unfinished uploads are now readable data.</strong> Review who holds <code>s3:GetIncompleteUpload</code>, and treat the parts with the same care as the finished object. A half-uploaded file of personal or clinical data is still personal or clinical data. A lifecycle rule that aborts incomplete multipart uploads after a set number of days was always good housekeeping; it now also limits how long partial data stays readable.',
'<strong>The event needs a look before you depend on it.</strong> The pages I read name the event and do not show its payload or say anything about ordering or duplicates. Check what it carries before building on it, and design the consumer to tolerate repeats.']));

P.push(G.h2('Recommendation'));
P.push(G.p('If you run a pipeline where large uploads wait in a queue for their last byte, this is worth a spike now: it is in every Region and the upload side does not change. Start with a read-only use, such as early validation or a first-pass preview, where a replaced or aborted part costs nothing. Move work with side effects onto it only after the retry, abort and ordering cases have tests.'));
P.push(G.p('If your access model is built on S3 Access Points, or your objects use SSE-C, it does not apply to you yet.'));

P.push(G.callout('note','HOW THIS WAS CHECKED','This article is based on reading the AWS announcement, the S3 User Guide page on downloading objects and the <code>GetPart</code> API reference on 30 November 2026. I did not run <code>GetPart</code> against an AWS account. The command shown is copied from the User Guide and was not executed. The announcement says nothing about price, and I have not checked how <code>GetPart</code> requests are billed; the User Guide says in general that <code>GET</code> requests are charged, so confirm on the pricing page before estimating cost. The payload of the new event is not described on the pages I read.'));
P.push(G.h2('References &amp; Further Reading'));
P.push(G.box([
G.ref('https://aws.amazon.com/about-aws/whats-new/2026/11/amazon-s3-supports-reading-parts-multipart-uploads/','Amazon S3 now supports reading parts of multipart uploads in progress','The AWS announcement, 29 November 2026'),
G.ref('https://docs.aws.amazon.com/AmazonS3/latest/userguide/download-objects.html','Downloading objects','S3 User Guide: GetPart, the CLI command and its restrictions'),
G.ref('https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetPart.html','GetPart','API reference: request, response headers, permissions and errors')]));
window.HTML=P.join('\n\n');
})();
