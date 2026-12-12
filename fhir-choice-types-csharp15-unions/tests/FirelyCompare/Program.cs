// Reads the resources the Corpus program extracted with the Firely .NET SDK and compares which type each
// choice element holds. This project does not reference the sample library: it is an independent reader.
// Usage: FirelyCompare <corpus-resources.jsonl>
using System.Reflection;
using System.Text.Json;
using Hl7.Fhir.Model;
using Hl7.Fhir.Serialization;

// How the SDK models the same element.
foreach (var (type, name) in new[] { (typeof(Observation), "Value"), (typeof(MedicationRequest), "Medication") })
{
    PropertyInfo property = type.GetProperty(name)!;
    Console.WriteLine($"{type.Name}.{name}: declared type {property.PropertyType.Name}");
    foreach (CustomAttributeData attribute in property.GetCustomAttributesData())
    {
        string arguments = string.Join(", ", attribute.ConstructorArguments.Select(Show).Concat(attribute.NamedArguments.Select(a => a.MemberName + "=" + Show(a.TypedValue))));
        Console.WriteLine($"  [{attribute.AttributeType.Name}({arguments})]");
    }
}
static string Show(CustomAttributeTypedArgument argument) => argument.Value switch
{
    Type t => t.Name,
    IEnumerable<CustomAttributeTypedArgument> many => "[" + string.Join(", ", many.Select(Show)) + "]",
    var other => other?.ToString() ?? "null",
};
Console.WriteLine("SDK assembly: " + typeof(Observation).Assembly.GetName().Name + " " +
    typeof(Observation).Assembly.GetCustomAttribute<AssemblyInformationalVersionAttribute>()?.InformationalVersion.Split('+')[0]);

JsonSerializerOptions options = new JsonSerializerOptions().ForFhir(ModelInfo.ModelInspector);
int total = 0, agree = 0, disagree = 0, sdkErrors = 0;
var differences = new List<string>();
foreach (string line in File.ReadLines(args[0]))
{
    using JsonDocument document = JsonDocument.Parse(line);
    string where = document.RootElement.GetProperty("where").GetString()!;
    string kind = document.RootElement.GetProperty("kind").GetString()!;
    string? expected = document.RootElement.GetProperty("heldType").GetString();
    string json = document.RootElement.GetProperty("json").GetString()!;
    total++;

    Resource? resource;
    try
    {
        resource = kind == "Observation"
            ? JsonSerializer.Deserialize<Observation>(json, options)
            : JsonSerializer.Deserialize<MedicationRequest>(json, options);
    }
    catch (DeserializationFailedException ex)
    {
        // The SDK validates while it reads. It still hands back what it parsed.
        sdkErrors++;
        if (sdkErrors <= 8) Console.WriteLine($"  SDK validation error in {where}: {ex.Message.Split('\n')[0]}");
        resource = ex.PartialResult as Resource;
    }

    string? actual = resource switch
    {
        Observation o => o.Value?.TypeName,
        MedicationRequest m => m.Medication?.TypeName,
        _ => "(not parsed)",
    };
    if (actual == expected) agree++;
    else { disagree++; differences.Add($"{where}: sample says {expected ?? "(none)"}, SDK says {actual ?? "(none)"}"); }
}
Console.WriteLine($"resources compared: {total}; same type in both readers: {agree}; different: {disagree}; resources the SDK reported validation errors on: {sdkErrors}");
foreach (string difference in differences.Take(15)) Console.WriteLine("  " + difference);
return disagree == 0 ? 0 : 1;
