#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")"
diag(){ grep -oE "(error|warning) [A-Z]+[0-9]+: [^[]*" | sort -u | sed 's/^/  /'; }
for app in App AppDerive; do
  echo "$app (LangVersion 14):"
  build="$(dotnet build $app -c Release -nologo -v q -o out/$app 2>&1)"
  echo "$build" | diag
  if [ -f out/$app/$app.dll ] && echo "$build" | grep -q "Build succeeded"; then dotnet out/$app/$app.dll 2>&1 | sed 's/^/  output: /'; else echo "  build failed"; fi
done
