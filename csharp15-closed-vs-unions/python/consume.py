"""A non-.NET consumer of both wire formats.

The closed hierarchy writes a `kind` discriminator. The union writes the bare case, so the reader has to
recognise a case by which properties are present. Both functions return the same (kind, prescription id) pairs.

    python consume.py out/union.jsonl out/closed.jsonl
"""
from __future__ import annotations

import json
import sys
from collections import Counter

KINDS = ("dispensed", "rejected", "referred")
# Structural rules for the union format: a property that only one case has.
MARKERS = {"pharmacy": "dispensed", "reason": "rejected", "question": "referred"}


def classify_closed(record: dict) -> str:
    kind = record.get("kind")
    if kind not in KINDS:
        raise ValueError(f"unknown or missing kind: {kind!r}")
    return kind


def classify_union(record: dict) -> str:
    found = {kind for prop, kind in MARKERS.items() if prop in record}
    if len(found) != 1:
        raise ValueError(f"cannot tell the case from its properties: {sorted(record)}")
    return found.pop()


def read(path: str, classify) -> list[tuple[str, str]]:
    result = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            record = json.loads(line)
            try:
                result.append((classify(record), record["prescriptionId"]))
            except (ValueError, KeyError) as error:
                raise ValueError(f"{path}:{number}: {error}") from error
    return result


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    union, closed = read(sys.argv[1], classify_union), read(sys.argv[2], classify_closed)
    print("union: ", dict(Counter(kind for kind, _ in union)))
    print("closed:", dict(Counter(kind for kind, _ in closed)))
    print("same classification from both formats:", union == closed)
    sys.exit(0 if union == closed else 1)
