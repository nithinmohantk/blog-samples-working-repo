using System.Diagnostics;
using System.Globalization;
using System.Net;
using System.Runtime.InteropServices;
using System.Security.Cryptography.X509Certificates;
using Microsoft.AspNetCore.DataProtection;

namespace Api;

/// <summary>
/// Each probe answers one question about the host and never throws: the outcome is the answer or the
/// exception type. Nothing here prints a host name, an address, an instance id or a path component that
/// identifies the site.
/// </summary>
public static partial class Probes
{
    public sealed record Result(string Id, string Question, string Outcome);

    public static IReadOnlyList<Result> Run(HttpContext context, IServiceProvider services, IWebHostEnvironment environment)
    {
        var results = new List<Result>();
        void Add(string id, string question, Func<string> probe)
        {
            string outcome;
            try { outcome = probe(); }
            catch (Exception ex) { outcome = $"{ex.GetType().Name}: {Scrub(ex.Message.Split('\n')[0])}"; }
            results.Add(new Result(id, question, outcome));
        }

        string root = environment.ContentRootPath;
        string binaries = AppContext.BaseDirectory;
        string scratch = Path.Combine(Path.GetTempPath(), "probe-" + Guid.NewGuid().ToString("N")[..8]);
        Directory.CreateDirectory(scratch);

        // Files and paths
        Add("F1", "Is the file system case sensitive?", () =>
        {
            File.WriteAllText(Path.Combine(scratch, "Report.txt"), "x");
            return File.Exists(Path.Combine(scratch, "report.txt")) ? "no: report.txt finds Report.txt" : "yes: report.txt does not find Report.txt";
        });
        Add("F2", "Read Data/Templates/Order.txt by its exact name", () =>
            File.ReadAllText(Path.Combine(binaries, "Data", "Templates", "Order.txt")).Trim());
        Add("F3", "Read the same file as data/templates/order.txt", () =>
            File.ReadAllText(Path.Combine(binaries, "data", "templates", "order.txt")).Trim());
        Add("F4", @"Read the same file as Data\Templates\Order.txt (backslashes in a string)", () =>
            File.ReadAllText(Path.Combine(binaries, @"Data\Templates\Order.txt")).Trim());
        Add("F5", "Directory separator and newline", () =>
            $"separator '{Path.DirectorySeparatorChar}', newline is {Environment.NewLine.Length} character(s)");
        Add("F6", "Delete a file that is open for reading", () =>
        {
            string path = Path.Combine(scratch, "open.txt");
            File.WriteAllText(path, "x");
            using (File.Open(path, FileMode.Open, FileAccess.Read, FileShare.Read))
            {
                File.Delete(path);
            }
            return "deleted while open";
        });
        Add("F7", "Create a file named 'a:b.txt'", () =>
        {
            File.WriteAllText(Path.Combine(scratch, "a:b.txt"), "x");
            return File.Exists(Path.Combine(scratch, "a:b.txt")) ? "created" : "no error, but no such file afterwards";
        });
        Add("F8", "Is the content root writable?", () =>
        {
            string path = Path.Combine(root, "write-test.tmp");
            File.WriteAllText(path, "x");
            File.Delete(path);
            return "yes";
        });
        Add("F9", "Shape of the content root, temp and HOME paths", () =>
            $"content root {Shape(root)}; temp {Shape(Path.GetTempPath())}; HOME {Shape(Environment.GetEnvironmentVariable("HOME") ?? "(not set)")}");
        Add("F10", "Does a file in HOME survive from the previous process?", () =>
        {
            string home = Environment.GetEnvironmentVariable("HOME") ?? throw new InvalidOperationException("HOME is not set");
            string marker = Path.Combine(home, "probe-marker.txt");
            // The process id is no use as an identity here: in a container it is the same after every restart.
            using Process self = Process.GetCurrentProcess();
            string identity = self.StartTime.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture);
            string previous = File.Exists(marker) ? File.ReadAllText(marker) : "";
            File.WriteAllText(marker, identity);
            return previous.Length == 0 ? "no marker from an earlier process"
                : previous == identity ? "marker written by this process"
                : "yes: marker from an earlier process found";
        });

        // Time and culture
        Add("T1", "Find time zone by Windows id 'GMT Standard Time'", () => TimeZoneInfo.FindSystemTimeZoneById("GMT Standard Time").BaseUtcOffset.ToString());
        Add("T2", "Find time zone by IANA id 'Europe/Dublin'", () => TimeZoneInfo.FindSystemTimeZoneById("Europe/Dublin").BaseUtcOffset.ToString());
        Add("T2b", "Europe/Dublin: local time and daylight flag for noon UTC on 15 January and 15 July 2026", () =>
        {
            TimeZoneInfo dublin = TimeZoneInfo.FindSystemTimeZoneById("Europe/Dublin");
            string At(int month)
            {
                var utc = new DateTime(2026, month, 15, 12, 0, 0, DateTimeKind.Utc);
                DateTime local = TimeZoneInfo.ConvertTimeFromUtc(utc, dublin);
                return $"{local:HH:mm} (daylight saving: {dublin.IsDaylightSavingTime(local)}, offset {dublin.GetUtcOffset(utc)})";
            }
            return $"January {At(1)}; July {At(7)}; standard name '{dublin.StandardName}', daylight name '{dublin.DaylightName}'";
        });
        Add("T3", "Local time zone and current culture", () =>
            $"time zone '{TimeZoneInfo.Local.Id}', culture '{CultureInfo.CurrentCulture.Name}', UI culture '{CultureInfo.CurrentUICulture.Name}'");
        Add("T4", "Format 1234.5 as currency and 3 November 2026 as a short date in en-IE", () =>
        {
            CultureInfo ie = CultureInfo.GetCultureInfo("en-IE");
            return $"{1234.5m.ToString("C", ie)} and {new DateTime(2026, 11, 3).ToString("d", ie)}";
        });
        Add("T5", "Sort 'apple', 'Äpfel', 'Zebra', 'zebra', 'co-op', 'coop' in en-IE", () =>
        {
            string[] words = ["apple", "Äpfel", "Zebra", "zebra", "co-op", "coop"];
            Array.Sort(words, StringComparer.Create(CultureInfo.GetCultureInfo("en-IE"), ignoreCase: false));
            return string.Join(", ", words);
        });
        Add("T6", "Globalization library in use", () =>
        {
            bool invariant = AppContext.TryGetSwitch("System.Globalization.Invariant", out bool on) && on;
            int index = "\r\n".IndexOf("\n", StringComparison.CurrentCulture);
            return $"invariant mode {invariant}; culture-sensitive IndexOf of LF in CRLF: {index}; collation version {CultureInfo.GetCultureInfo("en-IE").CompareInfo.Version.FullVersion}";
        });

        // Windows-only APIs and native code
        Add("W1", "System.Drawing: create a 10 by 10 bitmap", () =>
        {
            using var bitmap = new System.Drawing.Bitmap(10, 10);
            return $"created, {bitmap.Width} by {bitmap.Height}";
        });
        Add("W2", "Read a registry value", () =>
            Microsoft.Win32.Registry.GetValue(@"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductName", null) is string name
                ? "read: " + (name.StartsWith("Windows", StringComparison.Ordinal) ? "a Windows product name" : "a value")
                : "no value");
        Add("W3", "Windows identity of the process", () =>
        {
            using var identity = System.Security.Principal.WindowsIdentity.GetCurrent();
            return "available; account type: " + (identity.IsSystem ? "system" : identity.Name.Contains('\\') ? "domain or machine account" : "other");
        });
        Add("W4", "Call kernel32.dll (GetTickCount64)", () => GetTickCount64() > 0 ? "called" : "returned zero");
        Add("W5", "Call libc (getpid)", () => getpid() > 0 ? "called" : "returned zero");
        Add("W6", "Start 'cmd.exe /c ver'", () => RunProcess("cmd.exe", "/c ver").StartsWith("Microsoft Windows", StringComparison.Ordinal) ? "ran: Windows version banner" : "ran: other output");
        Add("W7", "Start '/bin/sh -c uname'", () => "ran: " + RunProcess("/bin/sh", "-c uname"));
        Add("W8", "User the process runs as", () =>
            Environment.UserName switch { "root" => "root", "app" => "app", var other when other.Length > 0 => "a non-root account", _ => "(empty)" }
            + (OperatingSystem.IsWindows() ? "" : $", uid {geteuid()}"));
        Add("W9", "Open the CurrentUser/My certificate store", () =>
        {
            using var store = new X509Store(StoreName.My, StoreLocation.CurrentUser);
            store.Open(OpenFlags.ReadOnly);
            return $"opened, {store.Certificates.Count} certificate(s)";
        });
        Add("W10", "Logging providers registered by the default host", () =>
            string.Join(", ", services.GetServices<ILoggerProvider>().Select(p => p.GetType().Name).Order()));

        // Data protection
        Add("D1", "Data protection: round trip, and where the key ring is kept", () =>
        {
            IDataProtector protector = services.GetRequiredService<IDataProtectionProvider>().CreateProtector("probe");
            string roundTrip = protector.Unprotect(protector.Protect("ok"));
            string home = Environment.GetEnvironmentVariable("HOME") ?? "";
            (string Label, string Path)[] places =
            [
                ("HOME/ASP.NET/DataProtection-Keys", Path.Combine(home, "ASP.NET", "DataProtection-Keys")),
                ("user profile .aspnet/DataProtection-Keys", Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".aspnet", "DataProtection-Keys")),
                ("local application data ASP.NET/DataProtection-Keys", Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ASP.NET", "DataProtection-Keys")),
            ];
            var found = places.Where(p => Directory.Exists(p.Path)).Select(p =>
            {
                string[] files = Directory.GetFiles(p.Path, "key-*.xml");
                string protection = files.Length == 0 ? "no key files"
                    : File.ReadAllText(files[0]) is var xml && xml.Contains("encryptedSecret", StringComparison.Ordinal)
                        ? "key encrypted at rest (" + (xml.Contains("dpapi", StringComparison.OrdinalIgnoreCase) ? "DPAPI" : "other") + ")"
                        : "key stored unencrypted";
                return $"{p.Label}: {files.Length} key file(s), {protection}";
            }).ToArray();
            return $"round trip {roundTrip}; " + (found.Length == 0 ? "no key directory found (keys in memory only)" : string.Join("; ", found));
        });

        // Process and host
        Add("H1", "Container or virtual machine signals", () =>
            $"DOTNET_RUNNING_IN_CONTAINER={Environment.GetEnvironmentVariable("DOTNET_RUNNING_IN_CONTAINER") ?? "(not set)"}; /.dockerenv exists: {File.Exists("/.dockerenv")}");
        Add("H2", "Port and URL settings the platform passes to the app", () =>
            string.Join("; ", new[] { "PORT", "WEBSITES_PORT", "ASPNETCORE_URLS", "ASPNETCORE_HTTP_PORTS", "HTTP_PLATFORM_PORT", "ASPNETCORE_PORT", "ASPNETCORE_IIS_PHYSICAL_PATH" }
                .Select(name => $"{name}={(Environment.GetEnvironmentVariable(name) is { Length: > 0 } value ? (name.Contains("PATH") ? "(set)" : HostPart().Replace(value, "//<host>")) : "(not set)")}")));
        Add("H3", "Forwarded headers setting", () =>
            $"ASPNETCORE_FORWARDEDHEADERS_ENABLED={Environment.GetEnvironmentVariable("ASPNETCORE_FORWARDEDHEADERS_ENABLED") ?? "(not set)"}");

        try { Directory.Delete(scratch, recursive: true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        return results;
    }

    /// <summary>What the application sees of the request, without any address or host name.</summary>
    public static object Request(HttpContext context)
    {
        string[] interesting =
        [
            "X-Forwarded-For", "X-Forwarded-Proto", "X-Forwarded-Host", "X-Forwarded-TlsVersion", "X-Original-URL", "X-Original-For",
            "X-Original-Proto", "X-ARR-SSL", "X-ARR-LOG-ID", "X-AppService-Proto", "X-Client-IP", "X-Client-Port", "X-SITE-DEPLOYMENT-ID",
            "WAS-DEFAULT-HOSTNAME", "DISGUISED-HOST", "X-WAWS-Unencoded-URL", "Max-Forwards", "X-MS-CLIENT-PRINCIPAL-NAME", "CLIENT-IP",
        ];
        IPAddress? remote = context.Connection.RemoteIpAddress;
        return new
        {
            scheme = context.Request.Scheme,
            isHttps = context.Request.IsHttps,
            protocol = context.Request.Protocol,
            hostMatchesPublicName = context.Request.Host.Host.EndsWith(".azurewebsites.net", StringComparison.OrdinalIgnoreCase),
            hostHasPort = context.Request.Host.Port is not null,
            remoteAddressKind = remote is null ? "none"
                : IPAddress.IsLoopback(remote) ? "loopback"
                : IsPrivate(remote) ? "private range"
                : "public",
            forwardedForFirstIsPublic = context.Request.Headers["X-Forwarded-For"].ToString().Split(',')[0].Split(':')[0] is { Length: > 0 } first
                && IPAddress.TryParse(first, out IPAddress? parsed) && !IsPrivate(parsed) && !IPAddress.IsLoopback(parsed),
            headersPresent = interesting.Where(h => context.Request.Headers.ContainsKey(h)).ToArray(),
            forwardedProto = context.Request.Headers["X-Forwarded-Proto"].ToString(),
            pathBase = context.Request.PathBase.Value,
        };
    }

    private static bool IsPrivate(IPAddress address)
    {
        if (address.IsIPv4MappedToIPv6) address = address.MapToIPv4();
        byte[] b = address.GetAddressBytes();
        return b.Length == 4
            ? b[0] == 10 || (b[0] == 172 && b[1] is >= 16 and <= 31) || (b[0] == 192 && b[1] == 168) || (b[0] == 169 && b[1] == 254) || (b[0] == 100 && b[1] is >= 64 and <= 127)
            : address.IsIPv6LinkLocal || address.IsIPv6SiteLocal || (b[0] & 0xFE) == 0xFC;
    }

    private static string RunProcess(string file, string arguments)
    {
        using var process = Process.Start(new ProcessStartInfo(file, arguments) { RedirectStandardOutput = true, UseShellExecute = false })
            ?? throw new InvalidOperationException("no process");
        string output = process.StandardOutput.ReadToEnd().Trim();
        process.WaitForExit(5000);
        return output.Split('\n')[0].Trim();
    }

    /// <summary>The form of a path without the parts that name the site: drive or root, then the fixed segments.</summary>
    private static string Shape(string path)
    {
        if (path.Length == 0 || path.StartsWith('(')) return path;
        string[] parts = path.Split(['/', '\\'], StringSplitOptions.RemoveEmptyEntries);
        string[] known = ["home", "site", "wwwroot", "tmp", "local", "Temp", "LocalSiteRoot", "ASP.NET", "C:", "D:", "app", "var", "data", "LogFiles"];
        return (path[0] is '/' or '\\' ? path[0].ToString() : "") + string.Join(path.Contains('\\') ? "\\" : "/", parts.Select(p => known.Contains(p, StringComparer.OrdinalIgnoreCase) ? p : "…"));
    }

    private static string Scrub(string text) =>
        Paths().Replace(Addresses().Replace(text, "<address>"), m => Shape(m.Value));

    [System.Text.RegularExpressions.GeneratedRegex(@"\b\d{1,3}(\.\d{1,3}){3}\b")]
    private static partial System.Text.RegularExpressions.Regex Addresses();

    [System.Text.RegularExpressions.GeneratedRegex(@"([A-Za-z]:\\|/)[^\s'""]+")]
    private static partial System.Text.RegularExpressions.Regex Paths();

    [System.Text.RegularExpressions.GeneratedRegex(@"//[^:/;]+")]
    private static partial System.Text.RegularExpressions.Regex HostPart();

    [DllImport("kernel32.dll")]
    private static extern ulong GetTickCount64();

    [DllImport("libc")]
    private static extern int getpid();

    [DllImport("libc")]
    private static extern uint geteuid();
}
