#!/usr/bin/env bash
# The main sample: the same model in both shapes, parity tests, and the hand-off to a Python consumer.
# Usage: ./verify.sh <output directory>
set -uo pipefail
out="$(mkdir -p "$1" && cd "$1" && pwd)"
cd "$(dirname "$0")"
status=0
dotnet --version | tee "$out/sdk.txt"
dotnet run --project tests/SelfTest -c Release -- "$out" 2>&1 | tee "$out/selftest.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1
(cd python && python3 -m unittest test_consume.py 2>&1) | tee "$out/python-tests.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1
python3 python/consume.py "$out/union.jsonl" "$out/closed.jsonl" | tee "$out/python-consume.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1
exit $status
