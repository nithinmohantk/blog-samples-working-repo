#!/usr/bin/env bash
# Prints the lines that matter from a results folder, in three sections that each fit a 30-row terminal window.
# Usage: ./docker/summary.sh <results directory>   (also writes summary-checks.txt, -server.txt, -experiments.txt)
out="$1"
host="$(cat "$out/docker-host.txt" 2>/dev/null || echo "Docker (version not recorded)")"
{
  echo "== Checks: .NET SDK $(cat "$out/sdk.txt") in a container. Docker $host"
  echo
  echo "-- self-test (no network)"
  grep "^FAIL" "$out/selftest.txt"
  grep "^self-test:" "$out/selftest.txt"
  echo
  echo "-- official FHIR R4 examples, every Observation and MedicationRequest"
  grep -E "^(example set|files read|Observation resources|round trip|Observation\.|MedicationRequest\.|primitive|JSON numbers)" "$out/corpus.txt"
  grep -E "^  .*(System.Decimal|would be written)" "$out/corpus.txt"
  echo
  echo "-- the same resources read by the Firely .NET SDK"
  grep -E "^(SDK assembly|resources compared)" "$out/firely.txt"
} > "$out/summary-checks.txt"
{
  echo "== Round trip through a FHIR server in a second container"
  echo
  grep -E "^(server|ok|FAIL|info)" "$out/server.txt" | cut -c1-118
} > "$out/summary-server.txt"
{
  echo "== Experiments: what the compiler and System.Text.Json do without the mapping"
  for name in f01-serializer-defaults f02-structural-classifier f03-new-release-adds-types f04-source-generation; do
    file="$out/experiments/$name.txt"
    echo
    echo "$name: $(grep -m1 "^build:" "$file")"
    grep -E "^  error" "$file" | cut -c1-118
    warnings=$(grep -c "^  warning SYSLIB1227" "$file"); [ "$warnings" -gt 0 ] && echo "  $warnings warnings SYSLIB1227 (union cases share a JSON value type)"
    case "$name" in
      f01*) pick='^  (1|3|4) ' ;;
      f02*) pick='^  (1|4|6) ' ;;
      f04*) pick='^  (2|6) ' ;;
      *) pick='^$' ;;
    esac
    grep -E "$pick" "$file" | cut -c1-118
  done
} > "$out/summary-experiments.txt"
cat "$out/summary-checks.txt"; echo; cat "$out/summary-server.txt"; echo; cat "$out/summary-experiments.txt"
