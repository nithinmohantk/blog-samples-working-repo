#!/usr/bin/env bash
set -uo pipefail
out="$(mkdir -p "$1" && cd "$1" && pwd)"
cd "$(dirname "$0")"
status=0
docker run -d --name fhir -p 8080:8080 hapiproject/hapi:v8.0.0 > /dev/null
./verify.sh "$out" || status=1
./server.sh "$out" || status=1
docker logs fhir 2>&1 | tail -5 > "$out/server-log-tail.txt"
docker rm -f fhir > /dev/null
./run_experiments.sh "$out/experiments" > /dev/null
# The same run the way a reader would do it on a laptop: everything in containers.
./run-local.sh > "$out/docker-run.txt" 2>&1 || status=1
cp out-local/summary.txt "$out/docker-summary.txt" 2>/dev/null
cp out-local/summary-*.txt "$out/" 2>/dev/null
cp out-local/docker-host.txt "$out/docker-host.txt" 2>/dev/null
exit $status
