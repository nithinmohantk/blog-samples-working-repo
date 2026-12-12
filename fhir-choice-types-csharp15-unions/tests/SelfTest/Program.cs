// Checks that need no network: every case of both unions written and read, and the edges of the mapping.
using System.Text.Json;
using System.Text.Json.Nodes;
using Fhir.Choice;

int passed = 0, failed = 0;
void Check(string name, Func<bool> test)
{
    bool ok;
    string note = "";
    try { ok = test(); }
    catch (Exception ex) { ok = false; note = $"  ({ex.GetType().Name}: {ex.Message.Split('\n')[0]})"; }
    Console.WriteLine($"{(ok ? "ok  " : "FAIL")} {name}{note}");
    if (ok) passed++; else failed++;
}
bool Throws<T>(Action action) where T : Exception
{
    try { action(); return false; } catch (T) { return true; }
}
// What a choice holds, without pattern matching on the union itself.
object? Held(ObservationValue? choice) => choice is null ? null : choice.GetValueOrDefault().Value;
object? HeldMedication(Medication? choice) => choice is null ? null : choice.GetValueOrDefault().Value;
string Info(Func<string> action)
{
    try { return action(); } catch (Exception ex) { return $"{ex.GetType().Name}: {ex.Message.Split('\n')[0]}"; }
}

var code = new CodeableConcept { Coding = [new Coding { CodeSystem = "http://loinc.org", Code = "8867-4", Display = "Heart rate" }] };
Observation With(ObservationValue? value) => new() { Id = "t", Status = "final", Code = code, Value = value };

// 1. One observation per case: the JSON property name, and the case that comes back.
(string Property, ObservationValue Value)[] cases =
[
    ("valueQuantity", new Quantity { Value = 72m, Unit = "beats/minute", CodeSystem = "http://unitsofmeasure.org", Code = "/min" }),
    ("valueCodeableConcept", new CodeableConcept { Text = "Negative" }),
    ("valueString", "Sample haemolysed"),
    ("valueBoolean", false),
    ("valueInteger", 0),
    ("valueRange", new Range { Low = new Quantity { Value = 3.5m, Unit = "mmol/L" }, High = new Quantity { Value = 5.1m, Unit = "mmol/L" } }),
    ("valueRatio", new Ratio { Numerator = new Quantity { Value = 1m }, Denominator = new Quantity { Value = 128m } }),
    ("valueSampledData", new SampledData { Origin = new Quantity { Value = 0m, Unit = "mV" }, Period = 10m, Dimensions = 1, Data = "2 4 6 4 2" }),
    ("valueTime", new FhirTime("14:30:00")),
    ("valueDateTime", new FhirDateTime("2026-11")),
    ("valuePeriod", new Period { Start = "2026-11-01", End = "2026-11-07" }),
];
foreach (var (property, value) in cases)
{
    string json = FhirJson.Write(With(value));
    JsonObject node = JsonNode.Parse(json)!.AsObject();
    string[] valueProperties = [.. node.Select(p => p.Key).Where(k => k.StartsWith("value"))];
    Check($"{property}: written under that name and no other", () => valueProperties is [var only] && only == property);
    Observation back = FhirJson.Read<Observation>(json);
    Check($"{property}: read back as the same case", () =>
        Held(back.Value)?.GetType() == value.Value!.GetType() && Describe.Value(back.Value.GetValueOrDefault()) == Describe.Value(value));
    Check($"{property}: written again identically", () => FhirJson.Write(back) == json);
}
Check("the union has eleven cases and all eleven were exercised", () =>
    typeof(ObservationValue).GetConstructors().Length == 11 && cases.Select(c => c.Value.Value!.GetType()).Distinct().Count() == 11);

// 2. Absence.
Check("no value: no value[x] property is written", () => !FhirJson.Write(With(null)).Contains("\"value"));
Check("a default union (holds nothing) is written as no value", () => !FhirJson.Write(With(default(ObservationValue))).Contains("\"value"));
Check("no value in the JSON: the property is null", () => FhirJson.Read<Observation>("""{"resourceType":"Observation","status":"final"}""").Value is null);

// 3. Values that look like absence but are not.
Check("valueBoolean false is written", () => FhirJson.Write(With(false)).Contains("\"valueBoolean\":false"));
Check("valueInteger 0 is written", () => FhirJson.Write(With(0)).Contains("\"valueInteger\":0"));
Check("valueString \"\" is written and read back as a string case", () =>
    Held(FhirJson.Read<Observation>(FhirJson.Write(With(""))).Value) is string { Length: 0 });

// 4. More than one value[x] is invalid FHIR and must not be read as either.
Check("two value[x] properties: rejected", () => Throws<JsonException>(() =>
    FhirJson.Read<Observation>("""{"resourceType":"Observation","valueString":"high","valueQuantity":{"value":9.1}}""")));
Console.WriteLine("info two value[x], message: " + Info(() =>
{
    FhirJson.Read<Observation>("""{"resourceType":"Observation","valueString":"high","valueQuantity":{"value":9.1}}""");
    return "(no exception)";
}));
Check("the same value[x] twice: rejected", () => Throws<JsonException>(() =>
    FhirJson.Read<Observation>("""{"resourceType":"Observation","valueString":"a","valueString":"b"}""")));

// 5. A type the union does not have (valueAttachment arrived in R5) and wrong JSON types.
const string attachment = """{"resourceType":"Observation","status":"final","valueAttachment":{"contentType":"image/png","url":"http://example.org/x.png"}}""";
Check("valueAttachment (not in the R4 union): the union stays empty", () => FhirJson.Read<Observation>(attachment).Value is null);
Check("valueAttachment: kept and written back unchanged", () =>
    JsonNode.DeepEquals(JsonNode.Parse(FhirJson.Write(FhirJson.Read<Observation>(attachment))), JsonNode.Parse(attachment)));
Check("valueInteger holding a string: rejected", () => Throws<JsonException>(() =>
    FhirJson.Read<Observation>("""{"resourceType":"Observation","valueInteger":"7"}""")));
Check("valueInteger holding 7.5: rejected", () => Throws<JsonException>(() =>
    FhirJson.Read<Observation>("""{"resourceType":"Observation","valueInteger":7.5}""")));
Check("valueQuantity holding a string: rejected", () => Throws<JsonException>(() =>
    FhirJson.Read<Observation>("""{"resourceType":"Observation","valueQuantity":"72"}""")));
Console.WriteLine("info valueString null: " + Info(() =>
    FhirJson.Read<Observation>("""{"resourceType":"Observation","valueString":null}""").Value is null ? "read as no value" : "read as a value"));
Console.WriteLine("info valuequantity (wrong capital): " + Info(() =>
{
    Observation o = FhirJson.Read<Observation>("""{"resourceType":"Observation","valuequantity":{"value":1}}""");
    return o.Value is null ? "not read as a value; kept as unknown property: " + (o.Other?.ContainsKey("valuequantity") ?? false) : "read as a value";
}));

// 6. Precision. FHIR decimals keep their text: trailing zeros, exponents, and sizes System.Decimal cannot hold.
var plain = new JsonSerializerOptions { PropertyNamingPolicy = JsonNamingPolicy.CamelCase };
foreach (string number in new[] { "1.00", "0.010", "7", "1.0E+2", "1e2", "-0.0", "123456789012345678.123456789", "1E-30", "1E+30" })
{
    string json = """{"resourceType":"Observation","valueQuantity":{"value":""" + number + "}}";
    Check($"decimal {number} is written back as written", () =>
        JsonNode.Parse(FhirJson.Write(FhirJson.Read<Observation>(json)))!["valueQuantity"]!["value"]!.ToJsonString() == number);
    Console.WriteLine($"info a plain System.Decimal property writes {number} back as: " + Info(() =>
        JsonSerializer.Serialize(JsonSerializer.Deserialize<PlainNumber>("{\"value\":" + number + "}", plain), plain)));
}
Check("a decimal with a leading plus sign is rejected", () => Throws<JsonException>(() =>
    FhirJson.Read<Observation>("""{"resourceType":"Observation","valueQuantity":{"value":+1}}""")));
Check("arithmetic view: 72.50 reads as the decimal 72.50", () =>
    Held(FhirJson.Read<Observation>("""{"resourceType":"Observation","valueQuantity":{"value":72.50}}""").Value) is Quantity { Value: { } number }
    && number.TryGetDecimal(out decimal asDecimal) && asDecimal == 72.5m);

// 7. Primitive extensions travel beside the value, under an underscore name.
const string primitive = """{"resourceType":"Observation","status":"final","valueString":"positive","_valueString":{"extension":[{"url":"http://example.org/reviewed","valueBoolean":true}]}}""";
Check("_valueString beside valueString: both survive", () =>
    JsonNode.DeepEquals(JsonNode.Parse(FhirJson.Write(FhirJson.Read<Observation>(primitive))), JsonNode.Parse(primitive)));
const string orphan = """{"resourceType":"Observation","status":"final","_valueString":{"extension":[{"url":"http://hl7.org/fhir/StructureDefinition/data-absent-reason","valueCode":"masked"}]}}""";
Console.WriteLine("info _valueString with no valueString (a value that is only an extension): " + Info(() =>
{
    Observation o = FhirJson.Read<Observation>(orphan);
    return $"union empty: {o.Value is null}; written back unchanged: {JsonNode.DeepEquals(JsonNode.Parse(FhirJson.Write(o)), JsonNode.Parse(orphan))}";
}));
const string conflict = """{"resourceType":"Observation","status":"final","valueQuantity":{"value":1},"_valueString":{"id":"x"}}""";
Console.WriteLine("info valueQuantity with _valueString (two types, one of them only an extension): " + Info(() =>
    Held(FhirJson.Read<Observation>(conflict).Value) is Quantity ? "accepted; the reader does not see the conflict" : "not accepted"));

// 8. The same union inside component.
const string panel = """{"resourceType":"Observation","status":"final","component":[{"code":{"text":"Systolic"},"valueQuantity":{"value":120,"unit":"mmHg"}},{"code":{"text":"Position"},"valueString":"sitting"},{"code":{"text":"Cuff"}}]}""";
Check("component.value[x]: each component holds its own case", () =>
    FhirJson.Read<Observation>(panel).Component is [var first, var second, var third]
        && Held(first.Value) is Quantity && Held(second.Value) is string && third.Value is null);
Check("component.value[x]: written back unchanged", () =>
    JsonNode.DeepEquals(JsonNode.Parse(FhirJson.Write(FhirJson.Read<Observation>(panel))), JsonNode.Parse(panel)));

// 9. MedicationRequest.medication[x].
var coded = new MedicationRequest { Status = "active", Intent = "order", Medication = new CodeableConcept { Text = "Amoxicillin 500 mg capsule" } };
var referenced = new MedicationRequest { Status = "active", Intent = "order", Medication = new Reference { Target = "Medication/amox-500", Display = "Amoxicillin 500 mg capsule" } };
Check("medicationCodeableConcept: written and read back", () =>
    FhirJson.Write(coded).Contains("\"medicationCodeableConcept\"") && HeldMedication(FhirJson.Read<MedicationRequest>(FhirJson.Write(coded)).Medication) is CodeableConcept);
Check("medicationReference: written and read back", () =>
    FhirJson.Write(referenced).Contains("\"medicationReference\"") && HeldMedication(FhirJson.Read<MedicationRequest>(FhirJson.Write(referenced)).Medication) is Reference);
Check("both medication[x]: rejected", () => Throws<JsonException>(() =>
    FhirJson.Read<MedicationRequest>("""{"resourceType":"MedicationRequest","medicationCodeableConcept":{"text":"a"},"medicationReference":{"reference":"Medication/a"}}""")));
Check("the two names read the same in a switch", () => Describe.Name(coded.Medication.GetValueOrDefault()) == Describe.Name(referenced.Medication.GetValueOrDefault()));

// 10. Elements this sample does not model survive a round trip.
const string full = """{"resourceType":"Observation","id":"f001","meta":{"versionId":"3"},"status":"final","category":[{"text":"laboratory"}],"code":{"coding":[{"system":"http://loinc.org","code":"15074-8","display":"Glucose"}]},"subject":{"reference":"Patient/f001","display":"P. van de Heuvel"},"effectivePeriod":{"start":"2013-04-02T09:30:10+01:00"},"valueQuantity":{"value":6.3,"unit":"mmol/l","system":"http://unitsofmeasure.org","code":"mmol/L","extension":[{"url":"http://example.org/x","valueString":"y"}]},"interpretation":[{"text":"High"}]}""";
Check("unmodelled elements and an extension inside the value: unchanged", () =>
    JsonNode.DeepEquals(JsonNode.Parse(FhirJson.Write(FhirJson.Read<Observation>(full))), JsonNode.Parse(full)));

Console.WriteLine($"\nself-test: {passed} passed, {failed} failed");
return failed == 0 ? 0 : 1;

public sealed class PlainNumber
{
    public decimal? Value { get; set; }
}
