#!/usr/bin/env bash
# Builds the API and the behaviour probe with runtime async off and on, and records the differences.
# Needs: .NET 11 SDK, a PostgreSQL reachable through $DB (an ADO.NET connection string). Usage: ./run.sh <output directory>
set -uo pipefail
out="$(mkdir -p "$1" && cd "$1" && pwd)"
cd "$(dirname "$0")"
DB="${DB:-Host=127.0.0.1;Port=5432;Username=postgres;Password=postgres;Database=postgres;Maximum Pool Size=64}"
ROUNDS="${ROUNDS:-5}"; REQUESTS="${REQUESTS:-20000}"; CONCURRENCY="${CONCURRENCY:-16}"
status=0
diag(){ grep -oE "(error|warning) [A-Z]+[0-9]+: [^[]*" | sort -u | sed 's/^/  /'; }
size(){ stat -c %s "$1" 2>/dev/null || echo missing; }
dirsize(){ du -sb "$1" 2>/dev/null | cut -f1; }

{
  dotnet --version
  dotnet --list-runtimes | grep -E "NETCore.App 11|AspNetCore.App 11"
  nproc; grep -m1 "model name" /proc/cpuinfo
} > "$out/environment.txt" 2>&1

# ---------------------------------------------------------------- 1. build every variant
echo "== build" | tee "$out/build.txt"
for mode in off on optout; do
  for project in Api Behaviour; do
    log="$(dotnet publish src/$project -c Release -nologo -v q -p:RuntimeAsync=$mode -o build/$project-$mode 2>&1)"
    if [ -f build/$project-$mode/$project.dll ]; then
      echo "$project $mode: $project.dll $(size build/$project-$mode/$project.dll) bytes, $project.pdb $(size build/$project-$mode/$project.pdb) bytes" | tee -a "$out/build.txt"
    else
      echo "$project $mode: BUILD FAILED" | tee -a "$out/build.txt"; status=1
    fi
    echo "$log" | diag | tee -a "$out/build.txt"
    rm -rf src/$project/bin src/$project/obj
  done
done
dotnet publish src/Stub -c Release -nologo -v q -o build/Stub > /dev/null 2>&1 || status=1
dotnet publish src/Load -c Release -nologo -v q -o build/Load > /dev/null 2>&1 || status=1

# ---------------------------------------------------------------- 2. behaviour probe, off against on
echo "== behaviour" | tee "$out/behaviour.txt"
for mode in off on optout; do
  if [ -f build/Behaviour-$mode/Behaviour.dll ]; then
    dotnet build/Behaviour-$mode/Behaviour.dll > "$out/behaviour-$mode.txt" 2>&1 || { echo "Behaviour $mode exited with an error" | tee -a "$out/behaviour.txt"; status=1; }
  fi
done
if [ -f "$out/behaviour-off.txt" ] && [ -f "$out/behaviour-on.txt" ]; then
  same=$(comm -12 <(grep -E "^[0-9]{2} " "$out/behaviour-off.txt" | sort) <(grep -E "^[0-9]{2} " "$out/behaviour-on.txt" | sort) | wc -l)
  total=$(grep -cE "^[0-9]{2} " "$out/behaviour-off.txt")
  echo "behaviour probes identical between off and on: $same of $total" | tee -a "$out/behaviour.txt"
  diff <(grep -E "^[0-9]{2} " "$out/behaviour-off.txt") <(grep -E "^[0-9]{2} " "$out/behaviour-on.txt") | tee -a "$out/behaviour.txt"
  echo "-- info lines, off | on" | tee -a "$out/behaviour.txt"
  paste -d'|' <(grep "^info" "$out/behaviour-off.txt") <(grep "^info" "$out/behaviour-on.txt" | sed 's/^[^:]*: / /') | tee -a "$out/behaviour.txt"
  if [ -f "$out/behaviour-optout.txt" ]; then
    echo "-- optout (UseRuntimeAsync=false) against off: $(diff <(grep -vE "bytes per call" "$out/behaviour-off.txt") <(grep -vE "bytes per call" "$out/behaviour-optout.txt") > /dev/null && echo identical || echo different)" | tee -a "$out/behaviour.txt"
  fi
fi

# ---------------------------------------------------------------- 3. the API, both variants running side by side
echo "== api" | tee "$out/api.txt"
ASPNETCORE_URLS=http://127.0.0.1:5200 dotnet build/Stub/Stub.dll > "$out/stub.log" 2>&1 &
pids="$!"
port_of(){ case "$1" in off) echo 5101;; on) echo 5102;; esac; }
for mode in off on; do
  [ -f build/Api-$mode/Api.dll ] || continue
  LAB_MODE=$mode ASPNETCORE_URLS=http://127.0.0.1:$(port_of $mode) ConnectionStrings__Db="$DB" Pricing__BaseUrl=http://127.0.0.1:5200 \
    ASPNETCORE_ENVIRONMENT=Production dotnet build/Api-$mode/Api.dll > "$out/api-$mode.log" 2>&1 &
  pids="$pids $!"
done
trap 'kill $pids 2>/dev/null' EXIT
for i in $(seq 1 60); do curl -fs -X POST http://127.0.0.1:5101/admin/seed > /dev/null && break; sleep 0.5; done
for mode in off on; do
  url=http://127.0.0.1:$(port_of $mode)
  for i in $(seq 1 60); do curl -fs $url/orders/7 > /dev/null && break; sleep 0.5; done
  echo "$mode GET /orders/7 -> $(curl -s $url/orders/7)" | tee -a "$out/api.txt"
  curl -s $url/diag/info > "$out/info-$mode.txt"
  curl -s $url/orders/7/fail | sed -E 's# in .*[/\\]# in #' > "$out/exception-$mode.txt"
  curl -s $url/orders/7/stack > "$out/stack-$mode.txt"
  curl -s -o /dev/null $url/orders/7/throw; sleep 1
  frames=$(grep -c "^   at " "$out/exception-$mode.txt"); noise=$(grep -cE "MoveNext|d__|--- End of stack trace" "$out/exception-$mode.txt")
  echo "$mode caught exception: $(wc -l < "$out/exception-$mode.txt") lines, $frames frames, $noise lines of compiler names or markers" | tee -a "$out/api.txt"
  echo "$mode live stack in the deepest method: $(head -1 "$out/stack-$mode.txt")" | tee -a "$out/api.txt"
  echo "$mode server error log for the unhandled exception: $(grep -c "^   at \|^         at " "$out/api-$mode.log") frames, $(grep -cE "MoveNext|d__|End of stack trace" "$out/api-$mode.log") lines of compiler names or markers, $(wc -c < "$out/api-$mode.log") bytes" | tee -a "$out/api.txt"
done
echo "-- who is compiled how (from the 'on' process)" | tee -a "$out/api.txt"
cat "$out/info-on.txt" | tee -a "$out/api.txt"
echo "-- Api assembly, off" | tee -a "$out/api.txt"; grep "^Api " "$out/info-off.txt" | tee -a "$out/api.txt"

# ---------------------------------------------------------------- 4. load: alternating rounds, fixed request count
echo "== load: $ROUNDS rounds of $REQUESTS requests at concurrency $CONCURRENCY, alternating" | tee "$out/load.txt"
for round in $(seq 1 $ROUNDS); do
  for mode in off on; do
    echo "round $round $mode $(dotnet build/Load/Load.dll http://127.0.0.1:$(port_of $mode) $REQUESTS $CONCURRENCY 2>&1 | tail -1)" | tee -a "$out/load.txt"
  done
done
python3 - "$out/load.txt" <<'PY' | tee -a "$out/load.txt"
import re, statistics, sys
rows = {"off": [], "on": []}
for line in open(sys.argv[1]):
    m = re.match(r"round \d+ (off|on) (.*)", line)
    if m:
        rows[m.group(1)].append({k: float(v) for k, v in (p.split("=") for p in m.group(2).split())})
for key in ("rps", "p50_ms", "p99_ms", "bytes_per_request"):
    parts = []
    for mode in ("off", "on"):
        values = [r[key] for r in rows[mode]]
        if values:
            parts.append(f"{mode} median {statistics.median(values):.2f} (min {min(values):.2f}, max {max(values):.2f})")
    print(f"summary {key}: " + "; ".join(parts))
print("summary errors:", {mode: int(sum(r["errors"] for r in rows[mode])) for mode in rows})
PY
for mode in off on; do echo "$mode after load: $(curl -s http://127.0.0.1:$(port_of $mode)/diag/gc | awk '{print "gen0 collections " $2 ", gen2 " $3 ", working set " int($4/1048576) " MiB"}')" | tee -a "$out/load.txt"; done
kill $pids 2>/dev/null; trap - EXIT

# ---------------------------------------------------------------- 5. publish sizes
echo "== sizes" | tee "$out/sizes.txt"
for mode in off on; do
  echo "framework-dependent Api.dll $mode: $(size build/Api-$mode/Api.dll) bytes" | tee -a "$out/sizes.txt"
  log="$(dotnet publish src/Api -c Release -nologo -v q -p:RuntimeAsync=$mode -r linux-x64 --self-contained -p:PublishTrimmed=true -p:PublishSingleFile=true -o build/Api-sc-$mode 2>&1)"
  echo "self-contained, trimmed, single file $mode: $(size build/Api-sc-$mode/Api) bytes" | tee -a "$out/sizes.txt"
  echo "$log" | diag | head -5 | tee -a "$out/sizes.txt"
  rm -rf src/Api/bin src/Api/obj
  log="$(dotnet publish src/Behaviour -c Release -nologo -v q -p:RuntimeAsync=$mode -r linux-x64 -p:PublishAot=true -o build/Behaviour-aot-$mode 2>&1)"
  echo "Native AOT Behaviour $mode: $(size build/Behaviour-aot-$mode/Behaviour) bytes" | tee -a "$out/sizes.txt"
  echo "$log" | diag | head -8 | tee -a "$out/sizes.txt"
  rm -rf src/Behaviour/bin src/Behaviour/obj
  if [ -x build/Behaviour-aot-$mode/Behaviour ]; then
    build/Behaviour-aot-$mode/Behaviour > "$out/behaviour-aot-$mode.txt" 2>&1; echo "  ran with exit code $?" | tee -a "$out/sizes.txt"
  fi
done
if [ -f "$out/behaviour-aot-off.txt" ] && [ -f "$out/behaviour-aot-on.txt" ]; then
  echo "Native AOT behaviour probes identical between off and on: $(comm -12 <(grep -E "^[0-9]{2} " "$out/behaviour-aot-off.txt" | sort) <(grep -E "^[0-9]{2} " "$out/behaviour-aot-on.txt" | sort) | wc -l) of $(grep -cE "^[0-9]{2} " "$out/behaviour-aot-off.txt")" | tee -a "$out/sizes.txt"
fi
exit $status
