@echo off
rem Runs the whole sample in Docker: a FHIR server in one container, the .NET 11 SDK and the tests in another.
rem Results are written to out-local\ next to this file. When it finishes, three windows show the three
rem sections of the summary.
cd /d "%~dp0"
if not exist out-local mkdir out-local
docker version --format "client {{.Client.Version}}, engine {{.Server.Version}}, {{.Server.Os}}/{{.Server.Arch}}" > out-local\docker-host.txt
docker compose -f docker\compose.yaml up --build --abort-on-container-exit --exit-code-from tests
set result=%ERRORLEVEL%
docker compose -f docker\compose.yaml down > nul 2>&1
echo.
echo Finished with exit code %result%. Results are in %~dp0out-local
if exist out-local\summary-checks.txt (
  start "FHIR choice types: checks" cmd /k "prompt $G & type out-local\summary-checks.txt"
  start "FHIR choice types: server round trip" cmd /k "prompt $G & type out-local\summary-server.txt"
  start "FHIR choice types: experiments" cmd /k "prompt $G & type out-local\summary-experiments.txt"
)
exit /b %result%
