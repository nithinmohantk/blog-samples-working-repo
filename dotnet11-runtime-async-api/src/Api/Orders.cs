using System.Diagnostics;
using System.Net.Http.Json;
using Npgsql;

namespace Api;

public sealed record OrderRow(int Id, string Sku, int Quantity, string Customer);
public sealed record Price(string Sku, decimal UnitPrice, string Currency);
public sealed record OrderView(int Id, string Customer, string Sku, int Quantity, decimal Total, string Currency);

/// <summary>What a diagnostic request asks the deepest method to do once its awaits have completed.</summary>
public enum Probe { None, Throw, Stack }

public sealed class ProbeResult
{
    public string? StackAfterAwait { get; set; }
    public int FramesAfterAwait { get; set; }
}

public sealed class OrderRepository(NpgsqlDataSource dataSource)
{
    public async Task<OrderRow?> FindAsync(int id, CancellationToken ct)
    {
        await using var connection = await dataSource.OpenConnectionAsync(ct);
        await using var command = new NpgsqlCommand("select id, sku, quantity, customer from orders where id = $1", connection);
        command.Parameters.AddWithValue(id);
        await using var reader = await command.ExecuteReaderAsync(ct);
        if (!await reader.ReadAsync(ct)) return null;
        return new OrderRow(reader.GetInt32(0), reader.GetString(1), reader.GetInt32(2), reader.GetString(3));
    }

    public async Task SeedAsync(int rows, CancellationToken ct)
    {
        await using var connection = await dataSource.OpenConnectionAsync(ct);
        await using (var create = new NpgsqlCommand(
            "create table if not exists orders (id int primary key, sku text not null, quantity int not null, customer text not null)", connection))
            await create.ExecuteNonQueryAsync(ct);
        await using var insert = new NpgsqlCommand(
            "insert into orders select g, 'SKU-' || (g % 50), 1 + (g % 5), 'customer-' || g from generate_series(1, $1) g on conflict do nothing", connection);
        insert.Parameters.AddWithValue(rows);
        await insert.ExecuteNonQueryAsync(ct);
    }
}

public sealed class PricingClient(HttpClient http)
{
    public async Task<Price> GetPriceAsync(string sku, CancellationToken ct)
    {
        var price = await http.GetFromJsonAsync<Price>($"/prices/{sku}", ct);
        return price ?? throw new InvalidOperationException($"No price for {sku}.");
    }
}

public sealed class OrderService(OrderRepository repository, PricingClient pricing)
{
    public async Task<OrderView?> GetOrderAsync(int id, Probe probe, ProbeResult? result, CancellationToken ct)
    {
        var row = await repository.FindAsync(id, ct);
        if (row is null) return null;
        var price = await pricing.GetPriceAsync(row.Sku, ct);
        decimal total = await ComputeTotalAsync(row, price, probe, result, ct);
        return new OrderView(row.Id, row.Customer, row.Sku, row.Quantity, total, price.Currency);
    }

    private async Task<decimal> ComputeTotalAsync(OrderRow row, Price price, Probe probe, ProbeResult? result, CancellationToken ct)
    {
        decimal discount = await DiscountAsync(row, probe, result, ct);
        return Math.Round(row.Quantity * price.UnitPrice * (1 - discount), 2);
    }

    /// <summary>The deepest method. It has already resumed from real I/O further up, and yields once more here.</summary>
    private static async ValueTask<decimal> DiscountAsync(OrderRow row, Probe probe, ProbeResult? result, CancellationToken ct)
    {
        await Task.Yield();
        ct.ThrowIfCancellationRequested();
        if (probe == Probe.Throw)
            throw new InvalidOperationException($"Discount rules are not loaded for customer {row.Customer}.");
        if (probe == Probe.Stack && result is not null)
        {
            var trace = new StackTrace(false);
            result.FramesAfterAwait = trace.FrameCount;
            result.StackAfterAwait = trace.ToString() + "every frame, including those the text form hides:\n" + FrameList.Of(trace);
        }
        return row.Quantity >= 5 ? 0.10m : 0m;
    }
}

/// <summary>Lists every frame of a stack trace. StackTrace.ToString() leaves out frames marked [StackTraceHidden].</summary>
public static class FrameList
{
    public static string Of(StackTrace trace)
    {
        var text = new System.Text.StringBuilder();
        for (int i = 0; i < trace.FrameCount; i++)
        {
            var method = trace.GetFrame(i)?.GetMethod();
            bool hidden = method is not null &&
                (method.IsDefined(typeof(StackTraceHiddenAttribute), false) ||
                 (method.DeclaringType?.IsDefined(typeof(StackTraceHiddenAttribute), false) ?? false));
            text.Append("   frame ").Append(i).Append(": ")
                .Append(method is null ? "(no method)" : $"{method.DeclaringType?.FullName}.{method.Name}")
                .AppendLine(hidden ? "  (hidden from the text form)" : "");
        }
        return text.ToString();
    }
}
