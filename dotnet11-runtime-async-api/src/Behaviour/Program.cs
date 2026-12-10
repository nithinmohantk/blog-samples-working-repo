// The same source is built with runtime async off and on, and the two outputs are compared line by line.
// Each line is "name: value". Lines whose name starts with "info" are expected to differ.
using System.Diagnostics;
using System.Reflection;
using System.Runtime.CompilerServices;

static void Say(string name, object? value) => Console.WriteLine($"{name}: {value}");

// ---- what the compiler produced
var program = typeof(Probes).Assembly;
int machines = program.GetTypes().Count(t => typeof(IAsyncStateMachine).IsAssignableFrom(t) && !t.IsInterface);
int flagged = program.GetTypes().SelectMany(t => t.GetMethods(BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly))
    .Count(m => ((int)m.MethodImplementationFlags & 0x2000) != 0);
Say("info state machine types in this assembly", machines);
Say("info methods with the async impl flag", flagged);

// ---- 1. AsyncLocal
Say("01 AsyncLocal flows into a callee and its change does not flow back", await Probes.AsyncLocalAsync());
// ---- 2. cancellation
Say("02 cancellation surfaces as", await Probes.CancellationAsync());
// ---- 3. exception filter order
Say("03 exception filter runs before the inner finally", await Probes.FilterOrderAsync());
// ---- 4. await in catch and finally
Say("04 await inside catch and finally", await Probes.AwaitInHandlersAsync());
// ---- 5. ValueTask and synchronous completion
Say("05 ValueTask chain result", await Probes.ValueChainAsync(5));
// ---- 6. a custom SynchronizationContext
Say("06 continuation posts to a custom SynchronizationContext", Probes.SyncContext(configureAwait: true));
Say("07 ConfigureAwait(false) skips it", Probes.SyncContext(configureAwait: false));
// ---- 8. interface, generic, reflection and delegate calls
Say("08 async through an interface, a generic method, a delegate and reflection", await Probes.IndirectAsync());
// ---- 9. await foreach and await using
Say("09 await foreach over an async iterator with await using", await Probes.IteratorAsync());
// ---- 10. Task.WhenAll with one failure
Say("10 WhenAll with one failure and one success", await Probes.WhenAllAsync());
// ---- 11. deep chain of awaits that complete synchronously
Say("11 2,000 nested awaits that complete synchronously", await Probes.DeepAsync(2000));
// ---- 12. sync over async on a thread pool thread
Say("12 blocking on .Result from a thread pool thread", Task.Run(() => Probes.YieldingAsync(3).Result).Result);
// ---- 13. Activity.Current flows
Say("13 Activity.Current flows across an await", await Probes.ActivityAsync());
// ---- 14. exception identity across awaits
Say("14 the same exception object reaches the outer catch", await Probes.SameExceptionAsync());

// ---- stack traces: these are the lines that are expected to differ
try { await Probes.Level1Async(); }
catch (InvalidOperationException ex)
{
    string[] lines = ex.ToString().Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
    Say("info exception text lines", lines.Length);
    Say("info exception frames (lines starting with 'at')", lines.Count(l => l.StartsWith("at ")));
    Say("info lines with compiler names (MoveNext, d__, <)", lines.Count(l => l.Contains("MoveNext") || l.Contains("d__") || l.Contains('<')));
    Say("info 'End of stack trace from previous location' markers", lines.Count(l => l.Contains("End of stack trace")));
    Say("info frames with a line number", lines.Count(l => l.Contains(":line ")));
    Console.WriteLine("---- exception text");
    foreach (string line in lines) Console.WriteLine("    " + System.Text.RegularExpressions.Regex.Replace(line, @" in .*[/\\]", " in "));
    Console.WriteLine("----");
}
var live = await Probes.LiveStackAsync();
Say("info live stack frames in the deepest method after it resumed", live.Frames);
Console.WriteLine("---- live stack");
foreach (string line in live.Text.Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)) Console.WriteLine("    " + line);
Console.WriteLine("----");

// ---- allocations: expected to differ
Say("info bytes per call, chain of 5 that completes synchronously", await Probes.MeasureAsync(() => Probes.ValueChainTask(5)));
Say("info bytes per call, chain of 5 where the deepest call yields", await Probes.MeasureAsync(() => Probes.YieldingAsync(5)));
Say("info bytes per call, one method awaiting Task.Delay(0) three times", await Probes.MeasureAsync(Probes.ThreeAwaitsAsync));
Say("info completed synchronously returns a cached task", ReferenceEquals(Probes.NothingAsync(), Probes.NothingAsync()));

public static class Probes
{
    private static readonly AsyncLocal<string?> Ambient = new();
    private static readonly ActivitySource Source = new("lab");

    public static async Task<string> AsyncLocalAsync()
    {
        Ambient.Value = "outer";
        string seenInside = await ReadAndChangeAsync();
        return $"callee saw '{seenInside}', caller afterwards sees '{Ambient.Value}'";
    }

    private static async Task<string> ReadAndChangeAsync()
    {
        await Task.Yield();
        string? seen = Ambient.Value;
        Ambient.Value = "inner";
        return seen ?? "null";
    }

    public static async Task<string> CancellationAsync()
    {
        using var cts = new CancellationTokenSource();
        var task = WaitAsync(cts.Token);
        cts.Cancel();
        try { await task; return "no exception"; }
        catch (OperationCanceledException ex) { return $"{ex.GetType().Name}, token matches {ex.CancellationToken == cts.Token}, task status {task.Status}"; }
    }

    private static async Task WaitAsync(CancellationToken ct)
    {
        await Task.Yield();
        await Task.Delay(Timeout.Infinite, ct);
    }

    public static async Task<string> FilterOrderAsync()
    {
        var order = new List<string>();
        try { await ThrowWithFinallyAsync(order); }
        catch (InvalidOperationException) when (Note(order, "filter")) { order.Add("catch"); }
        return string.Join(" > ", order);
    }

    private static bool Note(List<string> order, string what) { order.Add(what); return true; }

    private static async Task ThrowWithFinallyAsync(List<string> order)
    {
        try { await Task.Yield(); throw new InvalidOperationException("x"); }
        finally { order.Add("inner finally"); }
    }

    public static async Task<string> AwaitInHandlersAsync()
    {
        var order = new List<string>();
        try
        {
            try { await Task.Yield(); throw new InvalidOperationException("x"); }
            catch (InvalidOperationException) { await Task.Delay(1); order.Add("awaited in catch"); throw; }
            finally { await Task.Delay(1); order.Add("awaited in finally"); }
        }
        catch (InvalidOperationException) { order.Add("rethrown exception caught"); }
        return string.Join(" > ", order);
    }

    public static async ValueTask<int> ValueChainAsync(int depth) => depth == 0 ? 1 : 1 + await ValueChainAsync(depth - 1);

    public static async Task<int> ValueChainTask(int depth) => await ValueChainAsync(depth);

    public static async Task<int> YieldingAsync(int depth)
    {
        if (depth == 0) { await Task.Yield(); return 1; }
        return 1 + await YieldingAsync(depth - 1);
    }

    public static async Task<int> ThreeAwaitsAsync()
    {
        await Task.Delay(0);
        await Task.Delay(0);
        await Task.Delay(0);
        return 3;
    }

    public static async Task NothingAsync() { }

    public static string SyncContext(bool configureAwait)
    {
        var context = new CountingContext();
        var previous = SynchronizationContext.Current;
        SynchronizationContext.SetSynchronizationContext(context);
        try
        {
            var task = AwaitOnceAsync(configureAwait);
            SynchronizationContext.SetSynchronizationContext(previous);
            task.GetAwaiter().GetResult();
            return $"posts {context.Posts}";
        }
        finally { SynchronizationContext.SetSynchronizationContext(previous); }
    }

    private static async Task AwaitOnceAsync(bool configureAwait) => await Task.Delay(20).ConfigureAwait(configureAwait);

    private sealed class CountingContext : SynchronizationContext
    {
        public int Posts;
        public override void Post(SendOrPostCallback d, object? state) { Interlocked.Increment(ref Posts); ThreadPool.QueueUserWorkItem(_ => d(state)); }
    }

    private interface IWorker { Task<int> WorkAsync(int value); }
    private sealed class Worker : IWorker { public async Task<int> WorkAsync(int value) { await Task.Yield(); return value * 2; } }
    private static async Task<T> EchoAsync<T>(T value) { await Task.Yield(); return value; }

    public static async Task<string> IndirectAsync()
    {
        IWorker worker = new Worker();
        int viaInterface = await worker.WorkAsync(1);
        string viaGeneric = await EchoAsync("g");
        Func<int, Task<int>> function = worker.WorkAsync;
        int viaDelegate = await function(2);
        var method = typeof(Worker).GetMethod(nameof(Worker.WorkAsync))!;
        int viaReflection = await (Task<int>)method.Invoke(worker, [3])!;
        return $"{viaInterface} {viaGeneric} {viaDelegate} {viaReflection}";
    }

    private sealed class Resource(List<string> log) : IAsyncDisposable
    {
        public async ValueTask DisposeAsync() { await Task.Yield(); log.Add("disposed"); }
    }

    private static async IAsyncEnumerable<int> NumbersAsync(List<string> log)
    {
        await using var resource = new Resource(log);
        for (int i = 1; i <= 3; i++) { await Task.Yield(); yield return i; }
    }

    public static async Task<string> IteratorAsync()
    {
        var log = new List<string>();
        int sum = 0;
        await foreach (int n in NumbersAsync(log)) sum += n;
        return $"sum {sum}, {string.Join(",", log)}";
    }

    public static async Task<string> WhenAllAsync()
    {
        var ok = YieldingAsync(1);
        var bad = FailAsync();
        try { await Task.WhenAll(ok, bad); return "no exception"; }
        catch (InvalidOperationException ex) { return $"{ex.Message}; ok task {ok.Status}; bad task {bad.Status}"; }
    }

    private static async Task FailAsync() { await Task.Yield(); throw new InvalidOperationException("one failed"); }

    public static async Task<int> DeepAsync(int depth) => depth == 0 ? 0 : 1 + await DeepAsync(depth - 1);

    public static async Task<string> ActivityAsync()
    {
        using var listener = new ActivityListener { ShouldListenTo = _ => true, Sample = (ref ActivityCreationOptions<ActivityContext> _) => ActivitySamplingResult.AllData };
        ActivitySource.AddActivityListener(listener);
        using var activity = Source.StartActivity("outer");
        await Task.Yield();
        string? inside = await CurrentNameAsync();
        return $"callee sees '{inside}', after the await '{Activity.Current?.OperationName}'";
    }

    private static async Task<string?> CurrentNameAsync() { await Task.Delay(1); return Activity.Current?.OperationName; }

    public static async Task<bool> SameExceptionAsync()
    {
        var original = new InvalidOperationException("identity");
        try { await RethrowAsync(original); return false; }
        catch (InvalidOperationException ex) { return ReferenceEquals(ex, original); }
    }

    private static async Task RethrowAsync(Exception ex) { await Task.Yield(); await ThrowItAsync(ex); }
    private static async Task ThrowItAsync(Exception ex) { await Task.Yield(); throw ex; }

    // ---- a four-level chain for the stack trace comparison
    public static async Task Level1Async() { await Task.Yield(); await Level2Async(); }
    private static async Task Level2Async() { await Task.Delay(1); await Level3Async(); }
    private static async ValueTask Level3Async() { await Task.Yield(); await Level4Async(); }
    private static async Task Level4Async() { await Task.Delay(1); throw new InvalidOperationException("Thrown at level 4."); }

    public static async Task<(int Frames, string Text)> LiveStackAsync() { await Task.Yield(); return await Live2Async(); }
    private static async Task<(int Frames, string Text)> Live2Async() { await Task.Delay(1); return await Live3Async(); }
    private static async Task<(int Frames, string Text)> Live3Async()
    {
        await Task.Delay(1);
        var trace = new StackTrace(false);
        return (trace.FrameCount, trace.ToString());
    }

    public static async Task<long> MeasureAsync(Func<Task<int>> body)
    {
        const int n = 20_000;
        for (int i = 0; i < 2_000; i++) await body();
        long before = GC.GetTotalAllocatedBytes(true);
        for (int i = 0; i < n; i++) await body();
        long after = GC.GetTotalAllocatedBytes(true);
        return (after - before) / n;
    }
}
