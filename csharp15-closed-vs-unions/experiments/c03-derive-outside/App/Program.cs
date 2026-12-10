// Q: can another assembly add a case to a closed hierarchy? Expected: no.
using Lib;
Outcome outcome = new Expired("rx-1");
Console.WriteLine(outcome);

public sealed record Expired(string PrescriptionId) : Outcome(PrescriptionId);
