#!/usr/bin/env bash
# One throwaway App Service app for the client matrix. Run in Azure Cloud Shell.
#   ./lab.sh create <app name> <package url>   resource group, one Linux B1 plan, one app
#   ./lab.sh status                            what exists
#   ./lab.sh settings                          the TLS settings the platform exposes for the app
#   ./lab.sh teardown                          delete the resource group and prove nothing is left
set -uo pipefail
RG=rg-pqtls-blogtest
LOC=${LOC:-swedencentral}
mask() { sed -E "s/pqtls-[0-9a-f]{6,}/<app>/g; s/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/<guid>/g; s/\b[0-9]{1,3}(\.[0-9]{1,3}){3}\b/<address>/g"; }
stamp() { date -u +%H:%M:%S; }
name() { az webapp list -g "$RG" --query "[0].name" -o tsv 2>/dev/null; }

case "${1:-}" in
create)
  APP="$2"; PKG="$3"
  echo "== create $(stamp) UTC, region $LOC"
  az group create -n "$RG" -l "$LOC" --tags purpose=blog-test -o none && echo "group ok $(stamp)"
  az appservice plan create -g "$RG" -n plan-pqtls --is-linux --sku B1 -o none && echo "plan ok (Linux B1) $(stamp)"
  az webapp create -g "$RG" -p plan-pqtls -n "$APP" --runtime "DOTNETCORE:11.0" --https-only true -o none 2>&1 | mask | cut -c1-200 | tail -3; echo "app ok $(stamp)"
  az webapp config appsettings set -g "$RG" -n "$APP" --settings WEBSITE_RUN_FROM_PACKAGE="$PKG" -o none && echo "package set $(stamp)"
  for i in $(seq 1 30); do
    body=$(curl -s -m 20 "https://$APP.azurewebsites.net/tls" | head -c 400)
    case "$body" in *headerNames*) echo "app answers /tls after $i polls, $(stamp)"; break;; esac
    echo "waiting $i"; sleep 10
  done
  ;;
status)
  echo "== status $(stamp) UTC"; az group exists -n "$RG" | sed 's/^/group exists: /'
  az webapp list -g "$RG" --query "[].{state:state,kind:kind,httpsOnly:httpsOnly,loc:location}" -o tsv 2>/dev/null
  ;;
settings)
  APP=$(name)
  az webapp config show -g "$RG" -n "$APP" --query "{minTlsVersion:minTlsVersion,minTlsCipherSuite:minTlsCipherSuite,scmMinTlsVersion:scmMinTlsVersion,http20Enabled:http20Enabled,ftpsState:ftpsState}" -o json | tr -d '\n '; echo
  az webapp show -g "$RG" -n "$APP" --query "{httpsOnly:httpsOnly,endToEndEncryptionEnabled:endToEndEncryptionEnabled,clientCertEnabled:clientCertEnabled}" -o json | tr -d '\n '; echo
  curl -s -m 20 "https://$APP.azurewebsites.net/tls" | mask | cut -c1-900; echo
  curl -V | head -1; openssl version
  ;;
teardown)
  echo "== teardown $(stamp) UTC"
  az group delete -n "$RG" --yes -o none; echo "delete returned $(stamp)"
  az group exists -n "$RG" | sed 's/^/group exists: /'
  echo "web apps in subscription: $(az webapp list --query 'length(@)' -o tsv)"
  echo "plans in subscription: $(az appservice plan list --query 'length(@)' -o tsv)"
  ;;
*) sed -n 2,6p "$0";;
esac
