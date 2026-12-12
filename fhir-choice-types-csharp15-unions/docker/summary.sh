#!/usr/bin/env bash
# Prints the lines that matter from a results folder. Usage: ./docker/summary.sh <results directory> [section]
out="$1"; section="${2:-all}"
show() { [ "$section" = all ] || [ "$section" = "$1" ]; }
if show checks; then
  echo "== .NET SDK $(cat "$out/sdk.txt") in a container =="
  echo
  echo "-- self-test (no network)"
  grep -c "^ok " "$out/selftest.txt" | sed 's/$/ checks ok/'
  grep "^FAIL" "$out/selftest.txt"
  grep "^self-test:" "$out/selftest.txt"
  echo
  echo "-- official FHIR R4 examples"
  grep -E "^(example set|files read|Observation resources|round trip|Observation\.|MedicationRequest\.|primitive)" "$out/corpus.txt"
  echo
  echo "-- the same resources read by the Firely .NET SDK"
  grep -E "^(SDK assembly|resources compared)" "$out/firely.txt"
fi
if show server; then
  echo "-- round trip through a FHIR server in a second container"
  grep -E "^(server|ok|FAIL|info)" "$out/server.txt"
fi
if show experiments; then
  echo "-- experiments"
  grep -E "^(###|build:|  (error|warning))" "$out/experiments/experiments.txt" | cut -c1-150
fi
