using System.Text.Json.Serialization;

namespace Dispensing.ByClosed;

/// <summary>
/// The same three outcomes as a closed hierarchy. The base owns what every case shares, and the wire names
/// of the cases are fixed here, not derived from the C# type names.
/// </summary>
[JsonPolymorphic(TypeDiscriminatorPropertyName = "kind")]
[JsonDerivedType(typeof(Dispensed), "dispensed")]
[JsonDerivedType(typeof(Rejected), "rejected")]
[JsonDerivedType(typeof(ReferredToPrescriber), "referred")]
public closed record class DispenseOutcome(string PrescriptionId)
{
    /// <summary>The status a FHIR Task tracking this dispense would move to. Each case must answer.</summary>
    [JsonIgnore]
    public abstract string TaskStatus { get; }
}

public sealed record Dispensed(string PrescriptionId, string Pharmacy, DateTimeOffset At) : DispenseOutcome(PrescriptionId)
{
    [JsonIgnore] public override string TaskStatus => "completed";
}

public sealed record Rejected(string PrescriptionId, string Code, string Reason) : DispenseOutcome(PrescriptionId)
{
    [JsonIgnore] public override string TaskStatus => "rejected";
}

public sealed record ReferredToPrescriber(string PrescriptionId, string Question) : DispenseOutcome(PrescriptionId)
{
    [JsonIgnore] public override string TaskStatus => "on-hold";
}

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
    // No default arm: the compiler knows the three direct descendants.
    public static (int Status, string Message) ToHttp(DispenseOutcome outcome) => outcome switch
    {
        Dispensed d => (200, $"Dispensed at {d.Pharmacy}."),
        Rejected r => (422, r.Reason),
        ReferredToPrescriber q => (202, $"Awaiting the prescriber: {q.Question}"),
    };

    // Shared behaviour needs no switch at all.
    public static string ToTaskStatus(DispenseOutcome outcome) => outcome.TaskStatus;

    public static string PrescriptionId(DispenseOutcome outcome) => outcome.PrescriptionId;
}
