#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")"
diag(){ grep -oE "(error|warning) [A-Z]+[0-9]+: [^[]*" | sort -u | sed 's/^/  /'; }
echo "step 1: build the caller against library version 1 and run it"
dotnet build App -c Release -nologo -v q -o out/app 2>&1 | diag
dotnet out/app/App.dll 2>&1 | sed 's/^/  /'
echo "step 2: build library version 2, copy only Lib.dll next to the old caller, run the old caller again"
dotnet build Lib -c Release -nologo -v q -p:LibV2=true -o out/lib2 2>&1 | diag
cp out/lib2/Lib.dll out/app/Lib.dll
dotnet out/app/App.dll 2>&1 | sed 's/^/  /'
echo "step 3: recompile the caller against version 2 without changing its source"
rm -rf App/bin App/obj Lib/bin Lib/obj
dotnet build App -c Release -nologo -v q -p:LibV2=true -o out/app2 2>&1 | diag
