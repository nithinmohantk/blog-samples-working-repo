using Microsoft.AspNetCore.Connections.Features;

// What an application behind the App Service front end can learn about the TLS session of the caller.
// Header names are listed in full. Values are returned only for headers that describe the TLS session;
// addresses, host names and identifiers are never echoed.
var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();

string[] tlsWords = ["tls", "ssl", "cipher", "proto", "kex", "group", "curve"];

app.MapGet("/", () => Results.Text("ok"));
app.MapGet("/tls", (HttpContext context) =>
{
    var names = context.Request.Headers.Keys.OrderBy(n => n, StringComparer.OrdinalIgnoreCase).ToArray();
    var tlsHeaders = context.Request.Headers
        .Where(h => tlsWords.Any(w => h.Key.Contains(w, StringComparison.OrdinalIgnoreCase)))
        .ToDictionary(h => h.Key, h => h.Value.ToString().Length > 40 ? $"({h.Value.ToString().Length} characters)" : h.Value.ToString());
    var handshake = context.Features.Get<ITlsHandshakeFeature>();
    return Results.Json(new
    {
        headerNames = names,
        tlsHeaders,
        // The connection Kestrel sees is the one from the front end, not the caller's.
        kestrelSeesTls = handshake is not null,
        kestrelProtocol = handshake?.Protocol.ToString(),
        requestProtocol = context.Request.Protocol,
        runtime = Environment.Version.ToString(),
    });
});

app.Run();
