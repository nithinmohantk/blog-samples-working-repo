using System.Diagnostics;
using System.Runtime;
using System.Runtime.InteropServices;
using Microsoft.AspNetCore.Hosting.Server;

namespace Api;

/// <summary>Three moments: the process starts, the host reports started, the first request arrives.</summary>
public sealed class StartupClock(DateTime processStartUtc)
{
    private DateTime? _startedUtc;
    private DateTime? _firstRequestUtc;

    public void MarkStarted() => _startedUtc ??= DateTime.UtcNow;

    public void MarkFirstRequest() => _firstRequestUtc ??= DateTime.UtcNow;

    public object Report(IServiceProvider services)
    {
        using Process process = Process.GetCurrentProcess();
        return new
        {
            processId = Environment.ProcessId,
            processName = process.ProcessName,
            processStartUtc = processStartUtc.ToString("O"),
            hostStartedAfterMs = _startedUtc is { } started ? (int)(started - processStartUtc).TotalMilliseconds : (int?)null,
            firstRequestAfterMs = _firstRequestUtc is { } first ? (int)(first - processStartUtc).TotalMilliseconds : (int?)null,
            uptimeSeconds = (int)(DateTime.UtcNow - processStartUtc).TotalSeconds,
            os = RuntimeInformation.OSDescription,
            osArchitecture = RuntimeInformation.OSArchitecture.ToString(),
            processArchitecture = RuntimeInformation.ProcessArchitecture.ToString(),
            runtime = RuntimeInformation.FrameworkDescription,
            runtimeIdentifier = RuntimeInformation.RuntimeIdentifier,
            processorCount = Environment.ProcessorCount,
            serverGc = GCSettings.IsServerGC,
            gcLatencyMode = GCSettings.LatencyMode.ToString(),
            memoryLimitMb = GC.GetGCMemoryInfo().TotalAvailableMemoryBytes / (1024 * 1024),
            webServer = services.GetRequiredService<IServer>().GetType().FullName,
            previousShutdown = ShutdownRecord.ReadPrevious(),
            sku = Environment.GetEnvironmentVariable("WEBSITE_SKU"),
            platformVersionSet = Environment.GetEnvironmentVariable("WEBSITE_PLATFORM_VERSION") is not null,
            environmentName = Environment.GetEnvironmentVariable("ASPNETCORE_ENVIRONMENT") ?? "(not set)",
        };
    }
}

public static class MemoryReport
{
    public static object Take()
    {
        using Process process = Process.GetCurrentProcess();
        GCMemoryInfo gc = GC.GetGCMemoryInfo();
        return new
        {
            workingSetMb = Mb(process.WorkingSet64),
            privateMb = Mb(process.PrivateMemorySize64),
            managedHeapMb = Mb(GC.GetTotalMemory(forceFullCollection: false)),
            gcCommittedMb = Mb(gc.TotalCommittedBytes),
            gen0 = GC.CollectionCount(0),
            gen1 = GC.CollectionCount(1),
            gen2 = GC.CollectionCount(2),
            threads = process.Threads.Count,
            totalAllocatedMb = Mb(GC.GetTotalAllocatedBytes()),
        };
    }

    private static double Mb(long bytes) => Math.Round(bytes / (1024.0 * 1024.0), 1);
}

/// <summary>
/// Writes a line when the host is told to stop and another when it has stopped, to a file under the
/// persistent home directory, so that the next process can report how the previous one ended.
/// </summary>
public static class ShutdownRecord
{
    private static string FilePath => Path.Combine(
        Environment.GetEnvironmentVariable("HOME") ?? Path.GetTempPath(), "shutdown-record.txt");

    private static string? _previous;

    public static void Attach(IHostApplicationLifetime lifetime)
    {
        // Read the previous process's record, then clear it, so a record is never reported twice.
        try
        {
            _previous = File.Exists(FilePath) ? File.ReadAllText(FilePath).Trim() : "(no record)";
            File.WriteAllText(FilePath, "(started, no stop signal recorded)");
        }
        catch (Exception ex) { _previous = ex.GetType().Name; }

        long stoppingAt = 0;
        lifetime.ApplicationStopping.Register(() =>
        {
            stoppingAt = Stopwatch.GetTimestamp();
            TryWrite("stopping signalled, not yet stopped");
        });
        lifetime.ApplicationStopped.Register(() =>
            TryWrite($"stopped {(int)Stopwatch.GetElapsedTime(stoppingAt).TotalMilliseconds} ms after the stop signal"));
    }

    public static string ReadPrevious() => _previous ?? "(not read)";

    private static void TryWrite(string text)
    {
        try { File.WriteAllText(FilePath, text); } catch (IOException) { } catch (UnauthorizedAccessException) { }
    }
}
