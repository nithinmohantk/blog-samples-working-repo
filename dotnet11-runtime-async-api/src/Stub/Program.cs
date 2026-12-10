// The pricing service the API calls over HTTP. Deterministic prices, a short real delay.
var builder = WebApplication.CreateBuilder(args);
builder.Logging.ClearProviders();
var app = builder.Build();
app.MapGet("/prices/{sku}", async (string sku) =>
{
    await Task.Delay(1);
    int n = int.TryParse(sku.AsSpan(sku.IndexOf('-') + 1), out int parsed) ? parsed : 0;
    return Results.Json(new { sku, unitPrice = 4.50m + n, currency = "EUR" });
});
app.Run();
