// One small API, deployed unchanged to App Service on Linux and on Windows. It reports how it was started,
// what it is running on, and the outcome of a set of probes for behaviour that differs between the two.
using System.Diagnostics;
using Api;

DateTime processStart = Process.GetCurrentProcess().StartTime.ToUniversalTime();

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddDataProtection();
var app = builder.Build();

var startup = new StartupClock(processStart);
app.Lifetime.ApplicationStarted.Register(startup.MarkStarted);
ShutdownRecord.Attach(app.Lifetime);

app.Use(async (context, next) =>
{
    startup.MarkFirstRequest();
    await next();
});

app.MapGet("/", () => "ok");

// A small JSON response for the load test: a little work, a little allocation.
app.MapGet("/orders/{id:int}", (int id) => Results.Json(new
{
    id,
    customer = $"customer-{id % 97}",
    lines = Enumerable.Range(1, 5).Select(n => new { sku = $"sku-{(id * n) % 1000:D4}", quantity = n, price = 4.25m * n }),
}));

app.MapGet("/diag/start", () => Results.Json(startup.Report(app.Services)));
app.MapGet("/diag/memory", () => Results.Json(MemoryReport.Take()));
app.MapGet("/diag/probes", (HttpContext context) => Results.Json(Probes.Run(context, app.Services, app.Environment)));
app.MapGet("/diag/request", (HttpContext context) => Results.Json(Probes.Request(context)));

// Paths that a front end may treat specially. Each returns what the application itself saw.
app.MapGet("/echo/{**rest}", (HttpContext context, string? rest) => Results.Json(new
{
    reached = "application",
    routeValue = rest,
    rawTarget = context.Features.Get<Microsoft.AspNetCore.Http.Features.IHttpRequestFeature>()?.RawTarget,
    queryLength = context.Request.QueryString.Value?.Length ?? 0,
}));
app.MapGet("/bin/status", () => Results.Json(new { reached = "application", path = "/bin/status" }));
app.MapGet("/App_Data/status", () => Results.Json(new { reached = "application", path = "/App_Data/status" }));
app.MapPost("/upload", async (HttpContext context) =>
{
    long total = 0;
    byte[] buffer = new byte[81920];
    int read;
    while ((read = await context.Request.Body.ReadAsync(buffer)) > 0) total += read;
    return Results.Json(new { reached = "application", bytes = total });
});

app.Run();
