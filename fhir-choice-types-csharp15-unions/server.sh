#!/usr/bin/env bash
# The round trip through a FHIR server. Usage: ./server.sh <output directory> [base URL]
set -uo pipefail
out="$(mkdir -p "$1" && cd "$1" && pwd)"
cd "$(dirname "$0")"
dotnet run --project tests/Hapi -c Release -- "${2:-http://localhost:8080/fhir}" 2>&1 | tee "$out/server.txt"
exit "${PIPESTATUS[0]}"
