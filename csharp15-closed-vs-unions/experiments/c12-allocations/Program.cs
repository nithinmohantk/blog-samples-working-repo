// Q: what does each shape cost to create and match, when the cases are classes?
using System.Runtime.CompilerServices;

const int N = 1_000_000;
long Measure(Func<int, int> body)
{
    int sink = 0;
    for (int i = 0; i < 1000; i++) sink += body(i);
    long before = GC.GetAllocatedBytesForCurrentThread();
    for (int i = 0; i < N; i++) sink += body(i);
    long after = GC.GetAllocatedBytesForCurrentThread();
    GC.KeepAlive(sink);
    return (after - before) / N;
}

[MethodImpl(MethodImplOptions.NoInlining)] static Outcome MakeClosed(int i) => i % 2 == 0 ? new Dispensed("rx", "p") : new Rejected("rx", "r");
[MethodImpl(MethodImplOptions.NoInlining)] static OutcomeU MakeUnion(int i) => i % 2 == 0 ? new DispensedU("rx", "p") : new RejectedU("rx", "r");
[MethodImpl(MethodImplOptions.NoInlining)] static int MatchClosed(Outcome o) => o switch { Dispensed => 1, Rejected => 2 };
[MethodImpl(MethodImplOptions.NoInlining)] static int MatchUnion(OutcomeU o) => o switch { DispensedU => 1, RejectedU => 2, null => 0 };

Console.WriteLine("closed, class cases: " + Measure(i => MatchClosed(MakeClosed(i))) + " bytes per create-and-match");
Console.WriteLine("union, class cases:  " + Measure(i => MatchUnion(MakeUnion(i))) + " bytes per create-and-match");
Console.WriteLine("size of the union value: " + Unsafe.SizeOf<OutcomeU>() + " bytes; size of a reference: " + IntPtr.Size + " bytes");
Console.WriteLine("union is a value type: " + typeof(OutcomeU).IsValueType + "; closed base is a value type: " + typeof(Outcome).IsValueType);

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public sealed record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
public sealed record DispensedU(string PrescriptionId, string Pharmacy);
public sealed record RejectedU(string PrescriptionId, string Reason);
public union OutcomeU(DispensedU, RejectedU);
