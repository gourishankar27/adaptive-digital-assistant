using System.Diagnostics;
using System.IO;
using System.Text.Json;
using Ada.Client;

namespace Ada.Desktop.Shell;

/// <summary>
/// Finds ADA when it runs on this PC: asks the local Tailscale app for this PC's own private name,
/// then checks that ADA answers there over HTTPS. Nothing is sent to anyone else.
/// </summary>
public static class ServerFinder
{
    public static async Task<ServerAddress?> FindAsync(CancellationToken cancel)
    {
        var name = await OwnNameAsync(cancel);
        if (name is null || !ServerAddress.TryParse("https://" + name, out var address, out _)) return null;
        using var http = new AdaHttp(address);
        return await new AdaApi(http, new Session(http, new NoVault())).IsReadyAsync(cancel) ? address : null;
    }

    private static async Task<string?> OwnNameAsync(CancellationToken cancel)
    {
        var program = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "Tailscale", "tailscale.exe");
        if (!File.Exists(program)) return null;
        using var process = Process.Start(new ProcessStartInfo(program, "status --json --peers=false")
        {
            UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
        });
        if (process is null) return null;
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        limit.CancelAfter(TimeSpan.FromSeconds(6));
        try
        {
            var text = await process.StandardOutput.ReadToEndAsync(limit.Token);
            using var document = JsonDocument.Parse(text);
            return document.RootElement.GetProperty("Self").GetProperty("DNSName").GetString()?.TrimEnd('.') is { Length: > 0 } name ? name : null;
        }
        catch (Exception error) when (error is JsonException or KeyNotFoundException or InvalidOperationException or OperationCanceledException)
        {
            return null;
        }
    }

    private sealed class NoVault : ICredentialVault
    {
        public string? Read() => null;
        public void Write(string secret) { }
        public void Delete() { }
    }
}
