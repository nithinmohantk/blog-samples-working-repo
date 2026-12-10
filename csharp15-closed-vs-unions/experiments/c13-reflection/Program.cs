// Q: what can a tool (an OpenAPI generator, a serializer, a mapper) discover about each shape at run time?
using System.Reflection;

void Describe(Type type)
{
    Console.WriteLine(type.Name + ": IsAbstract=" + type.IsAbstract + " IsValueType=" + type.IsValueType + " base=" + type.BaseType?.Name);
    foreach (var attribute in type.GetCustomAttributesData())
        Console.WriteLine("  attribute " + attribute.AttributeType.FullName + "(" + string.Join(", ", attribute.ConstructorArguments.Select(a => a.Value is Type t ? t.Name : a.Value?.ToString())) + ")");
    Console.WriteLine("  interfaces: " + string.Join(", ", type.GetInterfaces().Select(i => i.Name).Where(n => !n.StartsWith("IEquatable"))));
    Console.WriteLine("  public constructors: " + string.Join(" | ", type.GetConstructors().Select(c => "(" + string.Join(", ", c.GetParameters().Select(p => p.ParameterType.Name)) + ")")));
    Console.WriteLine("  non-public constructors: " + type.GetConstructors(BindingFlags.NonPublic | BindingFlags.Instance).Length);
}

Describe(typeof(Outcome));
Describe(typeof(OutcomeU));
var derived = typeof(Outcome).Assembly.GetTypes().Where(t => t.BaseType == typeof(Outcome)).Select(t => t.Name);
Console.WriteLine("closed cases found by scanning the assembly: " + string.Join(", ", derived));
Console.WriteLine("types in System.Runtime.CompilerServices with 'Closed' or 'Union' in the name: " +
    string.Join(", ", typeof(object).Assembly.GetTypes().Where(t => t.Namespace == "System.Runtime.CompilerServices" && (t.Name.Contains("Closed") || t.Name.Contains("Union"))).Select(t => t.Name)));

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public sealed record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
public sealed record DispensedU(string PrescriptionId, string Pharmacy);
public sealed record RejectedU(string PrescriptionId, string Reason);
public union OutcomeU(DispensedU, RejectedU);
