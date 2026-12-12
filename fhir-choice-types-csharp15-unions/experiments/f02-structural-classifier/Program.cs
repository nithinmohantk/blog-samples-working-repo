// Q: can the built-in structural classifier tell FHIR data types apart, so that no custom mapping is needed?
using System.Text.Json;
using System.Text.Json.Serialization;
using Fhir.Choice;

void Try(string label, Func<string> action)
{
    try { Console.WriteLine(label + ": " + action()); }
    catch (Exception ex) { Console.WriteLine(label + ": " + ex.GetType().Name + ": " + ex.Message.Split('\n')[0]); }
}
var options = new JsonSerializerOptions { PropertyNamingPolicy = JsonNamingPolicy.CamelCase, DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull };
string ReadComplex(string json) => JsonSerializer.Deserialize<Complex>(json, options).Value?.GetType().Name ?? "nothing";
string ReadPrimitive(string json) => JsonSerializer.Deserialize<Primitive>(json, options).Value?.GetType().Name ?? "nothing";

Try("1 complex types: a Quantity", () => ReadComplex("""{"value":72,"unit":"beats/minute"}"""));
Try("2 complex types: a Range", () => ReadComplex("""{"low":{"value":3.5},"high":{"value":5.1}}"""));
Try("3 complex types: a Period", () => ReadComplex("""{"start":"2026-11-01","end":"2026-11-07"}"""));
Try("4 complex types: a Quantity with only an extension", () => ReadComplex("""{"extension":[{"url":"http://example.org/x","valueString":"y"}]}"""));
Try("5 complex types: an empty object", () => ReadComplex("{}"));
Try("6 primitives: the string \"positive\"", () => ReadPrimitive("\"positive\""));
Try("7 primitives: the string \"14:30:00\"", () => ReadPrimitive("\"14:30:00\""));
Try("8 primitives: the string \"2026-11\"", () => ReadPrimitive("\"2026-11\""));
Try("9 primitives: true", () => ReadPrimitive("true"));
Try("10 primitives: 7", () => ReadPrimitive("7"));
Try("11 write a time", () => JsonSerializer.Serialize<Primitive>(new FhirTime("14:30:00"), options));

[JsonUnion(TypeClassifier = typeof(JsonUnionTypeStructuralClassifier))]
public union Complex(Quantity, Range, Ratio, Period, CodeableConcept);

[JsonUnion(TypeClassifier = typeof(JsonUnionTypeStructuralClassifier))]
public union Primitive(string, bool, int, FhirTime, FhirDateTime);
