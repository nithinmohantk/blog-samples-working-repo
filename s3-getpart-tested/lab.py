"""Amazon S3 GetPart, tried against a real bucket: reading parts of a multipart upload while it is in progress.

Run from AWS CloudShell with a current boto3:

    pip install -q -U boto3
    python3 lab.py run        # about two minutes; removes what it created when it ends
    python3 lab.py teardown   # only needed if a run was interrupted

It creates one private bucket, two SQS queues, one EventBridge rule and one S3 access point, all named
getpart-lab-..., and deletes them at the end. Data is random bytes. The output masks the account ID,
the bucket name, request IDs, principals and addresses.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import unquote_plus

import boto3
from botocore.exceptions import ClientError

STATE = Path("getpart-lab-state.json")
MIB = 1024 * 1024
session = boto3.session.Session()
REGION = session.region_name
s3 = session.client("s3")
sqs = session.client("sqs")
events = session.client("events")
ACCOUNT = session.client("sts").get_caller_identity()["Account"]
s3control = session.client("s3control")
BUCKET = ""


def state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(values: dict) -> None:
    STATE.write_text(json.dumps({**state(), **values}))


def mask(value):
    """Removes what identifies the account from anything that is printed."""
    hide = ("principal", "owner", "sourceip", "source-ip", "requester", "x-amz-id-2", "request-id", "requestid", "account", "sequencer")
    if isinstance(value, dict):
        return {k: ("<masked>" if any(h in k.lower() for h in hide) else mask(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    if isinstance(value, str):
        return value.replace(ACCOUNT, "111122223333").replace(BUCKET, "amzn-s3-demo-bucket") if BUCKET else value.replace(ACCOUNT, "111122223333")
    return value


def say(*parts) -> None:
    print(mask(" ".join(str(p) for p in parts)), flush=True)


def attempt(label: str, call):
    """Runs one request and prints what came back: the interesting headers, or the error."""
    started = time.perf_counter()
    try:
        response = call()
    except ClientError as error:
        e = error.response
        say(f"{label}: HTTP {e['ResponseMetadata']['HTTPStatusCode']} {e['Error'].get('Code')}: {e['Error'].get('Message', '')[:150]}")
        return None
    except Exception as error:
        say(f"{label}: {type(error).__name__}: {str(error)[:150]}")
        return None
    took = (time.perf_counter() - started) * 1000
    headers = response["ResponseMetadata"]["HTTPHeaders"]
    body = response["Body"].read() if "Body" in response else None
    shown = {k: v for k, v in headers.items() if k in ("x-amz-multipart-upload-status", "etag", "content-length", "content-range", "x-amz-server-side-encryption", "x-amz-mp-parts-count", "x-amz-checksum-crc64nvme", "x-amz-checksum-type")}
    digest = f" sha256 {hashlib.sha256(body).hexdigest()[:12]}" if body is not None else ""
    say(f"{label}: HTTP {response['ResponseMetadata']['HTTPStatusCode']} in {took:.0f} ms {json.dumps(shown)}{digest}")
    response["_body"] = body
    return response


def blob(mib: float) -> bytes:
    return os.urandom(int(mib * MIB))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


UPLOADED: dict = {}     # (upload id, part number, etag) -> when UploadPart returned, epoch ms


def put_part(key: str, upload: str, number: int, data: bytes, **extra) -> str:
    etag = s3.upload_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=number, Body=data, **extra)["ETag"]
    UPLOADED[(upload, number, etag.strip('"'))] = time.time() * 1000
    return etag


def start(key: str, **extra) -> str:
    return s3.create_multipart_upload(Bucket=BUCKET, Key=key, **extra)["UploadId"]


# ---------------------------------------------------------------------------------------------
def run() -> None:
    global BUCKET
    members = sorted(s3.meta.service_model.operation_model("GetPart").input_shape.members)
    say("boto3", boto3.__version__, "| GetPart request parameters:", members)
    say("operations with Part in the name:", sorted(n for n in s3.meta.service_model.operation_names if "Part" in n))

    BUCKET = f"getpart-lab-{uuid.uuid4().hex[:12]}"
    s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
    save({"bucket": BUCKET})
    bucket_arn = f"arn:aws:s3:::{BUCKET}"

    # Two ways to hear about a part: an S3 event notification to SQS, and EventBridge with a rule to SQS.
    queues = {}
    rule = f"getpart-lab-{BUCKET[-12:]}"
    rule_arn = events.put_rule(Name=rule, EventPattern=json.dumps({"source": ["aws.s3"], "detail": {"bucket": {"name": [BUCKET]}}}))["RuleArn"]
    save({"rule": rule})
    for name, service, source in (("direct", "s3.amazonaws.com", bucket_arn), ("eventbridge", "events.amazonaws.com", rule_arn)):
        url = sqs.create_queue(QueueName=f"getpart-lab-{name}-{BUCKET[-12:]}")["QueueUrl"]
        arn = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"]["QueueArn"]
        policy = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": service}, "Action": "sqs:SendMessage", "Resource": arn, "Condition": {"ArnEquals": {"aws:SourceArn": source}}}]}
        sqs.set_queue_attributes(QueueUrl=url, Attributes={"Policy": json.dumps(policy)})
        queues[name] = (url, arn)
        save({"queues": [u for u, _ in queues.values()]})
    events.put_targets(Rule=rule, Targets=[{"Id": "queue", "Arn": queues["eventbridge"][1]}])
    time.sleep(8)    # a new queue policy takes a moment before S3 will accept the queue
    for event_name in ("s3:MultipartUpload:PartUploaded", "s3:MultipartUpload:*"):
        try:
            s3.put_bucket_notification_configuration(Bucket=BUCKET, NotificationConfiguration={
                "QueueConfigurations": [{"QueueArn": queues["direct"][1], "Events": [event_name, "s3:ObjectCreated:CompleteMultipartUpload"]}],
                "EventBridgeConfiguration": {}})
            say(f"notification configuration accepted with event name {event_name}")
            break
        except ClientError as error:
            say(f"notification configuration with {event_name} refused: {error.response['Error']['Code']}: {error.response['Error']['Message'][:140]}")

    say()
    say("## A. One upload, read while it is in progress")
    key = "demo/in-progress.bin"
    upload = start(key)
    first = blob(5)
    etag1 = put_part(key, upload, 1, first)
    say(f"part 1 uploaded: 5 MiB, sha256 {sha(first)}, ETag {etag1}")
    attempt("GetPart 1, straight after UploadPart returned", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
    attempt("GetPart 1, bytes 0-1023", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1, Range="bytes=0-1023"))
    attempt("GetPart 1, two ranges", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1, Range="bytes=0-9,100-109"))
    attempt("GetPart 2, which has not been uploaded", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=2))
    attempt("GetPart 1 with a made-up upload ID", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId="not-a-real-upload-id", PartNumber=1))
    attempt("GetObject on the key, upload still open", lambda: s3.get_object(Bucket=BUCKET, Key=key))
    third = blob(5)
    put_part(key, upload, 3, third)
    attempt(f"GetPart 3, uploaded before part 2 exists (sha256 {sha(third)})", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=3))

    replacement = blob(5)
    etag1b = put_part(key, upload, 1, replacement)
    say(f"part 1 uploaded again with different bytes: sha256 {sha(replacement)}, ETag {etag1b}")
    attempt("GetPart 1 after the replacement", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
    if "IfMatch" in members:
        attempt("GetPart 1 with If-Match set to the first ETag", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1, IfMatch=etag1))
        attempt("GetPart 1 with If-Match set to the current ETag", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1, IfMatch=etag1b))
    else:
        say("GetPart has no If-Match parameter in this SDK")
    listed = s3.list_parts(Bucket=BUCKET, Key=key, UploadId=upload)["Parts"]
    say("ListParts:", [(p["PartNumber"], p["ETag"], p["Size"]) for p in listed])

    # Does the separate permission exist, and does it only matter while the upload is open?
    deny = {"Version": "2012-10-17", "Statement": [{"Effect": "Deny", "Principal": "*", "Action": "s3:GetIncompleteUpload", "Resource": f"{bucket_arn}/*"}]}
    try:
        s3.put_bucket_policy(Bucket=BUCKET, Policy=json.dumps(deny))
        time.sleep(6)
        attempt("GetPart 1, in progress, with s3:GetIncompleteUpload denied by bucket policy", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
        deny_set = True
    except ClientError as error:
        say("bucket policy naming s3:GetIncompleteUpload refused:", error.response["Error"]["Code"], error.response["Error"]["Message"][:120])
        deny_set = False

    s3.complete_multipart_upload(Bucket=BUCKET, Key=key, UploadId=upload, MultipartUpload={"Parts": [{"PartNumber": p["PartNumber"], "ETag": p["ETag"]} for p in listed]})
    say("completed with parts 1 and 3 only, so the part numbers are not consecutive")
    if deny_set:
        attempt("GetPart 1, completed, policy still denying s3:GetIncompleteUpload", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
        s3.delete_bucket_policy(Bucket=BUCKET)
        time.sleep(6)
    attempt("GetPart 1 after completion with non-consecutive numbers", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
    attempt("GetPart 3 after completion with non-consecutive numbers", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=3))
    attempt("GetObject with partNumber=2 on that object", lambda: s3.get_object(Bucket=BUCKET, Key=key, PartNumber=2))

    say()
    say("## B. Consecutive parts, completed, then deleted")
    key = "demo/completed.bin"
    upload = start(key)
    datas = [blob(5), blob(5), blob(1)]
    parts = [{"PartNumber": i + 1, "ETag": put_part(key, upload, i + 1, d)} for i, d in enumerate(datas)]
    attempt(f"GetPart 2 before completion (sha256 {sha(datas[1])})", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=2))
    s3.complete_multipart_upload(Bucket=BUCKET, Key=key, UploadId=upload, MultipartUpload={"Parts": parts})
    attempt("GetPart 2 after completion", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=2))
    attempt("GetPart 3 after completion, the 1 MiB last part", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=3))
    attempt("GetObject with partNumber=2, for comparison", lambda: s3.get_object(Bucket=BUCKET, Key=key, PartNumber=2))
    attempt("UploadPart 2 again after completion", lambda: s3.upload_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=2, Body=b"x"))
    s3.delete_object(Bucket=BUCKET, Key=key)
    attempt("GetPart 2 after the object was deleted", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=2))

    say()
    say("## C. An upload that is aborted")
    key = "demo/aborted.bin"
    upload = start(key)
    put_part(key, upload, 1, blob(5))
    attempt("GetPart 1 before the abort", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
    s3.abort_multipart_upload(Bucket=BUCKET, Key=key, UploadId=upload)
    attempt("GetPart 1 straight after the abort", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))

    say()
    say("## D. Encryption and access points")
    key = "demo/kms.bin"
    upload = start(key, ServerSideEncryption="aws:kms")
    put_part(key, upload, 1, blob(5))
    attempt("GetPart on an SSE-KMS upload (AWS managed key), no extra headers", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
    s3.abort_multipart_upload(Bucket=BUCKET, Key=key, UploadId=upload)
    customer_key = os.urandom(32)     # a throwaway key that exists only for this run
    ssec = {"SSECustomerAlgorithm": "AES256", "SSECustomerKey": customer_key}
    key = "demo/sse-c.bin"
    try:
        upload = start(key, **ssec)
        put_part(key, upload, 1, blob(5), **ssec)
        attempt("GetPart on an SSE-C upload, no key sent", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
        if "SSECustomerKey" in members:
            attempt("GetPart on an SSE-C upload, key sent", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1, **ssec))
        else:
            say("GetPart has no SSE-C parameters in this SDK")
        s3.abort_multipart_upload(Bucket=BUCKET, Key=key, UploadId=upload)
    except ClientError as error:
        say("SSE-C upload could not be started:", error.response["Error"]["Code"], error.response["Error"]["Message"][:120])
    point = f"getpart-lab-{BUCKET[-12:]}"
    try:
        s3control.create_access_point(AccountId=ACCOUNT, Name=point, Bucket=BUCKET)
        save({"access_point": point})
        point_arn = f"arn:aws:s3:{REGION}:{ACCOUNT}:accesspoint/{point}"
        time.sleep(5)
        key = "demo/access-point.bin"
        upload = s3.create_multipart_upload(Bucket=point_arn, Key=key)["UploadId"]
        s3.upload_part(Bucket=point_arn, Key=key, UploadId=upload, PartNumber=1, Body=blob(5))
        attempt("GetPart through an access point", lambda: s3.get_part(Bucket=point_arn, Key=key, UploadId=upload, PartNumber=1))
        attempt("the same part through the bucket name", lambda: s3.get_part(Bucket=BUCKET, Key=key, UploadId=upload, PartNumber=1))
        s3.abort_multipart_upload(Bucket=BUCKET, Key=key, UploadId=upload)
    except ClientError as error:
        say("access point test stopped:", error.response["Error"]["Code"], error.response["Error"]["Message"][:120])

    say()
    say("## E. A reader that follows an upload by its events")
    drained = drain(queues, seconds=20)      # everything from A to D
    key = "demo/stream.bin"
    upload = start(key)
    pieces = [blob(5) for _ in range(6)]
    began = time.time()
    finished = {}

    def uploader() -> None:
        for number, data in enumerate(pieces, start=1):
            if number == 2:
                put_part(key, upload, number, blob(5))      # a first attempt at part 2, replaced at once, as a retry would
            put_part(key, upload, number, data)
            finished[number] = time.time() - began
            time.sleep(2)

    thread = threading.Thread(target=uploader)
    thread.start()
    got: dict = {}
    seen_events = 0
    queue_delays: list = []
    outcomes: dict = {}
    deadline = time.time() + 60
    while len(got) < len(pieces) and time.time() < deadline:
        for message in sqs.receive_message(QueueUrl=queues["direct"][0], MaxNumberOfMessages=10, WaitTimeSeconds=1, AttributeNames=["SentTimestamp"]).get("Messages", []):
            sqs.delete_message(QueueUrl=queues["direct"][0], ReceiptHandle=message["ReceiptHandle"])
            for record in json.loads(message["Body"]).get("Records", []):
                found = find_part(record)
                if record.get("eventName", "").endswith("PartUploaded") and found and found[0] == upload:
                    seen_events += 1
                    number = found[1]
                    if found in UPLOADED:
                        queue_delays.append(float(message["Attributes"]["SentTimestamp"]) - UPLOADED[found])
                    outcome, etag, body, _ = read_part_for_event(record)
                    outcomes[outcome] = outcomes.get(outcome, 0) + 1
                    if outcome == "ok":
                        got[number] = (f'"{etag}"', sha(body), time.time() - began)
    thread.join()
    for number in sorted(got):
        say(f"part {number}: upload returned at {finished[number]:.2f} s, read by the event-driven reader at {got[number][2]:.2f} s, content matches: {got[number][1] == sha(pieces[number - 1])}")
    if queue_delays:
        queue_delays.sort()
        say(f"S3 event notification, time from UploadPart returning here to SQS accepting the message (two clocks, so read it to the nearest tenth of a second): fastest {queue_delays[0]:.0f} ms, median {queue_delays[len(queue_delays) // 2]:.0f} ms, slowest {queue_delays[-1]:.0f} ms, {len(queue_delays)} events")
    listed = s3.list_parts(Bucket=BUCKET, Key=key, UploadId=upload)["Parts"]
    say(f"{seen_events} PartUploaded events for {len(pieces)} parts, part 2 having been uploaded twice; what the reader did with them: {outcomes}; every ETag the reader saw equals ListParts at the end: {all(got.get(p['PartNumber'], ('',))[0] == p['ETag'] for p in listed)}")
    s3.complete_multipart_upload(Bucket=BUCKET, Key=key, UploadId=upload, MultipartUpload={"Parts": [{"PartNumber": p["PartNumber"], "ETag": p["ETag"]} for p in listed]})
    whole = s3.get_object(Bucket=BUCKET, Key=key)["Body"].read()
    say(f"upload finished at {max(finished.values()):.2f} s; the reader had part 1 at {got.get(1, ('', '', -1))[2]:.2f} s; completed object equals the six pieces: {whole == b''.join(pieces)}")

    say()
    say("## F. The events")
    later = drain(queues, seconds=25)
    for name in queues:
        drained[name].extend(later[name])
    report_events(drained)


def read_part_for_event(record: dict):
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
    return "ok", etag, response["Body"].read(), status


def find_part(record: dict):
    """Looks for an upload ID and a part number anywhere in an event record, whatever they are called."""
    flat = {}

    def walk(value, path=""):
        if isinstance(value, dict):
            for k, v in value.items():
                walk(v, f"{path}.{k}" if path else k)
        elif not isinstance(value, list):
            flat[path.lower()] = value

    walk(record)
    upload = next((v for k, v in flat.items() if k.replace("-", "").replace("_", "").endswith("uploadid")), None)
    number = next((v for k, v in flat.items() if k.replace("-", "").replace("_", "").endswith("partnumber")), None)
    etag = next((v for k, v in flat.items() if k.replace("-", "").replace("_", "").endswith("partetag")), "")
    return (upload, int(number), str(etag).strip('"')) if upload and number is not None else None


def drain(queues: dict, seconds: int) -> dict:
    out = {name: [] for name in queues}
    deadline = time.time() + seconds
    while time.time() < deadline:
        for name, (url, _) in queues.items():
            for message in sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10, WaitTimeSeconds=2, AttributeNames=["SentTimestamp"]).get("Messages", []):
                sqs.delete_message(QueueUrl=url, ReceiptHandle=message["ReceiptHandle"])
                # SentTimestamp is when SQS accepted the message, so the figure does not depend on when this script got round to reading it
                out[name].append((float(message["Attributes"]["SentTimestamp"]), json.loads(message["Body"])))
    return out


def report_events(drained: dict) -> None:
    direct = [(at, r) for at, body in drained["direct"] for r in body.get("Records", [])]
    bridge = [(at, body) for at, body in drained["eventbridge"]]
    names: dict = {}
    for _, r in direct:
        names[r.get("eventName")] = names.get(r.get("eventName"), 0) + 1
    say(f"S3 event notifications received in sections A to D and after E: {names}")
    types: dict = {}
    for _, e in bridge:
        types[e.get("detail-type")] = types.get(e.get("detail-type"), 0) + 1
    say(f"EventBridge events received for the whole run: {types}")
    say(f"UploadPart calls made through the bucket name: {len(UPLOADED)}")
    part_direct = [r for _, r in direct if str(r.get("eventName", "")).endswith("PartUploaded")]
    part_bridge = [e for _, e in bridge if "part" in str(e.get("detail-type", "")).lower()]
    if part_direct:
        say("one S3 event notification record for a part, masked:")
        say(json.dumps(mask(part_direct[0]), indent=1))
    if part_bridge:
        say("one EventBridge event for a part, masked:")
        say(json.dumps(mask(part_bridge[0]), indent=1))
        delays = []
        for at, e in bridge:
            found = find_part(e)
            if found and "part" in str(e.get("detail-type", "")).lower():
                sent = UPLOADED.get(found)
                if sent:
                    delays.append(at - sent)
        if delays:
            delays.sort()
            say(f"EventBridge, time from UploadPart returning here to SQS accepting the message (two clocks, so read it to the nearest tenth of a second): fastest {delays[0]:.0f} ms, median {delays[len(delays) // 2]:.0f} ms, slowest {delays[-1]:.0f} ms, {len(delays)} events matched to a part by ETag")
    keys = [find_part(r) for r in part_direct]
    say(f"duplicate deliveries among the S3 notifications (same upload, part and ETag seen twice): {len(keys) - len(set(keys))}")


def teardown() -> None:
    st = state()
    bucket = st.get("bucket")
    if st.get("access_point"):
        try:
            s3control.delete_access_point(AccountId=ACCOUNT, Name=st["access_point"])
        except ClientError as error:
            print("access point:", error.response["Error"]["Code"])
    if bucket:
        try:
            for upload in s3.list_multipart_uploads(Bucket=bucket).get("Uploads", []):
                s3.abort_multipart_upload(Bucket=bucket, Key=upload["Key"], UploadId=upload["UploadId"])
            b = boto3.resource("s3").Bucket(bucket)
            b.objects.all().delete()
            b.delete()
        except ClientError as error:
            print("bucket:", error.response["Error"]["Code"])
    if st.get("rule"):
        try:
            events.remove_targets(Rule=st["rule"], Ids=["queue"])
            events.delete_rule(Name=st["rule"])
        except ClientError as error:
            print("rule:", error.response["Error"]["Code"])
    for url in st.get("queues", []):
        try:
            sqs.delete_queue(QueueUrl=url)
        except ClientError as error:
            print("queue:", error.response["Error"]["Code"])
    left = [b["Name"] for b in s3.list_buckets()["Buckets"] if b["Name"].startswith("getpart-lab-")]
    print(f"teardown done: {len(left)} lab buckets remain")
    if not left:
        STATE.unlink(missing_ok=True)


if __name__ == "__main__":
    if sys.argv[1] == "teardown":
        teardown()
    else:
        try:
            run()
        finally:
            teardown()
