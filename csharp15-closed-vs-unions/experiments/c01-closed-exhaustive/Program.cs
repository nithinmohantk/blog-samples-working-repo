// Q: does a switch over a closed hierarchy need a default arm, and what does the base look like at run time?
Outcome outcome = new Rejected("rx-1", "interaction");
Console.WriteLine(outcome switch { Dispensed d => "dispensed at " + d.Pharmacy, Rejected r => "rejected: " + r.Reason, Referred q => "referred: " + q.Question });
Console.WriteLine("IsAbstract=" + typeof(Outcome).IsAbstract + " IsSealed=" + typeof(Outcome).IsSealed);
Console.WriteLine("shared member, no switch: " + outcome.PrescriptionId);

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public sealed record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
public sealed record Referred(string PrescriptionId, string Question) : Outcome(PrescriptionId);
