#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")"
build="$(dotnet build App -c Release -nologo -v q -o out/app 2>&1)"
echo "$build" | grep -oE "(error|warning) [A-Z]+[0-9]+: [^[]*" | sort -u | sed 's/^/  /'
if ! echo "$build" | grep -q "Build succeeded"; then echo "build failed"; exit 0; fi
ASPNETCORE_URLS=http://127.0.0.1:5187 ASPNETCORE_ENVIRONMENT=Development dotnet out/app/App.dll > out/app.log 2>&1 &
pid=$!
for i in $(seq 1 40); do curl -fs http://127.0.0.1:5187/openapi/v1.json -o out/openapi.json && break; sleep 0.5; done
for kind in dispensed rejected; do
  echo "GET /closed/$kind -> $(curl -s http://127.0.0.1:5187/closed/$kind)"
  echo "GET /union/$kind -> $(curl -s http://127.0.0.1:5187/union/$kind)"
done
echo "POST /closed -> $(curl -s -o - -w ' [%{http_code}]' -H 'Content-Type: application/json' -d '{"kind":"rejected","prescriptionId":"rx-1","reason":"interaction"}' http://127.0.0.1:5187/closed)"
echo "POST /union -> $(curl -s -o - -w ' [%{http_code}]' -H 'Content-Type: application/json' -d '{"prescriptionId":"rx-1","reason":"interaction"}' http://127.0.0.1:5187/union)"
echo "POST /closed, unknown kind -> $(curl -s -o /dev/null -w '[%{http_code}]' -H 'Content-Type: application/json' -d '{"kind":"expired","prescriptionId":"rx-1"}' http://127.0.0.1:5187/closed)"
echo "POST /union, unknown shape -> $(curl -s -o /dev/null -w '[%{http_code}]' -H 'Content-Type: application/json' -d '{"prescriptionId":"rx-1","expiredOn":"2026-10-01"}' http://127.0.0.1:5187/union)"
kill $pid 2>/dev/null
if [ -s out/openapi.json ]; then
python3 - <<'PY'
import json
doc = json.load(open("out/openapi.json"))
print("openapi version:", doc.get("openapi"))
def show(node): return json.dumps(node, separators=(",", ":"))[:700]
for path, item in doc.get("paths", {}).items():
    for verb, op in item.items():
        resp = op.get("responses", {}).get("200", {}).get("content", {})
        body = op.get("requestBody", {}).get("content", {})
        for kind, content in (("response", resp), ("request", body)):
            for media, value in content.items():
                if media == "application/json":
                    print(f"{verb.upper()} {path} {kind} schema: {show(value.get('schema'))}")
for name, schema in doc.get("components", {}).get("schemas", {}).items():
    print(f"schema {name}: {show(schema)}")
PY
else echo "no OpenAPI document was served"; tail -5 out/app.log; fi
