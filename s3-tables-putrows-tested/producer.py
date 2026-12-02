"""A PutRows producer that survives bad rows and retries.

PutRows rejects a whole request when one row does not match the table schema, and names the row by its index.
This producer uses that: it moves the named row to a dead-letter list and sends the rest again, so one bad
event does not hold back a batch. Throttling and server errors are retried with exponential backoff and full
jitter. Because PutRows is at-least-once and does not deduplicate, every row should carry a unique key that
the reader can deduplicate on.
"""
from __future__ import annotations

import json
import random
import re
import time
from dataclasses import dataclass, field

from botocore.config import Config
from botocore.exceptions import ClientError

MAX_ROWS = 100_000                      # PutRows quota: rows per request
MAX_BYTES = 48 * 1024 * 1024            # kept under the 50 MiB request quota
RETRYABLE = {"TooManyRequestsException", "InternalServerErrorException", "ServiceUnavailableException", "InvalidStateException"}
ROW_INDEX = re.compile(r"Row at index (\d+)")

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
                response = client.put_rows(tableARN=table_arn, payloadFormat="JSON", payload=b"\n".join(lines))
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
    return result
