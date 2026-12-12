// Round-trips every Observation and MedicationRequest in the official FHIR R4 example set through the model.
// Usage: Corpus <examples-json.zip or its URL> <output directory>
using System.IO.Compression;
using System.Text.Json;
using System.Text.Json.Nodes;
using Fhir.Choice;

string source = args.Length > 0 ? args[0] : "https://hl7.org/fhir/R4/examples-json.zip";
string output = args.Length > 1 ? args[1] : ".";
Directory.CreateDirectory(output);

string zipPath = source;
if (source.StartsWith("http", StringComparison.OrdinalIgnoreCase))
{
    zipPath = Path.Combine(output, "examples-json.zip");
    if (!File.Exists(zipPath))
    {
        using var http = new HttpClient { Timeout = TimeSpan.FromMinutes(10) };
        http.DefaultRequestHeaders.UserAgent.ParseAdd("fhir-choice-types-sample/1.0");
        await using var download = await http.GetStreamAsync(source);
        await using var file = File.Create(zipPath);
        await download.CopyToAsync(file);
    }
}
Console.WriteLine($"example set: {new FileInfo(zipPath).Length:N0} bytes");

var resources = new List<(string Where, JsonObject Resource)>();
int files = 0, unreadable = 0;
using (ZipArchive zip = ZipFile.OpenRead(zipPath))
{
    foreach (ZipArchiveEntry entry in zip.Entries.Where(e => e.FullName.EndsWith(".json", StringComparison.OrdinalIgnoreCase)))
    {
        files++;
        JsonNode? root;
        try
        {
            using Stream stream = entry.Open();
            root = JsonNode.Parse(stream);
        }
        catch (JsonException) { unreadable++; continue; }
        Collect(root, entry.FullName, resources);
    }
}
Console.WriteLine($"files read: {files} ({unreadable} not parseable as JSON)");

// A resource sits at the top of a file, in Bundle.entry.resource, or in contained. Other objects can carry a
// resourceType property without being resources (ExampleScenario.instance does), so only those places count.
static void Collect(JsonNode? node, string where, List<(string, JsonObject)> found, bool resourcePosition = true)
{
    switch (node)
    {
        case JsonObject obj:
            if (resourcePosition && obj["resourceType"] is JsonValue type && type.TryGetValue(out string? name)
                && name is "Observation" or "MedicationRequest")
                found.Add((where, obj));
            foreach (var (key, child) in obj)
                Collect(child, where + "/" + key, found, resourcePosition: key is "resource" or "contained");
            break;
        case JsonArray array:
            for (int i = 0; i < array.Count; i++) Collect(array[i], where + "[" + i + "]", found, resourcePosition);
            break;
    }
}

var tally = new SortedDictionary<string, int>();
var componentTally = new SortedDictionary<string, int>();
var medicationTally = new SortedDictionary<string, int>();
var problems = new List<string>();
int observations = 0, requests = 0, identical = 0, numberTextOnly = 0, different = 0, failedToRead = 0;
int primitiveExtensions = 0, extensionOnlyValues = 0;
var withoutMedication = new List<string>();
int numbers = 0, notADecimal = 0, changedByDecimal = 0;
var numberExamples = new List<string>();
// How many JSON numbers in these resources would a System.Decimal property have changed or refused?
void CountNumbers(JsonNode? node)
{
    switch (node)
    {
        case JsonObject obj: foreach (var (_, child) in obj) CountNumbers(child); break;
        case JsonArray array: foreach (JsonNode? child in array) CountNumbers(child); break;
        case JsonValue value when value.GetValueKind() == JsonValueKind.Number:
            numbers++;
            string text = value.ToJsonString();
            if (!decimal.TryParse(text, System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out decimal parsed))
            {
                notADecimal++;
                if (numberExamples.Count < 6) numberExamples.Add(text + " (outside System.Decimal)");
            }
            else if (parsed.ToString(System.Globalization.CultureInfo.InvariantCulture) != text)
            {
                changedByDecimal++;
                if (numberExamples.Count < 6) numberExamples.Add(text + " (would be written as " + parsed.ToString(System.Globalization.CultureInfo.InvariantCulture) + ")");
            }
            break;
    }
}
await using var lines = new StreamWriter(Path.Combine(output, "corpus-resources.jsonl"));

foreach (var (where, resource) in resources)
{
    string original = resource.ToJsonString();
    string kind = resource["resourceType"]!.GetValue<string>();
    string written;
    string? heldType;
    try
    {
        if (kind == "Observation")
        {
            observations++;
            Observation o = FhirJson.Read<Observation>(original);
            heldType = Describe.TypeName(o.Value?.Value);
            Count(tally, heldType ?? "(none)");
            foreach (ObservationComponent component in o.Component ?? [])
                Count(componentTally, Describe.TypeName(component.Value?.Value) ?? "(none)");
            written = FhirJson.Write(o);
        }
        else
        {
            requests++;
            MedicationRequest m = FhirJson.Read<MedicationRequest>(original);
            heldType = Describe.TypeName(m.Medication?.Value);
            Count(medicationTally, heldType ?? "(none)");
            written = FhirJson.Write(m);
        }
    }
    catch (Exception ex)
    {
        failedToRead++;
        problems.Add($"{where}: {ex.GetType().Name}: {ex.Message.Split('\n')[0]}");
        continue;
    }

    string prefix = kind == "Observation" ? "_value" : "_medication";
    foreach (var (key, _) in resource.Where(p => p.Key.StartsWith(prefix)))
    {
        primitiveExtensions++;
        if (!resource.ContainsKey(key[1..])) extensionOnlyValues++;
    }

    lines.WriteLine(JsonSerializer.Serialize(new { where, kind, heldType, json = original }));
    if (kind == "MedicationRequest" && heldType is null) withoutMedication.Add(where);
    CountNumbers(resource);

    string? difference = Compare(JsonNode.Parse(original), JsonNode.Parse(written), "$", out bool onlyNumberText);
    if (difference is null) identical++;
    else if (onlyNumberText) { numberTextOnly++; problems.Add($"{where}: number text changed: {difference}"); }
    else { different++; problems.Add($"{where}: {difference}"); }
}

static void Count(SortedDictionary<string, int> tally, string key) => tally[key] = tally.TryGetValue(key, out int count) ? count + 1 : 1;

// Strict comparison: property order is ignored, everything else must match, and numbers must match as text
// (6.3 and 6.30 are different FHIR values).
static string? Compare(JsonNode? a, JsonNode? b, string path, out bool onlyNumberText)
{
    onlyNumberText = false;
    switch (a, b)
    {
        case (null, null): return null;
        case (JsonObject x, JsonObject y):
            foreach (var (key, value) in x)
            {
                if (!y.ContainsKey(key)) return $"{path}.{key} is missing after the round trip";
                if (Compare(value, y[key], path + "." + key, out onlyNumberText) is { } inner) return inner;
            }
            foreach (var (key, _) in y)
                if (!x.ContainsKey(key)) return $"{path}.{key} appeared after the round trip";
            return null;
        case (JsonArray x, JsonArray y):
            if (x.Count != y.Count) return $"{path} has {y.Count} items after the round trip, {x.Count} before";
            for (int i = 0; i < x.Count; i++)
                if (Compare(x[i], y[i], $"{path}[{i}]", out onlyNumberText) is { } inner) return inner;
            return null;
        case (JsonValue x, JsonValue y):
            string before = x.ToJsonString(), after = y.ToJsonString();
            if (before == after) return null;
            onlyNumberText = x.GetValueKind() == JsonValueKind.Number && y.GetValueKind() == JsonValueKind.Number;
            return $"{path}: {before} became {after}";
        default:
            return $"{path}: {a?.GetValueKind().ToString() ?? "null"} became {b?.GetValueKind().ToString() ?? "null"}";
    }
}

Console.WriteLine($"Observation resources: {observations}; MedicationRequest resources: {requests}");
Console.WriteLine($"round trip identical: {identical}; number text changed only: {numberTextOnly}; different: {different}; could not be read: {failedToRead}");
Console.WriteLine("Observation.value[x] by type: " + string.Join(", ", tally.Select(t => $"{t.Key} {t.Value}")));
Console.WriteLine("Observation.component.value[x] by type: " + string.Join(", ", componentTally.Select(t => $"{t.Key} {t.Value}")));
Console.WriteLine("MedicationRequest.medication[x] by type: " + string.Join(", ", medicationTally.Select(t => $"{t.Key} {t.Value}")));
Console.WriteLine($"primitive extensions on the choice (_value..., _medication...): {primitiveExtensions}; of those with no value beside them: {extensionOnlyValues}");
Console.WriteLine($"JSON numbers in these resources: {numbers}; outside System.Decimal: {notADecimal}; changed by a System.Decimal round trip: {changedByDecimal}");
foreach (string example in numberExamples) Console.WriteLine("  " + example);
Console.WriteLine($"MedicationRequest resources with no medication[x]: {withoutMedication.Count}");
foreach (string where in withoutMedication.Take(8)) Console.WriteLine("  " + where);
foreach (string problem in problems.Take(25)) Console.WriteLine("  " + problem);
if (problems.Count > 25) Console.WriteLine($"  ... and {problems.Count - 25} more");
return different == 0 && failedToRead == 0 ? 0 : 1;
