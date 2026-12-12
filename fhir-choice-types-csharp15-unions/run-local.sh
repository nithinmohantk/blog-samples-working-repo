#!/usr/bin/env bash
# The same as run-local.cmd, for Linux and macOS.
cd "$(dirname "$0")"
mkdir -p out-local
docker version --format "client {{.Client.Version}}, engine {{.Server.Version}}, {{.Server.Os}}/{{.Server.Arch}}" > out-local/docker-host.txt
docker compose -f docker/compose.yaml up --build --abort-on-container-exit --exit-code-from tests
result=$?
docker compose -f docker/compose.yaml down > /dev/null 2>&1
cat out-local/summary.txt 2>/dev/null
echo "Finished with exit code $result. Results are in $(pwd)/out-local"
exit $result
