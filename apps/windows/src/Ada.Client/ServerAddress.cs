using System.Diagnostics.CodeAnalysis;
using System.Net;

namespace Ada.Client;

/// <summary>
/// The one server this app talks to. HTTPS everywhere, except plain HTTP to this same PC,
/// which never leaves the machine. Database and model ports are refused outright.
/// </summary>
public sealed record ServerAddress
{
    private static readonly int[] Forbidden = [5432, 5433, 11434];

    private ServerAddress(Uri origin) => Origin = origin;

    public Uri Origin { get; }
    public string Text => Origin.GetLeftPart(UriPartial.Authority);
    public string Host => Origin.Host;
    public bool IsThisPc => IsLoopback(Origin);

    public static bool TryParse(string? text, [NotNullWhen(true)] out ServerAddress? address, out string problem)
    {
        address = null;
        text = text?.Trim() ?? "";
        if (text.Length == 0)
        {
            problem = "Enter your ADA address.";
            return false;
        }
        if (!text.Contains("://", StringComparison.Ordinal)) text = "https://" + text;
        if (!Uri.TryCreate(text, UriKind.Absolute, out var uri) || uri.Host.Length == 0 ||
            uri.Scheme is not ("https" or "http"))
        {
            problem = "That does not look like an address. It should look like https://your-pc.your-tailnet.ts.net";
            return false;
        }
        if (uri.AbsolutePath != "/" || uri.Query.Length > 0 || uri.Fragment.Length > 0 || uri.UserInfo.Length > 0)
        {
            problem = "Use only the first part of the address, with nothing after the name.";
            return false;
        }
        if (uri.Scheme == "http" && !IsLoopback(uri))
        {
            problem = "ADA needs a secure address that starts with https://";
            return false;
        }
        if (Forbidden.Contains(uri.Port))
        {
            problem = "That is a database or model port, not ADA.";
            return false;
        }
        address = new ServerAddress(new Uri(uri.GetLeftPart(UriPartial.Authority) + "/"));
        problem = "";
        return true;
    }

    private static bool IsLoopback(Uri uri) =>
        uri.Host.Equals("localhost", StringComparison.OrdinalIgnoreCase) ||
        (IPAddress.TryParse(uri.Host.Trim('[', ']'), out var ip) && IPAddress.IsLoopback(ip));
}
