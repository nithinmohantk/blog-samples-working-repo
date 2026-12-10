// Q: what does System.Text.Json write and read for a closed hierarchy, with no setup, with inference, and with named cases?
using System.Text.Json;
using System.Text.Json.Serialization;

void Try(string label, Func<string> action)
{
    try { Console.WriteLine(label + ": " + action()); }
    catch (Exception ex) { Console.WriteLine(label + ": " + ex.GetType().Name + ": " + ex.Message.Split('\n')[0]); }
}

var web = new JsonSerializerOptions(JsonSerializerDefaults.Web);
var inferred = new JsonSerializerOptions(JsonSerializerDefaults.Web) { InferClosedTypePolymorphism = true };
var outOfOrder = new JsonSerializerOptions(JsonSerializerDefaults.Web) { AllowOutOfOrderMetadataProperties = true };

Plain plain = new PlainRejected("rx-1", "interaction");
Try("1 no setup, write as the base type", () => JsonSerializer.Serialize(plain, web));
Try("2 no setup, write as object", () => JsonSerializer.Serialize<object>(plain, web));
Try("3 no setup, read as the base type", () => JsonSerializer.Deserialize<Plain>("""{"prescriptionId":"rx-1","reason":"interaction"}""", web)!.ToString());
string inferredJson = "";
Try("4 inferred, write", () => inferredJson = JsonSerializer.Serialize(plain, inferred));
Try("5 inferred, read back", () => JsonSerializer.Deserialize<Plain>(inferredJson, inferred)!.ToString());

Named named = new NamedRejected("rx-1", "interaction");
string namedJson = "";
Try("6 named cases, write", () => namedJson = JsonSerializer.Serialize(named, web));
Try("7 named cases, read back", () => JsonSerializer.Deserialize<Named>(namedJson, web)!.ToString());
Try("8 named cases, unknown kind", () => JsonSerializer.Deserialize<Named>("""{"kind":"expired","prescriptionId":"rx-1"}""", web)!.ToString());
Try("9 named cases, no kind", () => JsonSerializer.Deserialize<Named>("""{"prescriptionId":"rx-1","reason":"interaction"}""", web)!.ToString());
Try("10 named cases, kind not first", () => JsonSerializer.Deserialize<Named>("""{"prescriptionId":"rx-1","kind":"rejected","reason":"interaction"}""", web)!.ToString());
Try("11 named cases, kind not first, out-of-order allowed", () => JsonSerializer.Deserialize<Named>("""{"prescriptionId":"rx-1","kind":"rejected","reason":"interaction"}""", outOfOrder)!.ToString());
Try("12 named cases, a list", () => JsonSerializer.Serialize(new Named[] { new NamedDispensed("rx-2", "Main Street"), named }, web));
Try("13 named cases, written from a variable typed as the case", () => JsonSerializer.Serialize(new NamedRejected("rx-1", "interaction"), web));

public closed record class Plain(string PrescriptionId);
public sealed record PlainDispensed(string PrescriptionId, string Pharmacy) : Plain(PrescriptionId);
public sealed record PlainRejected(string PrescriptionId, string Reason) : Plain(PrescriptionId);

[JsonPolymorphic(TypeDiscriminatorPropertyName = "kind")]
[JsonDerivedType(typeof(NamedDispensed), "dispensed")]
[JsonDerivedType(typeof(NamedRejected), "rejected")]
public closed record class Named(string PrescriptionId);
public sealed record NamedDispensed(string PrescriptionId, string Pharmacy) : Named(PrescriptionId);
public sealed record NamedRejected(string PrescriptionId, string Reason) : Named(PrescriptionId);
