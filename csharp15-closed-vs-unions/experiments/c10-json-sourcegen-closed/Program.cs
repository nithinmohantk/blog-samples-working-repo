// Q: does the System.Text.Json source generator (needed for Native AOT and trimming) handle a closed hierarchy?
using System.Text.Json;
using System.Text.Json.Serialization;

Named named = new NamedRejected("rx-1", "interaction");
string json = JsonSerializer.Serialize(named, Ctx.Default.Named);
Console.WriteLine("write: " + json);
Console.WriteLine("read: " + JsonSerializer.Deserialize(json, Ctx.Default.Named));

[JsonPolymorphic(TypeDiscriminatorPropertyName = "kind")]
[JsonDerivedType(typeof(NamedDispensed), "dispensed")]
[JsonDerivedType(typeof(NamedRejected), "rejected")]
public closed record class Named(string PrescriptionId);
public sealed record NamedDispensed(string PrescriptionId, string Pharmacy) : Named(PrescriptionId);
public sealed record NamedRejected(string PrescriptionId, string Reason) : Named(PrescriptionId);

[JsonSourceGenerationOptions(JsonSerializerDefaults.Web)]
[JsonSerializable(typeof(Named))]
internal partial class Ctx : JsonSerializerContext;
