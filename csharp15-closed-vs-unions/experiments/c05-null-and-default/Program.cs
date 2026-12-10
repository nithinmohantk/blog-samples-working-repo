// Q: what reaches an exhaustive switch when there is no value? A closed base is a reference type; a union is a struct.
Outcome closed = null!;
try { Console.WriteLine("closed null: " + (closed switch { Dispensed => "dispensed", Rejected => "rejected" })); }
catch (Exception ex) { Console.WriteLine("closed null: " + ex.GetType().Name); }

Outcome? maybe = null;
Console.WriteLine("closed nullable with a null arm: " + (maybe switch { Dispensed => "dispensed", Rejected => "rejected", null => "nothing" }));

OutcomeU union = default;
try { Console.WriteLine("union default: " + (union switch { Dispensed => "dispensed", Rejected => "rejected" })); }
catch (Exception ex) { Console.WriteLine("union default: " + ex.GetType().Name); }
Console.WriteLine("union default with a null arm: " + (union switch { Dispensed => "dispensed", Rejected => "rejected", null => "nothing" }));
OutcomeU[] slots = new OutcomeU[2];
Console.WriteLine("new OutcomeU[2] holds values: " + string.Join(",", slots.Select(s => s.Value is null ? "none" : "some")));
Outcome[] refs = new Outcome[2];
Console.WriteLine("new Outcome[2] holds values: " + string.Join(",", refs.Select(s => s is null ? "none" : "some")));

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public sealed record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
public union OutcomeU(Dispensed, Rejected);
