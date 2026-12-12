# FHIR choice types as C# 15 unions

Sample for the dataa.dev article "FHIR Choice Types as C# 15 Unions: value[x] Mapped to JSON and Tested Against the
Official Examples".

`Observation.value[x]` (eleven types in FHIR R4) and `MedicationRequest.medication[x]` (two types) are declared as C# 15
unions and mapped to FHIR JSON, where the type is carried in the property name (`valueQuantity`, `valueString`), by a
System.Text.Json contract modifier.

Synthetic data and the public FHIR examples only. Not clinically validated, and not a replacement for a FHIR SDK: two
resources and twelve data types are modelled, and everything else is passed through as raw JSON.

| Path | What it is |
| --- | --- |
| `src/Fhir.Choice/Choices.cs` | The two unions, `[FhirChoice]`, and exhaustive switches over them |
| `src/Fhir.Choice/FhirJson.cs` | `ExpandChoices`: one JSON property per union case, and the "only one" rule |
| `src/Fhir.Choice/DataTypes.cs` | Data types, `FhirDecimal` (text-preserving), `FhirTime`, `FhirDateTime` |
| `tests/SelfTest` | 66 checks with no network |
| `tests/Corpus` | Round-trips every Observation and MedicationRequest in the official R4 example archive |
| `tests/FirelyCompare` | Reads the same resources with the Firely .NET SDK and compares the type of each choice |
| `tests/Hapi` | Creates resources on a FHIR server, reads them back, and probes three invalid documents |
| `experiments` | Serializer defaults, the structural classifier, a new release adding types, source generation |
| `docker`, `run-local.cmd`, `run-local.sh` | The whole run in two containers |

## Run

With Docker only (nothing else installed):

    .\run-local.cmd        # Windows
    ./run-local.sh         # Linux, macOS

It starts `hapiproject/hapi:v8.0.0`, builds an image from `mcr.microsoft.com/dotnet/sdk:11.0` with the sample inside,
runs everything, and writes the results to `out-local/`. The first run pulls both images and downloads the 20 MB
example archive from hl7.org.

With the .NET 11 SDK installed and a FHIR server on port 8080:

    ./verify.sh out
    ./server.sh out http://localhost:8080/fhir
    ./run_experiments.sh out/experiments

## What was observed

GitHub Actions, `ubuntu-latest`, .NET SDK 11.0.101, Docker 29.4.2, HAPI FHIR 8.0.0 (FHIR 4.0.1), Hl7.Fhir.R4 5.13.4,
12 December 2026, commit `d543363`: <https://github.com/nithinmohantk/blog-samples-working-repo/actions/runs/49031847824>.
The run executes the checks twice, once on the runner and once through `run-local.sh` in containers, with the same
results. Outputs of the latest run are on the `ci-results-fhir-choice-types-csharp15-unions` branch.

| Check | Result |
| --- | --- |
| Self-test | 66 of 66 |
| Official R4 examples | 2,912 files; 573 Observation and 46 MedicationRequest resources; 619 of 619 round trips identical |
| `Observation.value[x]` by type | Quantity 484, CodeableConcept 39, string 6, boolean 1, dateTime 1, none 42 |
| `Observation.component.value[x]` by type | CodeableConcept 41, Quantity 12, SampledData 3, none 3 |
| `MedicationRequest.medication[x]` by type | Reference 30, CodeableConcept 16 |
| Firely SDK comparison | Same type on 619 of 619; the SDK reports one validation error (a decimal outside `System.Decimal`) |
| JSON numbers in those resources | 1,665; 1 outside `System.Decimal`, 2 more changed by a `System.Decimal` round trip |
| Server round trip | 13 of 13 created (201) and read back as the same case, element identical |
| Two `value[x]` sent to the server | 201; `valueString` stored, `valueQuantity` dropped; `$validate` reports an error |
| `valueAttachment` sent to the R4 server | 201; no value stored; `$validate` reports an error |
| `valueInteger: "7"` sent to the server | 201; stored as `valueInteger`; `$validate` reports an error |
| f01 serializer defaults | Writes `"value": {...}`; cannot read it back; reads `valueQuantity` as an empty union |
| f02 structural classifier | Separates Quantity, Range and Period; fails on an object with only an extension; refuses string plus `FhirTime` |
| f03 a release adds types | Does not compile: CS8509, `Attachment` not covered |
| f04 source generation | Works with `WithAddedModifier`; six SYSLIB1227 warnings |

## Not covered

Primitive extensions are kept (`_valueString` survives a round trip) but are not connected to the union, so a
`_valueString` beside a `valueQuantity` is not detected as a conflict, and a value that exists only as an extension
leaves the union empty. `effective[x]` and every other choice are passed through, not modelled. Native AOT publishing,
XML, FHIR R5 and R4B models, the cost of the reflection in the modifier, and servers other than HAPI were not tested.
The HAPI server ran with the defaults of the `hapiproject/hapi` image; a server configured with request validation
behaves differently.
