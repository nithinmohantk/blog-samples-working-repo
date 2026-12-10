// Q: can each shape hold types the author does not own?
Identifier byGuid = Guid.Parse("7d9f5b1e-0c2a-4f3b-9a51-2f6f0f1f3c11");
Identifier byText = "rx-1001";
Identifier byNumber = 1001;
foreach (var id in new[] { byGuid, byText, byNumber })
    Console.WriteLine(id switch { Guid g => "guid " + g.ToString()[..8], string s => "text " + s, int n => "number " + n, null => "none" });
Console.WriteLine("A closed hierarchy cannot do this: Guid, string and int cannot be given a new base class.");

public union Identifier(Guid, string, int);
