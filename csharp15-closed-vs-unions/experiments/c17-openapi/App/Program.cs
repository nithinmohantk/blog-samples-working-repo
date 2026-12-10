// Q: what contract does ASP.NET Core publish for an endpoint that returns each shape?
using System.Text.Json.Serialization;

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddOpenApi();
var app = builder.Build();
app.MapOpenApi();
app.MapGet("/closed/{kind}", Named (string kind) => kind == "dispensed" ? new NamedDispensed("rx-1", "Main Street") : new NamedRejected("rx-1", "interaction"));
app.MapGet("/union/{kind}", Classified (string kind) => kind == "dispensed" ? new Dispensed("rx-1", "Main Street") : new Rejected("rx-1", "interaction"));
app.MapPost("/closed", (Named outcome) => outcome.GetType().Name);
app.MapPost("/union", (Classified outcome) => outcome.Value?.GetType().Name ?? "none");
app.Run();

[JsonPolymorphic(TypeDiscriminatorPropertyName = "kind")]
[JsonDerivedType(typeof(NamedDispensed), "dispensed")]
[JsonDerivedType(typeof(NamedRejected), "rejected")]
public closed record class Named(string PrescriptionId);
public sealed record NamedDispensed(string PrescriptionId, string Pharmacy) : Named(PrescriptionId);
public sealed record NamedRejected(string PrescriptionId, string Reason) : Named(PrescriptionId);

public sealed record Dispensed(string PrescriptionId, string Pharmacy);
public sealed record Rejected(string PrescriptionId, string Reason);
[JsonUnion(TypeClassifier = typeof(JsonUnionTypeStructuralClassifier))]
public union Classified(Dispensed, Rejected);
