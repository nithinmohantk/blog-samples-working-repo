// Load.exe <base url> <requests> <concurrency>
// A fixed number of requests, so allocations can be divided by an exact count. Prints one line.
using System.Diagnostics;

string baseUrl = args[0];
int total = int.Parse(args[1]);
int concurrency = int.Parse(args[2]);
using var http = new HttpClient(new SocketsHttpHandler { MaxConnectionsPerServer = concurrency, PooledConnectionLifetime = TimeSpan.FromMinutes(5) })
{ BaseAddress = new Uri(baseUrl), Timeout = TimeSpan.FromSeconds(30) };

async Task<(long Allocated, int Gen0)> GcAsync()
{
    string[] parts = (await http.GetStringAsync("/diag/gc")).Split(' ');
    return (long.Parse(parts[0]), int.Parse(parts[1]));
}

// Warm the connection pool and the JIT before measuring.
await Task.WhenAll(Enumerable.Range(0, concurrency).Select(async i => { for (int n = 0; n < 50; n++) await http.GetStringAsync($"/orders/{1 + (i * 50 + n) % 1000}"); }));

int next = 0, errors = 0;
double[] latencies = new double[total];
var before = await GcAsync();
var clock = Stopwatch.StartNew();
await Task.WhenAll(Enumerable.Range(0, concurrency).Select(async _ =>
{
    while (true)
    {
        int index = Interlocked.Increment(ref next) - 1;
        if (index >= total) return;
        long start = Stopwatch.GetTimestamp();
        try
        {
            using var response = await http.GetAsync($"/orders/{1 + index % 1000}");
            if (!response.IsSuccessStatusCode) Interlocked.Increment(ref errors);
            await response.Content.ReadAsByteArrayAsync();
        }
        catch { Interlocked.Increment(ref errors); }
        latencies[index] = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
    }
}));
clock.Stop();
var after = await GcAsync();
Array.Sort(latencies);
// The second /diag/gc call's own allocation is in the delta; over thousands of requests it is noise.
Console.WriteLine(FormattableString.Invariant(
    $"requests={total} errors={errors} seconds={clock.Elapsed.TotalSeconds:F2} rps={total / clock.Elapsed.TotalSeconds:F0} p50_ms={latencies[total / 2]:F2} p99_ms={latencies[(int)(total * 0.99)]:F2} bytes_per_request={(after.Allocated - before.Allocated) / total} gen0={after.Gen0 - before.Gen0}"));
return errors == 0 ? 0 : 1;
