using System.Text.Json;
using Dispensing;
using U = Dispensing.ByUnion;
using C = Dispensing.ByClosed;

// Usage: SelfTest <output directory>. Writes union.jsonl and closed.jsonl for the Python consumer.
string outDir = args.Length > 0 ? args[0] : ".";
Directory.CreateDirectory(outDir);
int passed = 0, failed = 0;
void Check(string name, bool ok, string detail = "")
{
    if (ok) passed++; else failed++;
    Console.WriteLine($"{(ok ? "PASS" : "FAIL")}  {name}{(detail.Length > 0 ? "  [" + detail + "]" : "")}");
}

var at = new DateTimeOffset(2026, 11, 2, 9, 30, 0, TimeSpan.Zero);
Prescription[] cases =
[
    new("rx-1001", "amoxicillin 500 mg", PrescriptionStatus.Active, false, null),
    new("rx-1002", "warfarin 3 mg", PrescriptionStatus.Active, false, "clarithromycin"),
    new("rx-1003", "penicillin V 250 mg", PrescriptionStatus.Active, true, null),
    new("rx-1004", "atorvastatin 20 mg", PrescriptionStatus.Cancelled, false, null),
    new("rx-1005", "metformin 500 mg", PrescriptionStatus.Expired, false, null),
];
var web = new JsonSerializerOptions(JsonSerializerDefaults.Web);
var unionLines = new List<string>();
var closedLines = new List<string>();

foreach (var rx in cases)
{
    U.DispenseOutcome u = U.Decision.Decide(rx, "Main Street Pharmacy", at);
    C.DispenseOutcome c = C.Decision.Decide(rx, "Main Street Pharmacy", at);

    Check($"{rx.Id}: same HTTP mapping", U.Handlers.ToHttp(u) == C.Handlers.ToHttp(c), U.Handlers.ToHttp(u).ToString());
    Check($"{rx.Id}: same task status", U.Handlers.ToTaskStatus(u) == C.Handlers.ToTaskStatus(c), C.Handlers.ToTaskStatus(c));
    Check($"{rx.Id}: same prescription id", U.Handlers.PrescriptionId(u) == C.Handlers.PrescriptionId(c));

    string uj = JsonSerializer.Serialize(u, web);
    string cj = JsonSerializer.Serialize(c, web);
    unionLines.Add(uj);
    closedLines.Add(cj);
    try
    {
        var back = JsonSerializer.Deserialize<U.DispenseOutcome>(uj, web);
        Check($"{rx.Id}: union JSON round trip", U.Handlers.ToHttp(back) == U.Handlers.ToHttp(u) && back.Equals(u));
    }
    catch (Exception ex) { Check($"{rx.Id}: union JSON round trip", false, ex.GetType().Name + ": " + ex.Message.Split('\n')[0]); }
    try
    {
        var back = JsonSerializer.Deserialize<C.DispenseOutcome>(cj, web);
        Check($"{rx.Id}: closed JSON round trip", back == c);
    }
    catch (Exception ex) { Check($"{rx.Id}: closed JSON round trip", false, ex.GetType().Name + ": " + ex.Message.Split('\n')[0]); }
}

Console.WriteLine();
Console.WriteLine("union wire format:  " + unionLines[0]);
Console.WriteLine("closed wire format: " + closedLines[0]);
Console.WriteLine("union wire format:  " + unionLines[1]);
Console.WriteLine("closed wire format: " + closedLines[1]);
File.WriteAllLines(Path.Combine(outDir, "union.jsonl"), unionLines);
File.WriteAllLines(Path.Combine(outDir, "closed.jsonl"), closedLines);
Console.WriteLine();
Console.WriteLine($"{passed} passed, {failed} failed");
return failed == 0 ? 0 : 1;
