// Q: a project still on C# 14 uses a closed hierarchy from a C# 15 library. Is its switch treated as exhaustive?
using Lib;
Outcome outcome = new Rejected("rx-1", "interaction");
Console.WriteLine(outcome switch { Dispensed => "dispensed", Rejected => "rejected" });
