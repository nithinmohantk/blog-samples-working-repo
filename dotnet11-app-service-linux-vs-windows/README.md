# .NET 11 on App Service: one package on Linux and on Windows

Sample for the dataa.dev article ".NET 11 on Azure App Service, Linux by Default: One Package on Linux and Windows, Tested".

One framework-dependent ASP.NET Core package is deployed unchanged to an App Service app on Linux and to one on Windows.
The API reports how it was started and what it runs on, and runs 31 probes for behaviour that differs between the two.

| Path | What it is |
| --- | --- |
| `src/Api/Program.cs` | The endpoints: `/diag/start`, `/diag/memory`, `/diag/probes`, `/diag/request`, `/echo/...`, `/upload` |
| `src/Api/Probes.cs` | The probes: files and paths, time and culture, Windows-only APIs, native code, data protection, host |
| `src/Api/Startup.cs` | Startup clock, memory report, and a shutdown record written under `HOME` |
| `src/Api/web.config` | Sets `X-Frame-Options` the IIS way, to show what Linux ignores |
| `build.sh` | Builds the zip and smoke-tests it (GitHub Actions) |
| `lab.sh` | Creates the two apps, runs the comparisons, and tears everything down (Azure Cloud Shell) |

## Run

The package is built by the workflow `.github/workflows/dotnet11-app-service-linux-vs-windows.yml` and published as
`app.zip` on the `ci-results-dotnet11-app-service-linux-vs-windows` branch. In Azure Cloud Shell (bash):

    ./lab.sh create https://raw.githubusercontent.com/<owner>/<repo>/<results commit>/app.zip
    ./lab.sh probes
    ./lab.sh edge
    ./lab.sh cold 5
    ./lab.sh load
    ./lab.sh metrics
    ./lab.sh teardown

It creates a resource group with two Basic B1 plans and two apps, and `teardown` deletes the group. Output is masked:
no app names, host names, addresses or ids.

## What was observed

13 December 2026, Sweden Central, Azure CLI 2.91.0, two B1 plans for about 40 minutes. Package built with .NET SDK
11.0.101: <https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/49116816181>.

| Topic | Linux | Windows |
| --- | --- | --- |
| `az appservice plan create` with no OS flag | This is what you get | Needs `--is-linux false` |
| Runtime name | `dotnet\|11` | `dotnet\|11` |
| Process | 64-bit `dotnet`, Kestrel, in a container, as root | 32-bit `w3wp`, IIS in-process, non-root account |
| Runtime reported | .NET 11.0.1 on Ubuntu 26.04.1 | .NET 11.0.0 on Windows 10.0.20348 |
| New process answering after `az webapp restart` (5 rounds) | 38.1 to 77.5 s, median 42.3 s | 11.5 to 31.0 s, median 16.6 s |
| Polls that got a non-200 during a restart | 0 in four rounds, 2 in the first | 5 or 6 in every round |
| Host started after process start | 1.6 to 2.1 s | 2.5 to 3.1 s |
| Stop signal seen by the app on restart | None recorded | Yes; stopped 11 to 19 ms later |
| Process working set, before and after 9,000 requests | 99.4 and 100.8 MB | 27.8 and 45.6 MB |
| Platform metric MemoryWorkingSet, median and maximum | 59 and 108 MB | 30 and 90 MB |
| Plan MemoryPercentage, median | 76.0% | 77.5% |
| Generation 0 collections in 9,000 requests | 3 | 36 |
| Probes | 24 of 31 differ | |

Probes that differ: file-system case, lower-case and backslash paths, separator and newline, deleting an open file,
a colon in a file name, path shapes, `Europe/Dublin` base offset and daylight flag, local time zone id and culture,
collation version, System.Drawing, registry, Windows identity, `kernel32`, `libc`, `cmd.exe`, `/bin/sh`, user, logging
providers, container signals, port settings, forwarded-headers setting. Probes that agree: exact-case file read, the
Windows time zone id, en-IE currency, date and sort order, the certificate store, and the data protection key ring
(under `HOME`, stored unencrypted, on both).

Requests: Windows returns 404 from IIS for `/echo/a+b`, `/bin/status`, `/App_Data/status` and a 3,000-character query;
Linux passes all four to the application. A 20,000-character query is 414 on Linux and 404 on Windows. Uploads of 35 MB
and 120 MB are 413 on both; 20 MB is accepted by both. The `X-Frame-Options` header set in `web.config` is present on
Windows and absent on Linux.

## Limits

One region, one small SKU, one run of each measurement, on shared infrastructure. Deployment was by
`WEBSITE_RUN_FROM_PACKAGE` with a public URL, because `az webapp deploy` could not get a token for the deployment
endpoint from Cloud Shell; the content root is therefore read-only on both, and each start includes fetching a
750 KB package. Always On was off (the default). Not tested: Premium plans, scale-out, slots, health checks, a 64-bit
Windows worker, custom containers, idle unload, and whether the Linux app would see a stop signal with a different
restart path.
