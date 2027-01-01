using System.Net;
using System.Net.Http.Headers;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace Ada.Client;

/// <summary>
/// Plain authenticated HTTP to one origin. No redirects, cookies, proxy or logging.
/// Every failure becomes an <see cref="AdaException"/> that says whether the request was sent.
/// </summary>
public sealed class AdaHttp : IDisposable
{
    public const int MaxBody = 4 * 1024 * 1024;
    private static readonly UTF8Encoding Strict = new(false, true);
    private readonly HttpClient client;
    private readonly HttpClient oneShot;

    public static readonly JsonSerializerOptions Json = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        PropertyNameCaseInsensitive = false,
    };

    public AdaHttp(ServerAddress server, Func<HttpMessageHandler>? handler = null)
    {
        Server = server;
        client = Build(handler?.Invoke() ?? Sockets(TimeSpan.FromMinutes(2)));
        // Used only for sign-in renewal. A fresh connection each time means a failure to connect
        // proves the one-use renewal token was not spent.
        oneShot = Build(handler?.Invoke() ?? Sockets(TimeSpan.Zero));
    }

    public ServerAddress Server { get; }

    private HttpClient Build(HttpMessageHandler handler) => new(handler)
    {
        BaseAddress = Server.Origin,
        Timeout = Timeout.InfiniteTimeSpan,
    };

    private static SocketsHttpHandler Sockets(TimeSpan lifetime) => new()
    {
        AllowAutoRedirect = false,
        UseCookies = false,
        UseProxy = false,
        PooledConnectionLifetime = lifetime,
        PooledConnectionIdleTimeout = TimeSpan.FromSeconds(30),
        ConnectTimeout = TimeSpan.FromSeconds(12),
        ConnectCallback = Connector.ConnectAsync,
    };

    public async Task<T> SendAsync<T>(HttpMethod method, string path, object? body, string? token,
        CancellationToken cancel, TimeSpan? timeout = null, bool freshConnection = false)
    {
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        limit.CancelAfter(timeout ?? TimeSpan.FromSeconds(30));
        using var request = Request(method, path, body, token);
        try
        {
            using var response = await (freshConnection ? oneShot : client)
                .SendAsync(request, HttpCompletionOption.ResponseHeadersRead, limit.Token).ConfigureAwait(false);
            var bytes = await ReadAsync(response, limit.Token).ConfigureAwait(false);
            if (!response.IsSuccessStatusCode) throw Refusal(response, bytes);
            try
            {
                return JsonSerializer.Deserialize<T>(bytes, Json) ?? throw new AdaException(Failure.Unexpected);
            }
            catch (JsonException error)
            {
                throw new AdaException(Failure.Unexpected, inner: error);
            }
        }
        catch (Exception error) when (error is not AdaException)
        {
            throw Translate(error, cancel, limit.IsCancellationRequested);
        }
    }

    /// <summary>Opens a typed stream from the configured ADA server. The caller disposes the response.</summary>
    public async Task<HttpResponseMessage> OpenStreamAsync(string path, string token, CancellationToken cancel, object? post = null,
        string? mediaType = null)
    {
        var media = mediaType ?? (post is null ? "text/event-stream" : "application/x-ndjson");
        using var request = Request(post is null ? HttpMethod.Get : HttpMethod.Post, path, post, token);
        request.Headers.Accept.Clear();
        request.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue(media));
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        limit.CancelAfter(TimeSpan.FromSeconds(30));
        try
        {
            var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, limit.Token).ConfigureAwait(false);
            if (response.IsSuccessStatusCode && response.Content.Headers.ContentType?.MediaType == media)
                return response;
            using (response)
            {
                if (response.IsSuccessStatusCode) throw new AdaException(Failure.Unexpected);
                throw Refusal(response, await ReadAsync(response, limit.Token).ConfigureAwait(false));
            }
        }
        catch (Exception error) when (error is not AdaException)
        {
            throw Translate(error, cancel, limit.IsCancellationRequested);
        }
    }

    private static HttpRequestMessage Request(HttpMethod method, string path, object? body, string? token)
    {
        if (path.StartsWith('/') || path.Contains("..", StringComparison.Ordinal) || path.Contains("://", StringComparison.Ordinal))
            throw new ArgumentException("Use a route relative to the ADA server.", nameof(path));
        var request = new HttpRequestMessage(method, path);
        request.Headers.Accept.Add(new MediaTypeWithQualityHeaderValue("application/json"));
        if (token is not null) request.Headers.Authorization = new AuthenticationHeaderValue("Bearer", token);
        if(body is DocumentBytes doc)
        {
            request.Content=new ByteArrayContent(doc.Bytes);
            request.Content.Headers.ContentType = new MediaTypeHeaderValue(doc.Media);
        }
        else if (body is not null)
        {
            request.Content = new ByteArrayContent(JsonSerializer.SerializeToUtf8Bytes(body, body.GetType(), Json));
            request.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json");
        }
        return request;
    }

    private static async Task<byte[]> ReadAsync(HttpResponseMessage response, CancellationToken cancel)
    {
        await using var stream = await response.Content.ReadAsStreamAsync(cancel).ConfigureAwait(false);
        using var buffer = new MemoryStream();
        var chunk = new byte[16 * 1024];
        int read;
        while ((read = await stream.ReadAsync(chunk, cancel).ConfigureAwait(false)) > 0)
        {
            if (buffer.Length + read > MaxBody) throw new AdaException(Failure.TooLarge);
            buffer.Write(chunk, 0, read);
        }
        return buffer.ToArray();
    }

    private static AdaException Refusal(HttpResponseMessage response, byte[] bytes)
    {
        var code = "";
        try
        {
            using var document = JsonDocument.Parse(Strict.GetString(bytes));
            if (document.RootElement.ValueKind == JsonValueKind.Object &&
                document.RootElement.TryGetProperty("detail", out var detail) && detail.ValueKind == JsonValueKind.String &&
                detail.GetString() is { Length: < 100 } text && text.All(c => char.IsAsciiLetterOrDigit(c) || c == '_'))
                code = text;
        }
        catch (Exception error) when (error is JsonException or DecoderFallbackException) { }
        var status = (int)response.StatusCode;
        var failure = status switch
        {
            401 => Failure.SignedOut,
            403 or 404 => Failure.Hidden,
            409 => Failure.Changed,
            410 => Failure.Expired,
            400 or 415 or 422 => Failure.Invalid,
            413 => Failure.TooLarge,
            408 or 429 or 503 => Failure.Busy,
            >= 500 => Failure.Server,
            _ => Failure.Unexpected,
        };
        return new AdaException(failure, code, status, response.Headers.RetryAfter?.Delta);
    }

    private static Exception Translate(Exception error, CancellationToken cancel, bool timedOut)
    {
        if (error is OperationCanceledException && cancel.IsCancellationRequested) return error;
        // Cancelled by neither the caller nor our own limit: the connection itself timed out.
        if (error is OperationCanceledException && !timedOut) return new AdaException(Failure.Offline, inner: error);
        return error is HttpRequestException
        {
            HttpRequestError: HttpRequestError.NameResolutionError or HttpRequestError.ConnectionError
                or HttpRequestError.SecureConnectionError
        }
            ? new AdaException(Failure.Offline, inner: error)
            : new AdaException(Failure.Uncertain, inner: error);
    }

    public void Dispose()
    {
        client.Dispose();
        oneShot.Dispose();
    }
}

/// <summary>
/// Tries every address of the server and keeps the first that answers. A laptop reaching itself
/// over Tailscale can time out on IPv4 while IPv6 works, and Windows may list only the IPv4 one,
/// so this also tries the PC's own other addresses. The certificate is still checked for the name.
/// </summary>
internal static class Connector
{
    private static readonly TimeSpan Stagger = TimeSpan.FromMilliseconds(250);

    public static async ValueTask<Stream> ConnectAsync(SocketsHttpConnectionContext context, CancellationToken cancel)
    {
        var target = context.DnsEndPoint;
        var addresses = IPAddress.TryParse(target.Host.Trim('[', ']'), out var literal)
            ? [literal]
            : WithOwn(await Dns.GetHostAddressesAsync(target.Host, cancel).ConfigureAwait(false), OwnAddresses());
        var socket = await RaceAsync(Interleave(addresses), async (address, stop) =>
        {
            var candidate = new Socket(address.AddressFamily, SocketType.Stream, ProtocolType.Tcp) { NoDelay = true };
            try
            {
                await candidate.ConnectAsync(new IPEndPoint(address, target.Port), stop).ConfigureAwait(false);
                return candidate;
            }
            catch
            {
                candidate.Dispose();
                throw;
            }
        }, Stagger, cancel).ConfigureAwait(false);
        return new NetworkStream(socket, ownsSocket: true);
    }

    /// <summary>When a found address belongs to this PC, adds the other addresses of the same network connection.</summary>
    internal static IPAddress[] WithOwn(IReadOnlyList<IPAddress> found, IEnumerable<IReadOnlyList<IPAddress>> connections) =>
        [.. found, .. connections.Where(own => own.Any(found.Contains)).SelectMany(own => own).Where(a => !a.IsIPv6LinkLocal && !found.Contains(a))];

    private static List<IReadOnlyList<IPAddress>> OwnAddresses()
    {
        try
        {
            return [.. NetworkInterface.GetAllNetworkInterfaces()
                .Where(n => n.OperationalStatus == OperationalStatus.Up && n.NetworkInterfaceType != NetworkInterfaceType.Loopback)
                .Select(n => (IReadOnlyList<IPAddress>)[.. n.GetIPProperties().UnicastAddresses.Select(a => a.Address)])];
        }
        catch (NetworkInformationException) { return []; }
    }

    internal static List<IPAddress> Interleave(IEnumerable<IPAddress> addresses)
    {
        var all = addresses.Distinct().ToList();
        var six = new Queue<IPAddress>(all.Where(a => a.AddressFamily == AddressFamily.InterNetworkV6));
        var four = new Queue<IPAddress>(all.Where(a => a.AddressFamily == AddressFamily.InterNetwork));
        var result = new List<IPAddress>();
        while (six.Count + four.Count > 0)
        {
            if (six.TryDequeue(out var a)) result.Add(a);
            if (four.TryDequeue(out var b)) result.Add(b);
        }
        return result;
    }

    internal static async Task<T> RaceAsync<T>(IReadOnlyList<IPAddress> addresses,
        Func<IPAddress, CancellationToken, Task<T>> connect, TimeSpan stagger, CancellationToken cancel) where T : IDisposable
    {
        if (addresses.Count == 0) throw new SocketException((int)SocketError.HostNotFound);
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        var running = new List<Task<T>>();
        var next = 0;
        Exception? last = null;
        try
        {
            while (true)
            {
                if (next < addresses.Count) running.Add(connect(addresses[next++], stop.Token));
                if (running.Count == 0) throw last ?? new SocketException((int)SocketError.HostUnreachable);
                var wait = next < addresses.Count ? Task.Delay(stagger, stop.Token) : null;
                var finished = await Task.WhenAny(wait is null ? running : running.Append(wait)).ConfigureAwait(false);
                if (finished is not Task<T> attempt)
                {
                    cancel.ThrowIfCancellationRequested();
                    continue;
                }
                running.Remove(attempt);
                if (attempt.IsCompletedSuccessfully) return attempt.Result;
                cancel.ThrowIfCancellationRequested();
                last = attempt.Exception?.GetBaseException() ?? last;
            }
        }
        finally
        {
            stop.Cancel();
            // A second socket that wins just after the first one must not leak.
            foreach (var loser in running)
                _ = loser.ContinueWith(t => { if (t.IsCompletedSuccessfully) t.Result.Dispose(); else _ = t.Exception; }, TaskScheduler.Default);
        }
    }
}
