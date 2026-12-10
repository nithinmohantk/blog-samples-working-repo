// Q: can a union declare its own state, the way a closed base can? Expected: no.
OutcomeU union = new RejectedU("rx-1", "interaction");
Console.WriteLine(union.RecordedAt);

public sealed record DispensedU(string PrescriptionId, string Pharmacy);
public sealed record RejectedU(string PrescriptionId, string Reason);
public union OutcomeU(DispensedU, RejectedU)
{
    public DateTimeOffset RecordedAt { get; init; }
}
