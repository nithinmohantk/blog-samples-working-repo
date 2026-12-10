// Q: can one case type take part in more than one closed set?
PaymentResult payment = new Declined("card expired");
RefundResult refund = new Declined("outside the refund window");
Console.WriteLine(payment switch { Paid p => "paid " + p.Amount, Declined d => "declined: " + d.Why, null => "none" });
Console.WriteLine(refund switch { Refunded r => "refunded " + r.Amount, Declined d => "declined: " + d.Why, null => "none" });
Console.WriteLine("A class has one base class, so Declined could belong to only one closed hierarchy.");

public sealed record Paid(decimal Amount);
public sealed record Refunded(decimal Amount);
public sealed record Declined(string Why);
public union PaymentResult(Paid, Declined);
public union RefundResult(Refunded, Declined);
