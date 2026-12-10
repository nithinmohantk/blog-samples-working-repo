// Q: what does the compiler say when a switch misses a case, in each shape?
Outcome closed = new Rejected("rx-1", "interaction");
Console.WriteLine(closed switch { Dispensed => "dispensed", Rejected => "rejected" });
OutcomeU union = new Rejected("rx-1", "interaction");
Console.WriteLine(union switch { Dispensed => "dispensed", Rejected => "rejected" });

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public sealed record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
public sealed record Referred(string PrescriptionId, string Question) : Outcome(PrescriptionId);
public sealed record A(string X);
public union OutcomeU(Dispensed, Rejected, A);
