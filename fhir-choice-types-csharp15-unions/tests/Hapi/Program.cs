// Sends resources written by the model to a FHIR server and reads them back.
// Usage: Hapi <base URL, for example http://localhost:8080/fhir>
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json.Nodes;
using Fhir.Choice;

string baseUrl = (args.Length > 0 ? args[0] : "http://localhost:8080/fhir").TrimEnd('/');
using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(60) };
http.DefaultRequestHeaders.Accept.Add(new MediaTypeWithQualityHeaderValue("application/fhir+json"));
http.DefaultRequestHeaders.Add("Prefer", "return=representation");

// The server takes a while to start. Wait for its capability statement.
JsonNode? metadata = null;
for (int attempt = 0; attempt < 120 && metadata is null; attempt++)
{
    try
    {
        using HttpResponseMessage response = await http.GetAsync(baseUrl + "/metadata");
        if (response.IsSuccessStatusCode) metadata = JsonNode.Parse(await response.Content.ReadAsStringAsync());
    }
    catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException) { }
    if (metadata is null) await Task.Delay(TimeSpan.FromSeconds(5));
}
if (metadata is null) { Console.WriteLine("FAIL the server did not answer /metadata within ten minutes"); return 1; }
Console.WriteLine($"server: {metadata["software"]?["name"]} {metadata["software"]?["version"]}, FHIR {metadata["fhirVersion"]}");

int passed = 0, failed = 0;
void Report(bool ok, string text) { Console.WriteLine((ok ? "ok   " : "FAIL ") + text); if (ok) passed++; else failed++; }

async Task<(int Status, string Body)> Post(string type, string json)
{
    using var content = new StringContent(json, Encoding.UTF8);
    content.Headers.ContentType = new MediaTypeHeaderValue("application/fhir+json");
    using HttpResponseMessage response = await http.PostAsync($"{baseUrl}/{type}", content);
    return ((int)response.StatusCode, await response.Content.ReadAsStringAsync());
}
async Task<string> Get(string type, string id) => await http.GetStringAsync($"{baseUrl}/{type}/{id}");
string Diagnostics(string body)
{
    try { return JsonNode.Parse(body)?["issue"]?[0]?["diagnostics"]?.GetValue<string>() ?? "(no diagnostics)"; }
    catch { return "(body is not JSON)"; }
}

var code = new CodeableConcept { Coding = [new Coding { CodeSystem = "http://loinc.org", Code = "8867-4", Display = "Heart rate" }] };
(string Property, ObservationValue Value)[] cases =
[
    ("valueQuantity", new Quantity { Value = 72.50m, Unit = "beats/minute", CodeSystem = "http://unitsofmeasure.org", Code = "/min" }),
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
    string sent = FhirJson.Write(new Observation { Status = "final", Code = code, Value = value });
    var (status, body) = await Post("Observation", sent);
    if (status != 201) { Report(false, $"{property}: the server answered {status}: {Diagnostics(body)}"); continue; }
    string id = JsonNode.Parse(body)!["id"]!.GetValue<string>();
    string stored = await Get("Observation", id);
    Observation back = FhirJson.Read<Observation>(stored);
    bool sameCase = back.Value?.Value?.GetType() == value.Value!.GetType();
    bool sameText = sameCase && Describe.Value(back.Value.GetValueOrDefault()) == Describe.Value(value);
    bool sameJson = JsonNode.DeepEquals(JsonNode.Parse(stored)![property], JsonNode.Parse(sent)![property])
        && JsonNode.Parse(stored)![property]!.ToJsonString() == JsonNode.Parse(sent)![property]!.ToJsonString();
    Report(sameCase && sameText && sameJson,
        $"{property}: created (201), read back as {Describe.TypeName(back.Value?.Value)}, element {(sameJson ? "identical" : "CHANGED: " + JsonNode.Parse(stored)![property]!.ToJsonString())}");
}

foreach (Medication medication in new Medication[]
{
    new CodeableConcept { Text = "Amoxicillin 500 mg capsule" },
    new Reference { Display = "Amoxicillin 500 mg capsule" },
})
{
    string sent = FhirJson.Write(new MedicationRequest
    {
        Status = "active", Intent = "order", Medication = medication, Subject = new Reference { Display = "Synthetic patient" },
    });
    var (status, body) = await Post("MedicationRequest", sent);
    if (status != 201) { Report(false, $"medication[x]: the server answered {status}: {Diagnostics(body)}"); continue; }
    MedicationRequest back = FhirJson.Read<MedicationRequest>(await Get("MedicationRequest", JsonNode.Parse(body)!["id"]!.GetValue<string>()));
    Report(back.Medication?.Value?.GetType() == medication.Value!.GetType(),
        $"medication{Describe.TypeName(medication.Value)}: created (201), read back as {Describe.TypeName(back.Medication?.Value)}");
}

// What the server does with documents the model refuses to read or cannot hold.
(string Name, string Json)[] invalid =
[
    ("two value[x] properties", """{"resourceType":"Observation","status":"final","code":{"text":"x"},"valueString":"high","valueQuantity":{"value":9.1}}"""),
    ("valueAttachment, a type R4 does not allow here", """{"resourceType":"Observation","status":"final","code":{"text":"x"},"valueAttachment":{"contentType":"image/png","url":"http://example.org/x.png"}}"""),
    ("valueInteger holding a string", """{"resourceType":"Observation","status":"final","code":{"text":"x"},"valueInteger":"7"}"""),
];
foreach (var (name, json) in invalid)
{
    var (status, body) = await Post("Observation", json);
    string kept = "";
    if (status == 201)
    {
        JsonNode stored = JsonNode.Parse(await Get("Observation", JsonNode.Parse(body)!["id"]!.GetValue<string>()))!;
        kept = "; stored value[x]: " + string.Join(", ", stored.AsObject().Select(p => p.Key).Where(k => k.StartsWith("value")).DefaultIfEmpty("(none)"));
    }
    Console.WriteLine($"info {name}: server answered {status}{(status == 201 ? kept : ": " + Diagnostics(body))}");
    using var content = new StringContent(json, Encoding.UTF8);
    content.Headers.ContentType = new MediaTypeHeaderValue("application/fhir+json");
    using HttpResponseMessage validation = await http.PostAsync($"{baseUrl}/Observation/$validate", content);
    JsonNode? outcome = null;
    try { outcome = JsonNode.Parse(await validation.Content.ReadAsStringAsync()); } catch (System.Text.Json.JsonException) { }
    string[] errors = [.. ((IEnumerable<JsonNode?>?)outcome?["issue"]?.AsArray() ?? Array.Empty<JsonNode?>())
        .Where(i => i?["severity"]?.GetValue<string>() is "error" or "fatal")
        .Select(i => i!["diagnostics"]?.GetValue<string>() ?? "(no text)")];
    Console.WriteLine($"info {name}: $validate answered {(int)validation.StatusCode} with {errors.Length} error(s){(errors.Length > 0 ? ": " + errors[0] : "")}");
}

Console.WriteLine($"\nserver round trip: {passed} passed, {failed} failed");
return failed == 0 ? 0 : 1;
