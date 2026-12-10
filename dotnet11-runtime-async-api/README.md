# Runtime async in a .NET 11 API

Sample for the dataa.dev article "Runtime Async in a .NET 11 API: Stack Traces, Binary Size and Allocations, Measured".

One ASP.NET Core minimal API (PostgreSQL through Npgsql, plus an outbound HTTP call) is built three times from the same
source: runtime async off (the default), on (`<Features>runtime-async=on</Features>`) and explicitly opted out
(`<UseRuntimeAsync>false</UseRuntimeAsync>`). The off and on builds then run side by side and are compared.

| Path | What it is |
| --- | --- |
| `Directory.Build.props` | The switch: `dotnet build -p:RuntimeAsync=on\|off\|optout` |
| `src/Api` | The API: endpoint, service, repository, typed HTTP client, and diagnostic endpoints |
| `src/Stub` | The pricing service the API calls |
| `src/Load` | Fixed-count load client: requests per second, p50, p99, bytes allocated per request |
| `src/Behaviour` | 14 behaviour checks whose output must match between builds, plus measurements |
| `run.sh` | Builds, runs and compares everything; writes text files to an output folder |

## Run

Needs the .NET 11 SDK, a PostgreSQL instance and `clang` for the Native AOT step.

    export PG="Host=localhost;Username=postgres;Password=postgres;Database=postgres"
    ./run.sh out

## What was observed

GitHub Actions, `ubuntu-latest` (4 cores, AMD EPYC 9V74), SDK 11.0.101, runtime 11.0.1, PostgreSQL 17, Npgsql 9.0.5,
10 December 2026. Three complete runs; the table is from the first two:

- <https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/48512694392> (commit `c208d16`)
- <https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/48513545441> (commit `3dbb249`)
- <https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/48514917657> (commit `c3d1f87`, adds the per-frame listing; `Api.dll` is 33,792 / 24,064 bytes from this commit on)

Outputs of the latest run are on the `ci-results-dotnet11-runtime-async-api` branch.

| Measure | Off | On |
| --- | --- | --- |
| State machine types in `Api.dll` | 11 | 0 |
| `Api.dll` | 32,768 bytes | 23,552 bytes |
| `Behaviour.dll` (36 async methods) | 45,056 bytes | 24,064 bytes |
| Self-contained, trimmed, single-file API | 22,207,303 bytes | 22,189,895 bytes |
| Native AOT behaviour probe | 2,940,912 bytes | 2,886,800 bytes |
| Exception trace of an unhandled exception in the server log | 6 frames, lambda as `MoveNext()`, one "previous location" marker | 6 frames, lambda as a method, no marker |
| Live stack in the deepest API method after resuming, `FrameCount` | 10 | 6 |
| The same stack as printed by `ToString()` | 10 lines | 5 lines |
| Live stack in the console probe after a timer, `FrameCount` / printed | 15 / 15 | 10 / 9 |
| Requests per second, median of 5 rounds (run 1 / run 2) | 6,009 / 6,081 | 6,047 / 6,038 |
| p50 latency, ms | 2.61 / 2.58 | 2.59 / 2.61 |
| p99 latency, ms | 4.81 / 4.81 | 4.73 / 4.80 |
| Bytes allocated per request | 11,402 / 11,401 | 11,307 / 11,321 |
| Working set after the load | 125 MiB | 132 to 133 MiB |
| Bytes per call, chain of five where the deepest call yields | 474 / 451 | 512 / 512 |
| Behaviour checks identical to the off build | n/a | 14 of 14 (JIT and Native AOT) |

With the feature on, one frame is on the stack but left out of the printed form:
`System.Runtime.CompilerServices.AsyncHelpers+RuntimeAsyncTask`1.DispatchContinuations`, which is marked
`[StackTraceHidden]`. `/orders/{id}/stack` lists every frame and says which are hidden.

The opt-out build was the same size as the off build and produced identical behaviour output.

Assemblies loaded in the API process, as state machine types / methods flagged runtime async: System.Private.CoreLib
5 / 101, System.Net.Http 2 / 119, Kestrel.Core 6 / 83, System.Text.Json 20 / 0, System.IO.Pipelines 11 / 0,
Npgsql 240 / 0.

## Limits

The load figures come from a shared hosted runner with the client, both API builds, the stub and the database on one
machine. They support the off/on comparison, not a capacity claim. Not tested: Windows, Arm64, a debugger or profiler
session, dump analysis, soak behaviour, and where the larger working set comes from. Runtime async is a preview feature
for application code in .NET 11.
