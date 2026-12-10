// Q: do both shapes work as a generic result type?
Result<int> closed = new Ok<int>(42);
Console.WriteLine("closed generic: " + (closed switch { Ok<int> ok => "ok " + ok.Value, Err<int> err => "err " + err.Message }));
ResultU<int> union = 42;
Console.WriteLine("union generic: " + (union switch { int value => "ok " + value, Failure f => "err " + f.Message, null => "none" }));
ResultU<int> failed = new Failure("timeout");
Console.WriteLine("union generic: " + (failed switch { int value => "ok " + value, Failure f => "err " + f.Message, null => "none" }));
Console.WriteLine("sizes: ResultU<int>=" + System.Runtime.CompilerServices.Unsafe.SizeOf<ResultU<int>>() + " bytes");

public closed record class Result<T>;
public sealed record Ok<T>(T Value) : Result<T>;
public sealed record Err<T>(string Message) : Result<T>;
public sealed record Failure(string Message);
public union ResultU<T>(T, Failure);
