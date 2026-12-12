// Q: what does System.Text.Json do with a union-typed property when nothing is configured for FHIR?
using System.Text.Json;
using Fhir.Choice;

void Try(string label, Func<string> action)
{
    try { Console.WriteLine(label + ": " + action()); }
    catch (Exception ex) { Console.WriteLine(label + ": " + ex.GetType().Name + ": " + ex.Message.Split('\n')[0]); }
}
JsonSerializerOptions plain = FhirJson.Create(expandChoices: false);
var observation = new Observation { Status = "final", Value = new Quantity { Value = 72m, Unit = "beats/minute" } };

string written = "";
Try("1 write an Observation holding a Quantity", () => written = JsonSerializer.Serialize(observation, plain));
Try("2 write one holding a string", () => JsonSerializer.Serialize(new Observation { Status = "final", Value = "positive" }, plain));
Try("3 read its own output back", () =>
    JsonSerializer.Deserialize<Observation>(written, plain)!.Value?.Value?.GetType().Name ?? "no value");
Try("4 read FHIR JSON (valueQuantity)", () =>
{
    Observation o = JsonSerializer.Deserialize<Observation>("""{"resourceType":"Observation","status":"final","valueQuantity":{"value":72,"unit":"beats/minute"}}""", plain)!;
    return $"union holds: {o.Value?.Value?.GetType().Name ?? "nothing"}; valueQuantity kept as an unknown property: {o.Other?.ContainsKey("valueQuantity") ?? false}";
});
Try("5 read a string under the plain name", () =>
    JsonSerializer.Deserialize<Observation>("""{"resourceType":"Observation","value":"positive"}""", plain)!.Value?.Value?.GetType().Name ?? "no value");
