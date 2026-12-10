using System.Text.Json.Serialization;

namespace Dispensing.ByUnion;

// The cases are ordinary records. They know nothing about each other or about the union.
public sealed record Dispensed(string PrescriptionId, string Pharmacy, DateTimeOffset At);

public sealed record Rejected(string PrescriptionId, string Code, string Reason);

public sealed record ReferredToPrescriber(string PrescriptionId, string Question);

/// <summary>Exactly one of three things. The classifier tells the cases apart by property names when reading JSON.</summary>
[JsonUnion(TypeClassifier = typeof(JsonUnionTypeStructuralClassifier))]
public union DispenseOutcome(Dispensed, Rejected, ReferredToPrescriber);

public static class Decision
{
    public static DispenseOutcome Decide(Prescription rx, string pharmacy, DateTimeOffset at)
    {
        if (rx.Status == PrescriptionStatus.Cancelled) return new Rejected(rx.Id, "cancelled", "The prescription was cancelled.");
        if (rx.Status == PrescriptionStatus.Expired) return new Rejected(rx.Id, "expired", "The prescription has expired.");
        if (rx.AllergyConflict) return new Rejected(rx.Id, "allergy", $"Recorded allergy conflicts with {rx.Medication}.");
        if (rx.InteractionWith is { } other)
            return new ReferredToPrescriber(rx.Id, $"{rx.Medication} interacts with {other}. Confirm or change?");
        return new Dispensed(rx.Id, pharmacy, at);
    }
}

public static class Handlers
{
    public static (int Status, string Message) ToHttp(DispenseOutcome outcome) => outcome switch
    {
        Dispensed d => (200, $"Dispensed at {d.Pharmacy}."),
        Rejected r => (422, r.Reason),
        ReferredToPrescriber q => (202, $"Awaiting the prescriber: {q.Question}"),
        null => throw new InvalidOperationException("An outcome with no value reached the API layer."),
    };

    public static string ToTaskStatus(DispenseOutcome outcome) => outcome switch
    {
        Dispensed => "completed",
        Rejected => "rejected",
        ReferredToPrescriber => "on-hold",
        null => throw new InvalidOperationException("An outcome with no value cannot be mapped to a task status."),
    };

    /// <summary>The identifier every case carries. A union has no shared members, so reading it takes a switch.</summary>
    public static string PrescriptionId(DispenseOutcome outcome) => outcome switch
    {
        Dispensed d => d.PrescriptionId,
        Rejected r => r.PrescriptionId,
        ReferredToPrescriber q => q.PrescriptionId,
        null => throw new InvalidOperationException("An outcome with no value has no prescription."),
    };
}
