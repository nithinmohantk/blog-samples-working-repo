// Q: does the source generator handle a union?
using System.Text.Json;
using System.Text.Json.Serialization;

Classified classified = new Rejected("rx-1", "interaction");
string json = JsonSerializer.Serialize(classified, Ctx.Default.Classified);
Console.WriteLine("write: " + json);
Console.WriteLine("read: " + JsonSerializer.Deserialize(json, Ctx.Default.Classified).Value);

public sealed record Dispensed(string PrescriptionId, string Pharmacy);
public sealed record Rejected(string PrescriptionId, string Reason);
[JsonUnion(TypeClassifier = typeof(JsonUnionTypeStructuralClassifier))]
public union Classified(Dispensed, Rejected);

[JsonSourceGenerationOptions(JsonSerializerDefaults.Web)]
[JsonSerializable(typeof(Classified))]
internal partial class Ctx : JsonSerializerContext;
