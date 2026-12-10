// Q: how do the two shapes behave as values in logs, sets and comparisons?
Outcome c1 = new Rejected("rx-1", "interaction"), c2 = new Rejected("rx-1", "interaction");
Console.WriteLine("closed ==: " + (c1 == c2) + "; in a HashSet: " + new HashSet<Outcome> { c1, c2 }.Count);
Console.WriteLine("closed ToString: " + c1);
Console.WriteLine("closed with-expression: " + (c1 with { PrescriptionId = "rx-2" }));

OutcomeU u1 = new RejectedU("rx-1", "interaction"), u2 = new RejectedU("rx-1", "interaction");
Console.WriteLine("union Equals: " + u1.Equals(u2) + "; in a HashSet: " + new HashSet<OutcomeU> { u1, u2 }.Count);
Console.WriteLine("union ToString: " + u1);
Console.WriteLine("union Value.ToString: " + u1.Value);

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public sealed record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
public sealed record DispensedU(string PrescriptionId, string Pharmacy);
public sealed record RejectedU(string PrescriptionId, string Reason);
public union OutcomeU(DispensedU, RejectedU);
