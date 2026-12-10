namespace Lib;
public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
// Not sealed and not closed: other assemblies may derive from this one.
public record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);

public static class Api
{
    public static string Describe(Outcome outcome) => outcome switch { Dispensed => "dispensed", Rejected r => "rejected: " + r.Reason };
}
