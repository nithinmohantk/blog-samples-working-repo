// Q: the caller was compiled against version 1 of the library with exhaustive switches. The library ships
// version 2 with a new case and the caller is NOT recompiled. What happens when the new case arrives?
using Lib;
Console.WriteLine("library version at run time: " + Service.Version);
foreach (var kind in new[] { "dispensed", "expired" })
{
    try { Console.WriteLine($"closed, {kind}: " + (Service.Closed(kind) switch { Dispensed => "dispensed", Rejected r => "rejected (" + r.Reason + ")" })); }
    catch (Exception ex) { Console.WriteLine($"closed, {kind}: {ex.GetType().Name}: {ex.Message.Split('\n')[0]}"); }
    try { Console.WriteLine($"union, {kind}: " + (Service.Union(kind) switch { DispensedU => "dispensed", RejectedU r => "rejected (" + r.Reason + ")", null => "none" })); }
    catch (Exception ex) { Console.WriteLine($"union, {kind}: {ex.GetType().Name}: {ex.Message.Split('\n')[0]}"); }
}
