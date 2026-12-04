// Minimal API used by the wslc lab: one health endpoint and one endpoint that reports the runtime it runs on.
using System.Runtime.InteropServices;

var builder = WebApplication.CreateSlimBuilder(args);
builder.Logging.AddSimpleConsole(o => o.SingleLine = true);
var app = builder.Build();

app.MapGet("/healthz", () => Results.Ok(new { status = "ok" }));
app.MapGet("/", () => Results.Ok(new
{
    app = "dotnet",
    framework = RuntimeInformation.FrameworkDescription,
    os = RuntimeInformation.OSDescription,
    arch = RuntimeInformation.OSArchitecture.ToString()
}));

app.Run();
