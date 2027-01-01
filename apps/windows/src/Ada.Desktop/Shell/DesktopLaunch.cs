using Ada.Client;

namespace Ada.Desktop.Shell;

internal sealed record FixtureIdentity(string Kind, string Instance);

/// <summary>Parse before activating a window, registering a hot key or reading a vault.</summary>
internal sealed record DesktopLaunch(string Profile, ServerAddress? Fixture, string? Instance)
{
    internal static DesktopLaunch? Parse(string[] args, string? instance)
    {
        string? profile = null;
        ServerAddress? fixture = null;
        var tray = false;
        for (var i = 0; i < args.Length; i++)
        {
            switch (args[i])
            {
                case "--tray" when !tray:
                    tray = true;
                    break;
                case "--profile" when profile is null && i + 1 < args.Length:
                    profile = args[++i];
                    if (profile.Length is < 1 or > 64 || !profile.All(char.IsAsciiLetterOrDigit) ||
                        profile.Equals("owner", StringComparison.OrdinalIgnoreCase)) return null;
                    break;
                case "--fixture" when fixture is null && i + 1 < args.Length:
                    if (!int.TryParse(args[++i], out var port) || port is < 1024 or > 65535 or 8000 or 18764 ||
                        !ServerAddress.TryParse($"http://127.0.0.1:{port}", out fixture, out _)) return null;
                    break;
                default:
                    return null;
            }
        }
        if (fixture is null) return instance is null ? new(profile ?? "owner", null, null) : null;
        if (tray || profile is null || !profile.StartsWith("AdaTest", StringComparison.Ordinal) ||
            profile.Length < 10 || !Guid.TryParseExact(instance, "N", out _)) return null;
        return new(profile, fixture, instance);
    }

    internal bool Matches(FixtureIdentity identity) => Fixture is not null &&
        identity.Kind == "ada-windows-test-v1" && identity.Instance == Instance;

    internal async Task<bool> VerifyAsync()
    {
        if (Fixture is null) return true;
        using var client = new AdaHttp(Fixture);
        try
        {
            var reply = await client.SendAsync<FixtureIdentity>(System.Net.Http.HttpMethod.Get,
                "__test__/identity", null, null, CancellationToken.None, TimeSpan.FromSeconds(3));
            return Matches(reply);
        }
        catch (Exception e) when (e is AdaException or OperationCanceledException) { return false; }
    }
}

internal sealed class FixtureStartup : IStartupList
{
    public string? Get(string name) => null;
    public void Set(string name, string command) => throw new UnauthorizedAccessException();
    public void Remove(string name) => throw new UnauthorizedAccessException();
}

internal sealed class FixtureVault : ICredentialVault
{
    private string? value;
    public string? Read() => value;
    public void Write(string secret) => value = secret;
    public void Delete() => value = null;
}
