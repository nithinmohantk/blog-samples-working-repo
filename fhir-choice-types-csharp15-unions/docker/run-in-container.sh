#!/usr/bin/env bash
# Runs inside the tests container: the checks, the server round trip, the experiments, then a short summary.
set -uo pipefail
out=/out
find "$out" -maxdepth 1 -name "*.txt" ! -name docker-host.txt -delete; rm -rf "$out/experiments"
status=0
./verify.sh "$out" > /dev/null || status=1
./server.sh "$out" "$FHIR_BASE" > /dev/null || status=1
./run_experiments.sh "$out/experiments" > /dev/null
./docker/summary.sh "$out" | tee "$out/summary.txt"
exit $status
