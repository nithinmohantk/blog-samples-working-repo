// Q: with a closed intermediate level, is a switch that lists only the leaves exhaustive? And one that lists the intermediate?
Outcome outcome = new ClinicalRejection("rx-1", "allergy");
Console.WriteLine("leaves only: " + (outcome switch { Dispensed => "dispensed", ClinicalRejection => "clinical", AdministrativeRejection => "administrative" }));
Console.WriteLine("intermediate: " + (outcome switch { Dispensed => "dispensed", Rejected => "rejected" }));

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public closed record class Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
public sealed record ClinicalRejection(string PrescriptionId, string Reason) : Rejected(PrescriptionId, Reason);
public sealed record AdministrativeRejection(string PrescriptionId, string Reason) : Rejected(PrescriptionId, Reason);
