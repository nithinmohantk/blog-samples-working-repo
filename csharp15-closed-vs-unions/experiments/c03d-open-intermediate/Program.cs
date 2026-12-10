// Q: the intermediate level is abstract but NOT closed. Is a switch that lists only the leaves still exhaustive?
Outcome outcome = new ClinicalRejection("rx-1", "allergy");
Console.WriteLine("leaves only: " + (outcome switch { Dispensed => "dispensed", ClinicalRejection => "clinical", AdministrativeRejection => "administrative" }));

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public abstract record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
public sealed record ClinicalRejection(string PrescriptionId, string Reason) : Rejected(PrescriptionId, Reason);
public sealed record AdministrativeRejection(string PrescriptionId, string Reason) : Rejected(PrescriptionId, Reason);
