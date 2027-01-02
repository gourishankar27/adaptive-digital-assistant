using System.IO;
using System.Net;
using System.Net.Http;
using System.Text;
using Ada.Client;

namespace Ada.Client.Tests;

internal sealed record Call(string Method, string Path, string Body, string? Token);

/// <summary>Stands in for ADA. Nothing here opens a socket.</summary>
internal sealed class FakeAda
{
    public static readonly Guid Owner = Guid.Parse("11111111-1111-1111-1111-111111111111");
    public static readonly Guid SessionId = Guid.Parse("22222222-2222-2222-2222-222222222222");
    private int tokens;

    public List<Call> Calls { get; } = [];
    public MemoryVault Vault { get; } = new();
    public TestClock Clock { get; } = new();
    public Guid Me { get; set; } = Owner;
    public bool Streaming { get; set; } = true;
    public bool Ready { get; set; } = true;
    /// <summary>Answers a route before the usual ones. Return null to fall through.</summary>
    public Func<Call, HttpResponseMessage?> Route { get; set; } = _ => null;
    public Func<Call, Task>? BeforeAnswer { get; set; }
    public string Access => $"access-{tokens}";
    public string Refresh => $"refresh-{tokens}";

    public (AdaApi Api, Session Session) Open()
    {
        Assert.True(ServerAddress.TryParse("http://127.0.0.1:18770", out var address, out _));
        var http = new AdaHttp(address, () => new Handler(this));
        var session = new Session(http, Vault, Clock);
        return (new AdaApi(http, session), session);
    }

    public async Task<(AdaApi Api, Session Session)> SignedInAsync()
    {
        var open = Open();
        await open.Session.SignInAsync("sam", "not-a-real-password");
        Calls.Clear();
        return open;
    }

    public int Count(string path) => Calls.Count(c => c.Path == path);

    public static HttpResponseMessage Json(string body, HttpStatusCode status = HttpStatusCode.OK) =>
        new(status) { Content = new StringContent(body, Encoding.UTF8, "application/json") };
    public static HttpResponseMessage Refuse(int status, string code) => Json($$"""{"detail":"{{code}}"}""", (HttpStatusCode)status);
    public static HttpResponseMessage Events(string body) => new(HttpStatusCode.OK) { Content = new StringContent(body, Encoding.UTF8, "text/event-stream") };
    public static HttpRequestException NoConnection() => new(HttpRequestError.ConnectionError, "refused");

    private string Tokens()
    {
        tokens++;
        var expires = Clock.GetUtcNow().AddMinutes(15).ToUnixTimeMilliseconds();
        return $$"""{"access_token":"{{Access}}","refresh_token":"{{Refresh}}","session_id":"{{SessionId}}","access_expires_at":{{expires}},"expires_at":{{expires + 1}}}""";
    }

    private HttpResponseMessage Answer(Call call)
    {
        if (Route(call) is { } custom) return custom;
        return call.Path switch
        {
            "/health/ready" when Ready => Json("""{"status":"ready","schema":"0024"}"""),
            "/health/ready" => throw NoConnection(),
            "/v1/auth/login" => Json(Tokens()),
            "/v1/auth/refresh" when call.Body.Contains($"\"{Refresh}\"") => Json(Tokens()),
            "/v1/auth/logout" => Json("""{"status":"signed_out"}"""),
            _ when call.Token != Access => Refuse(401, "authentication_required"),
            "/v1/me" => Json($$"""{"id":"{{Me}}","name":"Sam","data_epoch":0}"""),
            "/v1/capabilities" => Json($$"""{"api_version":"v1","authority":"server","chat":true,"streaming":{{(Streaming ? "true" : "false")}}}"""),
            _ => Refuse(404, "not_found"),
        };
    }

    private sealed class Handler(FakeAda ada) : HttpMessageHandler
    {
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancel)
        {
            var body = request.Content is null ? "" : await request.Content.ReadAsStringAsync(cancel);
            var call = new Call(request.Method.Method, request.RequestUri!.AbsolutePath, body, request.Headers.Authorization?.Parameter);
            lock (ada.Calls) ada.Calls.Add(call);
            if (ada.BeforeAnswer is { } pause) await pause(call).WaitAsync(cancel);
            return ada.Answer(call);
        }
    }
}

internal sealed class MemoryVault : ICredentialVault
{
    public string? Secret { get; set; }
    public string? Read() => Secret;
    public void Write(string secret) => Secret = secret;
    public void Delete() => Secret = null;
}

internal sealed class TestClock : TimeProvider
{
    private DateTimeOffset now = new(2026, 12, 29, 12, 0, 0, TimeSpan.Zero);
    public override DateTimeOffset GetUtcNow() => now;
    public void Advance(TimeSpan by) => now += by;
}
