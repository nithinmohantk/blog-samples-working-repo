// Q: does the choice mapping work with the System.Text.Json source generator (needed for trimming and Native AOT)?
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.Json.Serialization.Metadata;
using Fhir.Choice;

void Try(string label, Func<string> action)
{
    try { Console.WriteLine(label + ": " + action()); }
    catch (Exception ex) { Console.WriteLine(label + ": " + ex.GetType().Name + ": " + ex.Message.Split('\n')[0]); }
}
var options = new JsonSerializerOptions
{
    PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    TypeInfoResolver = FhirContext.Default.WithAddedModifier(FhirJson.ExpandChoices),
};

Try("1 write a Quantity", () => JsonSerializer.Serialize(new Observation { Status = "final", Value = new Quantity { Value = 72m, Unit = "beats/minute" } }, options));
Try("2 write a boolean", () => JsonSerializer.Serialize(new Observation { Status = "final", Value = false }, options));
Try("3 write a time", () => JsonSerializer.Serialize(new Observation { Status = "final", Value = new FhirTime("14:30:00") }, options));
Try("4 read a Quantity", () =>
    JsonSerializer.Deserialize<Observation>("""{"resourceType":"Observation","valueQuantity":{"value":72.50}}""", options)!.Value?.Value?.GetType().Name ?? "nothing");
Try("5 read an integer", () =>
    JsonSerializer.Deserialize<Observation>("""{"resourceType":"Observation","valueInteger":7}""", options)!.Value?.Value?.GetType().Name ?? "nothing");
Try("6 two value[x]", () =>
    JsonSerializer.Deserialize<Observation>("""{"resourceType":"Observation","valueInteger":7,"valueString":"x"}""", options)!.Value?.Value?.GetType().Name ?? "nothing");

[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull)]
[JsonSerializable(typeof(Observation))]
[JsonSerializable(typeof(MedicationRequest))]
[JsonSerializable(typeof(bool?))]
[JsonSerializable(typeof(int?))]
[JsonSerializable(typeof(FhirTime?))]
[JsonSerializable(typeof(FhirDateTime?))]
[JsonSerializable(typeof(string))]
public partial class FhirContext : JsonSerializerContext;
