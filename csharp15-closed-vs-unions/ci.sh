#!/usr/bin/env bash
set -uo pipefail
out="$(mkdir -p "$1" && cd "$1" && pwd)"
cd "$(dirname "$0")"
status=0
./verify.sh "$out" || status=1
./run_experiments.sh "$out/experiments" > /dev/null
exit $status
