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
exit $status
