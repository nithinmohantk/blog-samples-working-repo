#!/usr/bin/env bash
# Builds one framework-dependent, portable package: the same zip is deployed to Linux and to Windows.
# Usage: ./build.sh <output directory>
set -euo pipefail
out="$(mkdir -p "$1" && cd "$1" && pwd)"
cd "$(dirname "$0")"
dotnet --version | tee "$out/sdk.txt"
rm -rf publish
dotnet publish src/Api -c Release -o publish --nologo -v q 2>&1 | tee "$out/build.txt"
(cd publish && zip -q -r "$out/app.zip" .)
ls -l publish | awk '{print $5, $9}' > "$out/package-files.txt"
cat publish/web.config > "$out/web.config.published.txt"
sha256sum "$out/app.zip" | cut -d' ' -f1 > "$out/app.zip.sha256"
# Smoke test on the build machine, so a broken package never reaches Azure.
(cd publish && ASPNETCORE_URLS=http://127.0.0.1:5088 exec dotnet Api.dll) > "$out/smoke-server.txt" 2>&1 &
pid=$!
for i in $(seq 1 40); do curl -fs http://127.0.0.1:5088/ > /dev/null 2>&1 && break; sleep 0.5; done
{
  curl -s http://127.0.0.1:5088/diag/start; echo
  curl -s http://127.0.0.1:5088/diag/probes | python3 -c "import sys,json; [print(r['id'], '|', r['question'], '|', r['outcome']) for r in json.load(sys.stdin)]"
  curl -s http://127.0.0.1:5088/diag/request; echo
} > "$out/smoke.txt" 2>&1
kill $pid
