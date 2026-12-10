// Q: a case of a closed hierarchy is left unsealed. Can another assembly derive from that case, and what does the library's switch do with it?
using Lib;
Outcome outcome = new SoftRejected("rx-1", "stock", DateTimeOffset.UnixEpoch);
Console.WriteLine("library switch sees: " + Api.Describe(outcome));
Console.WriteLine("actual type: " + outcome.GetType().Name);

public sealed record SoftRejected(string PrescriptionId, string Reason, DateTimeOffset RetryAfter) : Rejected(PrescriptionId, Reason);
