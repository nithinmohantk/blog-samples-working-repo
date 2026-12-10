// Q: the same questions for a union.
using System.Text.Json;
using System.Text.Json.Serialization;

void Try(string label, Func<string> action)
{
    try { Console.WriteLine(label + ": " + action()); }
    catch (Exception ex) { Console.WriteLine(label + ": " + ex.GetType().Name + ": " + ex.Message.Split('\n')[0]); }
}
var web = new JsonSerializerOptions(JsonSerializerDefaults.Web);

Bare bare = new Rejected("rx-1", "interaction");
Try("1 no setup, write", () => JsonSerializer.Serialize(bare, web));
Try("2 no setup, read", () => JsonSerializer.Deserialize<Bare>("""{"prescriptionId":"rx-1","reason":"interaction"}""", web).Value!.ToString()!);

Classified classified = new Rejected("rx-1", "interaction");
Try("3 structural classifier, write", () => JsonSerializer.Serialize(classified, web));
Try("4 structural classifier, read", () => JsonSerializer.Deserialize<Classified>("""{"prescriptionId":"rx-1","reason":"interaction"}""", web).Value!.ToString()!);
Try("5 structural classifier, a shape no case has", () => JsonSerializer.Deserialize<Classified>("""{"prescriptionId":"rx-1","expiredOn":"2026-10-01"}""", web).Value!.ToString()!);
Try("6 structural classifier, only the shared property", () => JsonSerializer.Deserialize<Classified>("""{"prescriptionId":"rx-1"}""", web).Value?.ToString() ?? "default union");
Try("7 structural classifier, an extra unknown property", () => JsonSerializer.Deserialize<Classified>("""{"prescriptionId":"rx-1","reason":"interaction","note":"x"}""", web).Value!.ToString()!);
Try("8 structural classifier, a list", () => JsonSerializer.Serialize(new Classified[] { new Dispensed("rx-2", "Main Street"), classified }, web));
Try("9 a case later gains an optional property another case already has", () =>
    JsonSerializer.Deserialize<Overlap>("""{"prescriptionId":"rx-1","reason":"interaction"}""", web).Value!.ToString()!);

public sealed record Dispensed(string PrescriptionId, string Pharmacy);
public sealed record Rejected(string PrescriptionId, string Reason);
public union Bare(Dispensed, Rejected);
[JsonUnion(TypeClassifier = typeof(JsonUnionTypeStructuralClassifier))]
public union Classified(Dispensed, Rejected);

// Version 2 of Dispensed gains an optional Reason ("why this pharmacy"). Rejected already has Reason.
public sealed record DispensedV2(string PrescriptionId, string Pharmacy, string? Reason = null);
[JsonUnion(TypeClassifier = typeof(JsonUnionTypeStructuralClassifier))]
public union Overlap(DispensedV2, Rejected);
