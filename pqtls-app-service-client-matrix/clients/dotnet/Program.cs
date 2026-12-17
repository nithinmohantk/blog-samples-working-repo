using System.Net.Security;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text;

// Two connections, the way applications make them: a raw SslStream and an HttpClient request.
var host = args[0];
Console.WriteLine($"dotnet {Environment.Version} | {RuntimeInformation.OSDescription} | {RuntimeInformation.ProcessArchitecture}");

try
{
    using var tcp = new TcpClient();
    using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(20));
    await tcp.ConnectAsync(host, 443, timeout.Token);
    await using var tls = new SslStream(tcp.GetStream());
    await tls.AuthenticateAsClientAsync(new SslClientAuthenticationOptions { TargetHost = host }, timeout.Token);
    Console.WriteLine($"result: SslStream {tls.SslProtocol} {tls.NegotiatedCipherSuite}");

    var request = Encoding.ASCII.GetBytes($"HEAD / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n");
    await tls.WriteAsync(request, timeout.Token);
}
catch (Exception error)
{
    Console.WriteLine($"result: SslStream failed: {error.GetType().Name}: {error.InnerException?.Message ?? error.Message}");
    Environment.ExitCode = 1;
}

try
{
    using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(20) };
    using var response = await http.GetAsync($"https://{host}/", HttpCompletionOption.ResponseHeadersRead);
    Console.WriteLine($"result: HttpClient HTTP/{response.Version} status {(int)response.StatusCode}");
}
catch (Exception error)
{
    Console.WriteLine($"result: HttpClient failed: {error.GetType().Name}: {error.InnerException?.Message ?? error.Message}");
    Environment.ExitCode = 1;
}
