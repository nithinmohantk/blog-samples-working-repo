// Q: can a C# 14 project, whose compiler mode does not know `closed`, derive from the closed base?
using Lib;
Outcome outcome = new Expired("rx-1");
Console.WriteLine("derived from a closed class in C# 14: " + outcome.GetType().Name);
public sealed record Expired(string PrescriptionId) : Outcome(PrescriptionId);
