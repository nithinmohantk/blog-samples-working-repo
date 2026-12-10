// Q: where can data and behaviour common to all cases live?
Outcome closed = new Rejected("rx-1", "interaction");
Console.WriteLine("closed: id=" + closed.PrescriptionId + " audit=" + closed.AuditLine() + " at=" + closed.RecordedAt.Year);

OutcomeU union = new RejectedU("rx-1", "interaction");
Console.WriteLine("union member declared in the union body: " + union.PrescriptionId);

public closed record class Outcome(string PrescriptionId)
{
    public DateTimeOffset RecordedAt { get; init; } = new(2026, 11, 2, 9, 30, 0, TimeSpan.Zero);
    public virtual string AuditLine() => $"{PrescriptionId} {GetType().Name.ToLowerInvariant()}";
}
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId)
{
    public override string AuditLine() => base.AuditLine() + " pharmacy=" + Pharmacy;
}
public sealed record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);

public sealed record DispensedU(string PrescriptionId, string Pharmacy);
public sealed record RejectedU(string PrescriptionId, string Reason);
public union OutcomeU(DispensedU, RejectedU)
{
    public string PrescriptionId => this switch { DispensedU d => d.PrescriptionId, RejectedU r => r.PrescriptionId, null => "" };
}
