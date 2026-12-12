#!/usr/bin/env bash
# Everything that needs only the .NET 11 SDK and a download of the official FHIR R4 examples.
# Usage: ./verify.sh <output directory>
set -uo pipefail
out="$(mkdir -p "$1" && cd "$1" && pwd)"
cd "$(dirname "$0")"
status=0
dotnet --version | tee "$out/sdk.txt"
dotnet run --project tests/SelfTest -c Release 2>&1 | tee "$out/selftest.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1
dotnet run --project tests/Corpus -c Release -- "${FHIR_EXAMPLES:-https://hl7.org/fhir/R4/examples-json.zip}" "$out" 2>&1 | tee "$out/corpus.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1
dotnet run --project tests/FirelyCompare -c Release -- "$out/corpus-resources.jsonl" 2>&1 | tee "$out/firely.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || status=1
rm -f "$out/examples-json.zip" "$out/corpus-resources.jsonl"
exit $status
