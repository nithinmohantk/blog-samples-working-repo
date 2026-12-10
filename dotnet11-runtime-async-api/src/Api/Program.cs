using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using Api;
using Npgsql;

var builder = WebApplication.CreateBuilder(args);
builder.Logging.ClearProviders();
builder.Logging.AddSimpleConsole(o => { o.SingleLine = false; o.TimestampFormat = "HH:mm:ss.fff "; });
builder.Logging.SetMinimumLevel(LogLevel.Warning);

string connectionString = builder.Configuration.GetConnectionString("Db")
    ?? throw new InvalidOperationException("ConnectionStrings:Db is required.");
builder.Services.AddSingleton(_ => new NpgsqlDataSourceBuilder(connectionString).Build());
builder.Services.AddSingleton<OrderRepository>();
builder.Services.AddScoped<OrderService>();
builder.Services.AddHttpClient<PricingClient>(client =>
{
    client.BaseAddress = new Uri(builder.Configuration["Pricing:BaseUrl"] ?? throw new InvalidOperationException("Pricing:BaseUrl is required."));
    client.Timeout = TimeSpan.FromSeconds(5);
});

var app = builder.Build();

app.MapGet("/orders/{id:int}", async (int id, OrderService service, CancellationToken ct) =>
    await service.GetOrderAsync(id, Probe.None, null, ct) is { } order ? Results.Ok(order) : Results.NotFound());

// Caught here and returned as text: what a log line built from ex.ToString() would contain.
app.MapGet("/orders/{id:int}/fail", async (int id, OrderService service, CancellationToken ct) =>
{
    try { await service.GetOrderAsync(id, Probe.Throw, null, ct); return Results.Text("no exception"); }
    catch (InvalidOperationException ex) { return Results.Text(ex.ToString()); }
});

// Not caught: the server's own error log gets the trace.
app.MapGet("/orders/{id:int}/throw", async (int id, OrderService service, CancellationToken ct) =>
    Results.Ok(await service.GetOrderAsync(id, Probe.Throw, null, ct)));

// The live stack in the deepest method, after its awaits have resumed.
app.MapGet("/orders/{id:int}/stack", async (int id, OrderService service, CancellationToken ct) =>
{
    var result = new ProbeResult();
    await service.GetOrderAsync(id, Probe.Stack, result, ct);
    return Results.Text($"frames: {result.FramesAfterAwait}\n{result.StackAfterAwait}");
});

app.MapPost("/admin/seed", async (OrderRepository repository, CancellationToken ct) =>
{
    await repository.SeedAsync(1000, ct);
    return Results.Ok();
});

app.MapGet("/diag/gc", () => Results.Text(
    $"{GC.GetTotalAllocatedBytes(true)} {GC.CollectionCount(0)} {GC.CollectionCount(2)} {Environment.WorkingSet}"));

app.MapGet("/diag/info", () =>
{
    var lines = new List<string>
    {
        "runtime: " + RuntimeInformation.FrameworkDescription,
        "mode: " + (Environment.GetEnvironmentVariable("LAB_MODE") ?? "unset"),
    };
    string[] names =
    [
        "Api", "Npgsql", "System.Private.CoreLib", "System.Net.Http", "System.Net.Sockets", "System.Net.Security", "System.Text.Json",
        "System.IO.Pipelines", "Microsoft.AspNetCore.Server.Kestrel.Core", "Microsoft.AspNetCore.Routing",
        "Microsoft.AspNetCore.Http", "Microsoft.AspNetCore.Http.Results", "Microsoft.Extensions.Http", "Microsoft.Extensions.Logging",
    ];
    foreach (string name in names)
    {
        try
        {
            var assembly = Assembly.Load(name);
            Type?[] types;
            try { types = assembly.GetTypes(); } catch (ReflectionTypeLoadException ex) { types = ex.Types; }
            int machines = 0, asyncFlag = 0, asyncAttribute = 0;
            const BindingFlags all = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly;
            foreach (var type in types)
            {
                if (type is null) continue;
                if (typeof(IAsyncStateMachine).IsAssignableFrom(type) && !type.IsInterface) machines++;
                foreach (var method in type.GetMethods(all))
                {
                    if (((int)method.MethodImplementationFlags & 0x2000) != 0) asyncFlag++;
                    if (method.IsDefined(typeof(AsyncStateMachineAttribute), false)) asyncAttribute++;
                }
            }
            lines.Add($"{name} {assembly.GetName().Version}: state machine types {machines}, methods with [AsyncStateMachine] {asyncAttribute}, methods with the async impl flag {asyncFlag}");
        }
        catch (Exception ex) { lines.Add($"{name}: {ex.GetType().Name}"); }
    }
    return Results.Text(string.Join('\n', lines));
});

app.Run();
