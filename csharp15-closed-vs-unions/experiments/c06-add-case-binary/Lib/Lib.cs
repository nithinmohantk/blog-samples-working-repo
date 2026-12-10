namespace Lib;

public closed record class Outcome(string PrescriptionId);
public sealed record Dispensed(string PrescriptionId, string Pharmacy) : Outcome(PrescriptionId);
public sealed record Rejected(string PrescriptionId, string Reason) : Outcome(PrescriptionId);
#if V2
public sealed record Expired(string PrescriptionId, DateOnly On) : Outcome(PrescriptionId);
#endif

public sealed record DispensedU(string PrescriptionId, string Pharmacy);
public sealed record RejectedU(string PrescriptionId, string Reason);
#if V2
public sealed record ExpiredU(string PrescriptionId, DateOnly On);
public union OutcomeU(DispensedU, RejectedU, ExpiredU);
#else
public union OutcomeU(DispensedU, RejectedU);
#endif

public static class Service
{
    public static string Version =>
#if V2
        "2 (three cases)";
#else
        "1 (two cases)";
#endif

    public static Outcome Closed(string kind) => kind switch
    {
        "dispensed" => new Dispensed("rx-1", "Main Street"),
#if V2
        "expired" => new Expired("rx-1", new DateOnly(2026, 10, 1)),
#endif
        _ => new Rejected("rx-1", "not known to this version"),
    };

    public static OutcomeU Union(string kind) => kind switch
    {
        "dispensed" => new DispensedU("rx-1", "Main Street"),
#if V2
        "expired" => new ExpiredU("rx-1", new DateOnly(2026, 10, 1)),
#endif
        _ => new RejectedU("rx-1", "not known to this version"),
    };
}
