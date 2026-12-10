// Q: and with the cases inferred from the closed hierarchy instead of listed?
using System.Text.Json;
using System.Text.Json.Serialization;

Plain plain = new PlainRejected("rx-1", "interaction");
string json = JsonSerializer.Serialize(plain, Ctx.Default.Plain);
Console.WriteLine("write: " + json);
Console.WriteLine("read: " + JsonSerializer.Deserialize(json, Ctx.Default.Plain));

public closed record class Plain(string PrescriptionId);
public sealed record PlainDispensed(string PrescriptionId, string Pharmacy) : Plain(PrescriptionId);
public sealed record PlainRejected(string PrescriptionId, string Reason) : Plain(PrescriptionId);

[JsonSourceGenerationOptions(JsonSerializerDefaults.Web, InferClosedTypePolymorphism = true)]
[JsonSerializable(typeof(Plain))]
internal partial class Ctx : JsonSerializerContext;
