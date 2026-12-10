namespace Dispensing;

public enum PrescriptionStatus { Active, Cancelled, Expired }

/// <summary>A synthetic prescription, reduced to what the dispensing decision needs.</summary>
public sealed record Prescription(
    string Id, string Medication, PrescriptionStatus Status, bool AllergyConflict, string? InteractionWith);
