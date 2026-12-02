# S3 GetPart, tested

Sample for the article [S3 GetPart, Tested: Reading Parts Mid-Upload and the Event Payload](https://www.dataa.dev/2026/12/02/s3-getpart-tested-reading-parts-mid-upload-event-payload/).

One script, `lab.py`, run from AWS CloudShell. It needs a boto3 that knows `get_part` (1.44.17 was used).

```bash
pip install -q -U boto3
python3 lab.py run        # about two minutes; removes what it created when it ends
python3 lab.py teardown   # only needed if a run was interrupted
```

What a run does:

1. Creates one private bucket, two SQS queues, one EventBridge rule and one S3 access point, all named `getpart-lab-...`. The bucket sends `s3:MultipartUpload:PartUploaded` and `s3:ObjectCreated:CompleteMultipartUpload` to one queue as S3 Event Notifications, and all its events to EventBridge, where the rule forwards them to the other queue.
2. **A.** Starts a multipart upload and reads part 1 while the upload is open: whole, as a byte range, with two ranges, with a wrong upload ID, and a part that does not exist. Uploads part 3 before part 2, replaces part 1 with different bytes, denies `s3:GetIncompleteUpload` in the bucket policy, then completes the upload with parts 1 and 3 only.
3. **B.** Uploads three consecutive parts, reads one before and after completion, compares it with `GetObject` and `partNumber`, then deletes the object and reads again.
4. **C.** Reads a part, aborts the upload, reads again.
5. **D.** Reads a part of an SSE-KMS upload, tries to start an SSE-C upload, and calls GetPart through an access point.
6. **E.** Uploads six 5 MiB parts two seconds apart, part 2 twice in a row with different bytes, while a second thread reads each part as its `PartUploaded` notification arrives. The reader compares the ETag it gets with the ETag in the event and skips the event when they differ.
7. **F.** Counts the events on both queues, prints one of each for a part, and reports how long they took to reach SQS.
8. Deletes everything it created.

Data is random bytes. The output masks the account ID, the bucket name, request IDs, principals and addresses.

It costs very little to run: under 200 MiB of uploads held for two minutes, a few hundred requests, and one AWS managed KMS key use.

## What has been verified

`examples/run-2026-12-02.txt` is output from eu-west-1 on 2 December 2026, lightly wrapped, with upload IDs shortened. The script was run four times that day while it was being corrected: sections A to D and the two event payloads in the file are from the third run, section E and the event counts from the fourth. The first and third runs gave the same status codes and error messages for A to D.

Not verified: SSE-C (the new bucket refused the SSE-C upload, so GetPart was never reached), DSSE-KMS, a customer managed KMS key, versioned buckets, directory buckets, archive storage classes, `UploadPartCopy`, cross-account readers, uploads started before 29 November 2026, parts larger than 5 MiB, other Regions, and event behaviour under load. Six to fifteen events per run say nothing about ordering or duplicates at volume. There is no CI for this sample because it needs an AWS account.
