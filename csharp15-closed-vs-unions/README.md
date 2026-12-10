# C# 15 closed hierarchies against union types

Sample for the dataa.dev article "C# 15 Closed Hierarchies Against Union Types: One Domain Model in Two Shapes".

A dispensing decision has three outcomes: dispensed, rejected, or referred to the prescriber. The sample models it
twice, as a C# 15 union and as a C# 15 closed hierarchy, checks that the two behave the same, and records what the
compiler, System.Text.Json, ASP.NET Core OpenAPI and the runtime do with each shape.

Synthetic data only. Not clinically validated: the dispensing rules are illustrative.

| Path | What it is |
| --- | --- |
| `src/Dispensing/ByUnion.cs` | The union, the decision function and three exhaustive handlers |
| `src/Dispensing/ByClosed.cs` | The same as a closed record hierarchy with named JSON cases |
| `tests/SelfTest` | 25 parity checks, and a JSON Lines export of both wire formats |
| `python/consume.py` | A non-.NET consumer of both formats, with 7 tests |
| `experiments` | 24 small programs, each asking one question of the compiler, the serializer or the runtime |
| `verify.sh`, `run_experiments.sh`, `ci.sh` | What the workflow runs |

## Run

Needs the .NET 11 SDK and Python 3.11 or later.

    ./verify.sh out
    ./run_experiments.sh out/experiments

An experiment that fails to compile is a result, not an error; the script records its diagnostics.

## What was observed

GitHub Actions, `ubuntu-latest`, SDK 11.0.101, commit `88e27cc`, 10 December 2026:
<https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/48512173563>. Outputs of the latest run are on
the `ci-results-csharp15-closed-vs-unions` branch.

Self-test 25 of 25. Python tests 7 of 7; the consumer classified five outcomes identically from both formats
(1 dispensed, 3 rejected, 1 referred).

| Experiment | Question | Result |
| --- | --- | --- |
| c01 | Switch over a closed hierarchy with no default arm | Compiles; base is abstract |
| c02 | A switch that misses a case | Warning CS8509 in both shapes |
| c03 | Derive from the closed base in another assembly | Error CS9382 |
| c03b | Derive from an unsealed case in another assembly | Compiles; the library's switch treats it as the parent case |
| c03c | Closed intermediate level, switch lists the leaves | Exhaustive |
| c03d | Abstract but not closed intermediate level, switch lists the leaves | Warning CS8509 |
| c04 | `closed` with `sealed`, `static`, `abstract`; on an interface or struct | CS9381, CS9381, CS9384, CS0106 |
| c05 | No value reaches an exhaustive switch | `SwitchExpressionException` in both; a `null` arm handles both |
| c06 | Caller compiled against v1, library v2 adds a case | `SwitchExpressionException` at run time in both; CS8509 after recompiling |
| c07 | Shared members | Closed: properties and virtual members on the base. Union: computed members only |
| c07b | Stored state in a union declaration | Error CS9373 |
| c08 | Generic result types | Both work; `ResultU<int>` is 8 bytes |
| c09 | JSON for a closed hierarchy | No setup: base properties only on write, `NotSupportedException` on read. Inferred: `$type` with the C# type name. Named: `kind`; unknown kind is a `JsonException`; kind not first needs `AllowOutOfOrderMetadataProperties`; a value typed as the case is written without `kind` |
| c09b | JSON for a union | Writes the bare case. Reads only with a classifier. A case gaining a property another case has makes the structural classifier throw `NotSupportedException` |
| c10, c10b, c10c | System.Text.Json source generator | Works for named closed cases, inferred closed cases and a union |
| c11 | Types the author does not own | `union Identifier(Guid, string, int)` works |
| c12 | Allocation to create and match | 32 bytes in both; the union value is 8 bytes |
| c13 | Reflection | `IsClosedTypeAttribute` on the base, no list of cases; `UnionAttribute`, `IUnion` and a constructor per case on the union |
| c14 | A C# 14 project using the closed hierarchy | Cannot derive (CS9382); its switch is not treated as exhaustive (CS8509) |
| c15 | Equality and `ToString` | Closed: `==` works, `ToString` prints the case. Union: `Equals` works, `ToString` prints the union's type name |
| c16 | One record in two unions | Works |
| c17 | ASP.NET Core OpenAPI 3.2 | Closed: `anyOf` with a discriminator mapping. Union: `anyOf` with no discriminator. Unknown case on POST: 400 for both |

## Not covered

Native AOT publishing, Entity Framework Core mapping, F# and Visual Basic consumers, allocation with struct cases
(see `csharp15-unions`), and how client generators treat the two OpenAPI documents.
