#!/usr/bin/env bash
# Lab for "one package on App Service Linux and Windows". Runs in Azure Cloud Shell (bash).
#   ./lab.sh create <package url>   resource group, two B1 plans, two apps, deploy the same zip to both
#   ./lab.sh probes                 what each app reports about its host, and the differences
#   ./lab.sh edge                   requests that a front end may treat differently
#   ./lab.sh cold [rounds]          restart each app and time the first answer
#   ./lab.sh load                   memory before and after a small load
#   ./lab.sh metrics                platform memory metrics for both plans
#   ./lab.sh teardown               delete the resource group and confirm
# Output never contains app names, host names, addresses or ids: the two apps are called linux and windows.
set -uo pipefail
RG="${RG:-rg-aslw-blogtest}"
LOC="${LOC:-swedencentral}"
STATE="$HOME/aslab"; mkdir -p "$STATE"
log() { echo "$@" | tee -a "$STATE/results.txt"; }
stamp() { date -u +%H:%M:%S; }
# Cloud Shell sessions can be ephemeral: if the saved names are gone, read them back from the resource group.
names() {
  [ -s "$STATE/linux.name" ] || az webapp list -g "$RG" --query "[?starts_with(name,'aslw-linux-')].name | [0]" -o tsv > "$STATE/linux.name"
  [ -s "$STATE/windows.name" ] || az webapp list -g "$RG" --query "[?starts_with(name,'aslw-windows-')].name | [0]" -o tsv > "$STATE/windows.name"
  LIN=$(cat "$STATE/linux.name"); WIN=$(cat "$STATE/windows.name"); LINURL="https://$LIN.azurewebsites.net"; WINURL="https://$WIN.azurewebsites.net"
}
url() { [ "$1" = linux ] && echo "$LINURL" || echo "$WINURL"; }
app() { [ "$1" = linux ] && echo "$LIN" || echo "$WIN"; }
mask() { sed -E "s/$LIN/<linux-app>/g; s/$WIN/<windows-app>/g; s/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/<guid>/g; s/\b[0-9]{1,3}(\.[0-9]{1,3}){3}\b/<address>/g"; }
now_ms() { date +%s%3N; }

case "${1:-}" in
create)
  PKG="$2"
  sfx=$(head -c 6 /dev/urandom | od -An -tx1 | tr -d ' \n')
  echo "aslw-linux-$sfx" > "$STATE/linux.name"; echo "aslw-windows-$sfx" > "$STATE/windows.name"; names
  curl -sfL "$PKG" -o "$STATE/app.zip" || { echo "package download failed"; exit 1; }
  log "== create $(stamp) UTC, region $LOC, package $(sha256sum "$STATE/app.zip" | cut -c1-12), $(stat -c %s "$STATE/app.zip") bytes"
  az group create -n "$RG" -l "$LOC" -o none
  t=$(now_ms); az appservice plan create -g "$RG" -n plan-linux --is-linux --sku B1 -o none; log "plan linux (B1): $(( ($(now_ms)-t)/1000 )) s"
  # Azure CLI 2.91 creates a Linux plan unless told otherwise: Windows has to be asked for.
  t=$(now_ms); az appservice plan create -g "$RG" -n plan-windows --sku B1 --is-linux false -o none; log "plan windows (B1): $(( ($(now_ms)-t)/1000 )) s"
  t=$(now_ms); az webapp create -g "$RG" -p plan-linux -n "$LIN" --runtime "${LINUX_RUNTIME:-DOTNETCORE:11.0}" --https-only true -o none 2>"$STATE/err.txt" || mask < "$STATE/err.txt"
  log "app linux: $(( ($(now_ms)-t)/1000 )) s"
  t=$(now_ms); az webapp create -g "$RG" -p plan-windows -n "$WIN" --runtime "${WINDOWS_RUNTIME:-dotnet:11}" --https-only true -o none 2>"$STATE/err.txt" || mask < "$STATE/err.txt"
  log "app windows: $(( ($(now_ms)-t)/1000 )) s"
  for os in linux windows; do
    t=$(now_ms); az webapp deploy -g "$RG" -n "$(app $os)" --src-path "$STATE/app.zip" --type zip -o none 2>"$STATE/err.txt" || { grep -vE "^\s*$" "$STATE/err.txt" | mask | cut -c1-230 | head -14; }
    log "deploy $os: $(( ($(now_ms)-t)/1000 )) s"
    t=$(now_ms); code=000
    for i in $(seq 1 120); do code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$(url $os)/"); [ "$code" = 200 ] && break; sleep 2; done
    log "first 200 from $os after deploy returned: $(( ($(now_ms)-t)/1000 )) s (last status $code)"
  done
  for os in linux windows; do
    log "config $os: $(az webapp config show -g "$RG" -n "$(app $os)" --query "{stack:linuxFxVersion, net:netFrameworkVersion, alwaysOn:alwaysOn, http20:http20Enabled, bitness64:use32BitWorkerProcess, minTls:minTlsVersion, ftps:ftpsState, pipeline:managedPipelineMode}" -o json | tr -d '\n ' )"
    log "metadata $os: $(az webapp config show -g "$RG" -n "$(app $os)" --query "windowsFxVersion" -o tsv) $(az rest --method post --uri "$(az webapp show -g "$RG" -n "$(app $os)" --query id -o tsv)/config/metadata/list?api-version=2023-12-01" --query "properties.CURRENT_STACK" -o tsv 2>/dev/null)"
  done
  ;;
probes)
  names
  log "== probes $(stamp) UTC"
  for os in linux windows; do
    curl -s --max-time 60 "$(url $os)/diag/start" > "$STATE/start-$os.json"
    curl -s --max-time 60 "$(url $os)/diag/probes" > "$STATE/probes-$os.json"
    curl -s --max-time 60 "$(url $os)/diag/request" > "$STATE/request-$os.json"
    curl -s --max-time 60 -D "$STATE/headers-$os.txt" -o /dev/null "$(url $os)/"
  done
  python3 - "$STATE" <<'PY' | mask | tee -a "$STATE/results.txt"
import json, sys
d = sys.argv[1]
def load(n):
    try: return json.load(open(f"{d}/{n}"))
    except Exception as e: return {"error": str(e)}
for name in ("start", "request"):
    a, b = load(f"{name}-linux.json"), load(f"{name}-windows.json")
    print(f"-- {name}")
    for k in sorted(set(a) | set(b)):
        if k in ("processId", "processStartUtc", "uptimeSeconds"): continue
        mark = " " if a.get(k) == b.get(k) else "*"
        print(f"{mark} {k}: linux={json.dumps(a.get(k))} | windows={json.dumps(b.get(k))}")
a = {r["id"]: r for r in load("probes-linux.json")}; b = {r["id"]: r for r in load("probes-windows.json")}
print("-- probes (* marks a difference)")
same = 0
for k in a:
    if a[k]["outcome"] == b.get(k, {}).get("outcome"):
        same += 1; print(f"  {k} {a[k]['question']}: both: {a[k]['outcome']}")
    else:
        print(f"* {k} {a[k]['question']}\n      linux:   {a[k]['outcome']}\n      windows: {b.get(k, {}).get('outcome')}")
print(f"-- {len(a)} probes, {same} the same, {len(a) - same} different")
PY
  for os in linux windows; do
    log "response headers $os: $(grep -iE '^(server|x-powered-by|x-frame-options|strict-transport-security|content-type|x-aspnet|date|transfer-encoding|content-length|request-context):' "$STATE/headers-$os.txt" | grep -viE '^date' | tr -d '\r' | tr '\n' ';')"
  done
  ;;
edge)
  names
  log "== edge requests $(stamp) UTC"
  long=$(python3 -c "print('a'*3000)"); longer=$(python3 -c "print('a'*20000)")
  probe() { # label, path
    for os in linux windows; do
      out=$(curl -s --max-time 60 --path-as-is -o "$STATE/edge.body" -w '%{http_code}' "$(url $os)$2")
      who=$(grep -o '"reached":"application"' "$STATE/edge.body" > /dev/null && echo "application: routeValue=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('routeValue'))" "$STATE/edge.body" 2>/dev/null)" || echo "not the application ($(head -c 60 "$STATE/edge.body" | tr -d '\r\n' | sed 's/<[^>]*>//g' | cut -c1-40))")
      eval "r_$os=\"$out $who\""
    done
    [ "$r_linux" = "$r_windows" ] && log "  $1: both: $r_linux" || { log "* $1"; log "      linux:   $r_linux"; log "      windows: $r_windows"; }
  }
  probe "plain path /echo/hello" "/echo/hello"
  probe "plus sign /echo/a+b" "/echo/a+b"
  probe "encoded slash /echo/a%2Fb" "/echo/a%2Fb"
  probe "encoded percent /echo/a%25b" "/echo/a%25b"
  probe "colon /echo/a:b" "/echo/a:b"
  probe "ampersand in path /echo/a&b" "/echo/a&b"
  probe "trailing dot /echo/file." "/echo/file."
  probe "dot segments /echo/a/../b" "/echo/a/../b"
  probe "path /bin/status" "/bin/status"
  probe "path /App_Data/status" "/App_Data/status"
  probe "file /web.config" "/web.config"
  probe "file /Api.dll" "/Api.dll"
  probe "file /appsettings.json" "/appsettings.json"
  probe "query of 3,000 characters" "/echo/q?x=$long"
  probe "query of 20,000 characters" "/echo/q?x=$longer"
  probe "path segment of 300 characters" "/echo/$(python3 -c "print('b'*300)")"
  for size in 20 35 120; do
    head -c $((size*1000*1000)) /dev/zero > "$STATE/blob"
    for os in linux windows; do
      eval "u_$os=\"$(curl -s --max-time 300 -o "$STATE/edge.body" -w '%{http_code}' -X POST -H 'Content-Type: application/octet-stream' --data-binary @"$STATE/blob" "$(url $os)/upload") $(grep -o '"bytes":[0-9]*' "$STATE/edge.body" || echo 'not the application')\""
    done
    [ "$u_linux" = "$u_windows" ] && log "  upload of $size MB: both: $u_linux" || { log "* upload of $size MB"; log "      linux:   $u_linux"; log "      windows: $u_windows"; }
  done
  rm -f "$STATE/blob"
  for os in linux windows; do
    log "http to https $os: $(curl -s -o /dev/null -w '%{http_code} -> %{redirect_url}' --max-time 30 "http://$(app $os).azurewebsites.net/" | mask)"
    log "protocol $os: $(curl -s -o /dev/null -w 'client negotiated HTTP/%{http_version}' --max-time 30 "$(url $os)/")"
  done
  ;;
cold)
  names; rounds="${2:-5}"
  log "== cold start after restart, $rounds rounds each, alternating, $(stamp) UTC"
  for round in $(seq 1 "$rounds"); do
    for os in linux windows; do
      old=$(curl -s --max-time 30 "$(url $os)/diag/start" | python3 -c "import sys,json; print(json.load(sys.stdin)['processStartUtc'])" 2>/dev/null)
      t0=$(now_ms); az webapp restart -g "$RG" -n "$(app $os)" -o none; t1=$(now_ms)
      errors=0; first=""
      for i in $(seq 1 400); do
        body=$(curl -s --max-time 30 -w '\n%{http_code}' "$(url $os)/diag/start"); code=$(echo "$body" | tail -1)
        if [ "$code" = 200 ]; then
          new=$(echo "$body" | head -n -1 | python3 -c "import sys,json; print(json.load(sys.stdin)['processStartUtc'])" 2>/dev/null)
          if [ -n "$new" ] && [ "$new" != "$old" ]; then first=$(now_ms); echo "$body" | head -n -1 > "$STATE/cold.json"; break; fi
        else errors=$((errors+1)); fi
        sleep 0.25
      done
      [ -z "$first" ] && { log "round $round $os: no new process within the wait"; continue; }
      log "round $round $os: restart command $(( t1-t0 )) ms; new process answered $(( first-t1 )) ms after the command returned ($(( first-t0 )) ms after it was issued); non-200 answers while waiting: $errors; $(python3 -c "import json,sys; j=json.load(open(sys.argv[1])); print('host started', j['hostStartedAfterMs'], 'ms and first request', j['firstRequestAfterMs'], 'ms after process start; previous process:', j['previousShutdown'])" "$STATE/cold.json")"
    done
  done
  ;;
load)
  names
  log "== memory and a small load $(stamp) UTC"
  cat > "$STATE/load.py" <<'PY'
import sys, time, json, threading, http.client, ssl, statistics
host, total, workers = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
lat, errors, lock, counter = [], [0], threading.Lock(), [0]
def run():
    c = http.client.HTTPSConnection(host, timeout=30, context=ssl.create_default_context())
    while True:
        with lock:
            i = counter[0]; counter[0] += 1
        if i >= total: break
        t = time.perf_counter()
        try:
            c.request("GET", f"/orders/{1 + i % 1000}"); r = c.getresponse(); r.read()
            if r.status != 200: errors[0] += 1
        except Exception:
            errors[0] += 1; c = http.client.HTTPSConnection(host, timeout=30, context=ssl.create_default_context())
        lat.append((time.perf_counter() - t) * 1000)
start = time.perf_counter(); ts = [threading.Thread(target=run) for _ in range(workers)]
[t.start() for t in ts]; [t.join() for t in ts]; secs = time.perf_counter() - start
lat.sort()
print(f"requests={total} errors={errors[0]} seconds={secs:.1f} rps={total/secs:.0f} p50_ms={lat[len(lat)//2]:.1f} p95_ms={lat[int(len(lat)*.95)]:.1f} p99_ms={lat[int(len(lat)*.99)]:.1f}")
PY
  mem() { curl -s --max-time 30 "$(url $1)/diag/memory" | python3 -c "import sys,json; j=json.load(sys.stdin); print(' '.join(f'{k}={v}' for k,v in j.items()))"; }
  for os in linux windows; do log "before $os: $(mem $os)"; done
  for round in 1 2 3; do
    for os in linux windows; do log "load round $round $os: $(python3 "$STATE/load.py" "$(app $os).azurewebsites.net" 3000 8)"; done
  done
  for os in linux windows; do log "after $os: $(mem $os)"; done
  ;;
metrics)
  names
  log "== platform metrics $(stamp) UTC (one-minute averages, last 30 minutes: min / median / max)"
  summarize() { python3 -c "
import sys, json, statistics
j = json.load(sys.stdin)
for m in j.get('value', []):
    v = [p.get('average') if p.get('average') is not None else p.get('total') for t in m['timeseries'] for p in t['data']]
    v = [x for x in v if x is not None]
    print(' ', m['name']['value'], m['unit'], ('%.1f / %.1f / %.1f' % (min(v), statistics.median(v), max(v))) if v else 'no data', f'({len(v)} points)')
"; }
  for os in linux windows; do
    log "plan $os:"; az monitor metrics list --resource "$(az appservice plan show -g "$RG" -n plan-$os --query id -o tsv)" --metric MemoryPercentage CpuPercentage --interval PT1M --offset 30m --aggregation Average -o json 2>/dev/null | summarize | tee -a "$STATE/results.txt"
    log "app $os:"; az monitor metrics list --resource "$(az webapp show -g "$RG" -n "$(app $os)" --query id -o tsv)" --metric MemoryWorkingSet AverageMemoryWorkingSet PrivateBytes --interval PT1M --offset 30m --aggregation Average -o json 2>/dev/null | summarize | tee -a "$STATE/results.txt"
  done
  ;;
status)
  log "== status $(stamp) UTC"
  log "group exists: $(az group exists -n "$RG"); plans: $(az appservice plan list -g "$RG" --query "[].{n:name,sku:sku.name,kind:kind,state:status}" -o json 2>/dev/null | tr -d '\n ')"
  names; for os in linux windows; do log "$os app: state $(az webapp show -g "$RG" -n "$(app $os)" --query state -o tsv 2>/dev/null), GET / $(curl -s -o /dev/null -w '%{http_code}' --max-time 30 "$(url $os)/")"; done
  ;;
windows-plan)
  # Replaces a plan-windows that was created as Linux by the CLI default with a Windows one.
  names
  log "== recreate the Windows plan $(stamp) UTC; before: $(az appservice plan show -g "$RG" -n plan-windows --query "{kind:kind,reserved:reserved}" -o json | tr -d '\n ')"
  az webapp delete -g "$RG" -n "$WIN" -o none; az appservice plan delete -g "$RG" -n plan-windows --yes -o none
  t=$(now_ms); az appservice plan create -g "$RG" -n plan-windows --sku B1 --is-linux false -o none 2>/dev/null; log "plan windows (B1, --is-linux false): $(( ($(now_ms)-t)/1000 )) s"
  t=$(now_ms); az webapp create -g "$RG" -p plan-windows -n "$WIN" --runtime "${WINDOWS_RUNTIME:-dotnet:11}" --https-only true -o none 2>"$STATE/err.txt" || { grep -vE "^\s*$" "$STATE/err.txt" | mask | cut -c1-230 | head -14; }
  log "app windows: $(( ($(now_ms)-t)/1000 )) s"
  for os in linux windows; do
    log "plan $os: $(az appservice plan show -g "$RG" -n plan-$os --query "{kind:kind,reserved:reserved,sku:sku.name,workers:sku.capacity}" -o json | tr -d '\n ')"
    log "config $os: $(az webapp config show -g "$RG" -n "$(app $os)" --query "{linuxFx:linuxFxVersion, windowsFx:windowsFxVersion, net:netFrameworkVersion, alwaysOn:alwaysOn, http20:http20Enabled, use32Bit:use32BitWorkerProcess, minTls:minTlsVersion, ftps:ftpsState}" -o json | tr -d '\n ')"
    log "stack $os: $(az rest --method post --uri "$(az webapp show -g "$RG" -n "$(app $os)" --query id -o tsv)/config/metadata/list?api-version=2023-12-01" --query "properties.CURRENT_STACK" -o tsv 2>/dev/null)"
  done
  ;;
package)
  # Deploys by pointing both apps at the same public zip (WEBSITE_RUN_FROM_PACKAGE). Needs only the management API.
  names; PKG="$2"
  log "== run from package $(stamp) UTC"
  for os in ${3:-linux windows}; do
    t=$(now_ms); az webapp config appsettings set -g "$RG" -n "$(app $os)" --settings WEBSITE_RUN_FROM_PACKAGE="$PKG" -o none 2>"$STATE/err.txt" || { grep -vE "^\s*$" "$STATE/err.txt" | mask | cut -c1-230 | head -8; }
    t1=$(now_ms); code=000
    for i in $(seq 1 150); do code=$(curl -s -o "$STATE/first.json" -w '%{http_code}' --max-time 20 "$(url $os)/diag/start"); [ "$code" = 200 ] && grep -q processStartUtc "$STATE/first.json" && break; sleep 2; done
    log "setting applied on $os in $(( (t1-t)/1000 )) s; the API answered $(( ($(now_ms)-t1)/1000 )) s later (status $code)"
  done
  ;;
deploy)
  names; PKG="$2"; curl -sfL "$PKG" -o "$STATE/app.zip" || { echo "package download failed"; exit 1; }
  log "== deploy $(stamp) UTC, package $(sha256sum "$STATE/app.zip" | cut -c1-12)"
  for os in ${3:-linux windows}; do
    t=$(now_ms); az webapp deploy -g "$RG" -n "$(app $os)" --src-path "$STATE/app.zip" --type zip -o none 2>"$STATE/err.txt" || { grep -vE "^\s*$" "$STATE/err.txt" | mask | cut -c1-230 | head -14; }
    log "deploy $os: $(( ($(now_ms)-t)/1000 )) s"
    t=$(now_ms); code=000
    for i in $(seq 1 120); do code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 20 "$(url $os)/"); [ "$code" = 200 ] && break; sleep 2; done
    log "first 200 from $os after deploy returned: $(( ($(now_ms)-t)/1000 )) s (last status $code)"
  done
  ;;
teardown)
  log "== teardown $(stamp) UTC"
  az group delete -n "$RG" --yes -o none
  log "resource group exists: $(az group exists -n "$RG"); web apps named aslw-*: $(az webapp list --query "length([?starts_with(name,'aslw-')])" -o tsv); plans named plan-linux or plan-windows: $(az appservice plan list --query "length([?name=='plan-linux' || name=='plan-windows'])" -o tsv)"
  ;;
*) sed -n 2,10p "$0" ;;
esac
