using System.Runtime.CompilerServices;
using System.Text;
using System.Text.Json;

namespace Ada.Client;

internal sealed record ServerEvent(string Kind, string Data);

internal static class EventReader
{
    /// <summary>Reads server-sent events. A frame that never ends is refused instead of buffered forever.</summary>
    public static async IAsyncEnumerable<ServerEvent> ReadAsync(Stream stream, TimeSpan silence,
        [EnumeratorCancellation] CancellationToken cancel)
    {
        using var reader = new StreamReader(stream, new UTF8Encoding(false, true));
        var data = new StringBuilder();
        var kind = "";
        while (true)
        {
            // The server sends a keepalive four times a second, so silence means the link is dead.
            using var quiet = CancellationTokenSource.CreateLinkedTokenSource(cancel);
            quiet.CancelAfter(silence);
            string? line;
            try
            {
                line = await reader.ReadLineAsync(quiet.Token).ConfigureAwait(false);
            }
            catch (OperationCanceledException) when (!cancel.IsCancellationRequested)
            {
                throw new AdaException(Failure.Uncertain);
            }
            catch (Exception error) when (error is IOException or HttpRequestException)
            {
                throw new AdaException(Failure.Uncertain, inner: error);
            }
            catch (DecoderFallbackException error)
            {
                throw new AdaException(Failure.Unexpected, inner: error);
            }
            if (line is null) yield break;
            if (line.Length == 0)
            {
                if (data.Length > 0) yield return new ServerEvent(kind, data.ToString());
                data.Clear();
                kind = "";
            }
            else if (line.StartsWith("event:", StringComparison.Ordinal)) kind = line[6..].Trim();
            else if (line.StartsWith("data:", StringComparison.Ordinal))
            {
                if (data.Length + line.Length > 256 * 1024) throw new AdaException(Failure.TooLarge);
                if (data.Length > 0) data.Append('\n');
                data.Append(line.AsSpan(5).TrimStart(' '));
            }
        }
    }
}

/// <summary>One answer as it is written. <see cref="Text"/> always holds everything received so far.</summary>
public sealed record ReplyUpdate(string Text, bool Finished, Reply? Reply = null, string State = "running");

public sealed partial class AdaApi
{
    /// <summary>
    /// Sends a message and follows the answer. The request identifier is recorded before anything is
    /// sent, so a dropped connection is settled by looking the request up instead of asking twice.
    /// </summary>
    public async IAsyncEnumerable<ReplyUpdate> AskAsync(Guid conversation, Guid request, string text, bool useMemory, bool useDocuments,
        [EnumeratorCancellation] CancellationToken cancel = default)
    {
        session.Track(new PendingReply(request, conversation));
        var body = new ChatInput(request, text, useMemory, useDocuments);
        if (!session.Capabilities.Streaming)
        {
            var whole = await SettleAsync(() => session.SendAsync<Reply>(HttpMethod.Post, $"v1/conversations/{conversation}/messages",
                body, cancel, TimeSpan.FromMinutes(5)), request, conversation, cancel).ConfigureAwait(false);
            yield return Finish(whole, conversation);
            yield break;
        }
        StreamStatus? status = null;
        try
        {
            status = await session.SendAsync<StreamStatus>(HttpMethod.Post, $"v1/conversations/{conversation}/stream-requests",
                body, cancel).ConfigureAwait(false);
        }
        catch (AdaException error) when (error.Failure is not (Failure.Uncertain or Failure.Unexpected))
        {
            session.Track(null);
            throw;
        }
        catch (AdaException error) when (error.Failure == Failure.Uncertain) { /* Look it up below. */ }
        try
        {
            status ??= await StatusAsync(request, cancel).ConfigureAwait(false);
        }
        catch (AdaException error) when (error.Failure == Failure.Hidden)
        {
            // ADA has no such request, so the message never arrived and is safe to send again.
            session.Track(null);
            throw new AdaException(Failure.Offline, "not_received", inner: error);
        }
        await foreach (var update in FollowAsync(status, conversation, cancel).ConfigureAwait(false)) yield return update;
    }

    /// <summary>Picks up an answer that was still being written when the app closed or lost contact.</summary>
    public async IAsyncEnumerable<ReplyUpdate> ContinueAsync(PendingReply pending, [EnumeratorCancellation] CancellationToken cancel = default)
    {
        StreamStatus? status = null;
        Reply? whole = null;
        try
        {
            if (session.Capabilities.Streaming) status = await StatusAsync(pending.RequestId, cancel).ConfigureAwait(false);
            else whole = await RequestAsync(pending.RequestId, cancel).ConfigureAwait(false);
        }
        catch (AdaException error) when (error.Failure == Failure.Hidden)
        {
            session.Track(null);
            throw;
        }
        if (whole is not null) yield return Finish(whole, pending.ConversationId);
        else
            await foreach (var update in FollowAsync(status!, pending.ConversationId, cancel).ConfigureAwait(false)) yield return update;
    }

    public Task<StreamStatus> StatusAsync(Guid request, CancellationToken cancel = default) =>
        session.SendAsync<StreamStatus>(HttpMethod.Get, $"v1/requests/{request}/stream-status", null, cancel);

    public Task<Reply> RequestAsync(Guid request, CancellationToken cancel = default) =>
        session.SendAsync<Reply>(HttpMethod.Get, $"v1/requests/{request}", null, cancel);

    public Task<CancelReceipt> StopAsync(Guid request, int attempt, CancellationToken cancel = default) =>
        session.SendAsync<CancelReceipt>(HttpMethod.Post, $"v1/requests/{request}/cancel", new CancelInput(attempt), cancel);

    private async IAsyncEnumerable<ReplyUpdate> FollowAsync(StreamStatus status, Guid conversation,
        [EnumeratorCancellation] CancellationToken cancel)
    {
        Check(status.ConversationId == conversation);
        var request = status.RequestId;
        var failures = 0;
        string? refused = null;
        while (true)
        {
            Attempt = (request, status.Attempt);
            var text = new StringBuilder(status.Provisional);
            var cursor = status.Sequence;
            if (Ended(status.StreamState) || !status.Available)
            {
                if (status.Result.Status != "running")
                {
                    yield return Finish(status.Result, conversation, status.StreamState);
                    yield break;
                }
            }
            else
            {
                yield return new ReplyUpdate(text.ToString(), false, State: status.StreamState);
                await using var events = Events(request, status.Attempt, cursor, refused, cancel).GetAsyncEnumerator(cancel);
                while (true)
                {
                    ServerEvent? next;
                    try
                    {
                        next = await events.MoveNextAsync().ConfigureAwait(false) ? events.Current : null;
                    }
                    catch (AdaException error) when (error.Failure is Failure.Uncertain or Failure.Offline or Failure.Busy or Failure.Changed)
                    {
                        next = null;
                    }
                    if (next is null or { Kind: "reset_required" }) break;
                    if (next.Kind == "access_lost")
                    {
                        refused = lastToken;
                        break;
                    }
                    var (sequence, kind, delta) = Parse(next);
                    if (sequence <= cursor) continue;
                    Check(sequence == cursor + 1);
                    cursor = sequence;
                    failures = 0;
                    if (kind == "delta")
                    {
                        Check(text.Length + delta.Length <= AdaHttp.MaxBody);
                        text.Append(delta);
                        yield return new ReplyUpdate(text.ToString(), false);
                    }
                    else if (kind == "cancel_requested") yield return new ReplyUpdate(text.ToString(), false, State: kind);
                    else if (Ended(kind)) break;
                }
            }
            // The stream only previews. The stored request decides what the answer was.
            while (true)
            {
                try
                {
                    status = await StatusAsync(request, cancel).ConfigureAwait(false);
                    break;
                }
                catch (AdaException error) when (error.Failure is Failure.Uncertain or Failure.Offline or Failure.Busy or Failure.Server && failures < 8)
                {
                    await Task.Delay(TimeSpan.FromSeconds(Math.Min(15, 1 << failures++)), cancel).ConfigureAwait(false);
                }
            }
            if (!Ended(status.StreamState) && ++failures > 1)
                await Task.Delay(TimeSpan.FromSeconds(Math.Min(10, failures)), cancel).ConfigureAwait(false);
        }
    }

    private string? lastToken;

    /// <summary>The answer currently being written, for the Stop button.</summary>
    public (Guid Request, int Number)? Attempt { get; private set; }

    private async IAsyncEnumerable<ServerEvent> Events(Guid request, int attempt, long after, string? refused,
        [EnumeratorCancellation] CancellationToken cancel)
    {
        lastToken = await session.TokenAsync(refused, cancel).ConfigureAwait(false);
        using var response = await http.OpenStreamAsync($"v1/requests/{request}/stream?attempt={attempt}&after={after}", lastToken, cancel).ConfigureAwait(false);
        await using var stream = await response.Content.ReadAsStreamAsync(cancel).ConfigureAwait(false);
        await foreach (var item in EventReader.ReadAsync(stream, TimeSpan.FromSeconds(45), cancel).ConfigureAwait(false)) yield return item;
    }

    private static (long Sequence, string Kind, string Text) Parse(ServerEvent item)
    {
        try
        {
            using var document = JsonDocument.Parse(item.Data);
            var root = document.RootElement;
            var kind = root.GetProperty("type").GetString() ?? "";
            Check(kind == item.Kind);
            var text = kind == "delta" ? root.GetProperty("payload").GetProperty("text").GetString() ?? "" : "";
            return (root.GetProperty("sequence").GetInt64(), kind, text);
        }
        catch (Exception error) when (error is JsonException or KeyNotFoundException or InvalidOperationException or FormatException)
        {
            throw new AdaException(Failure.Unexpected, inner: error);
        }
    }

    private async Task<Reply> SettleAsync(Func<Task<Reply>> send, Guid request, Guid conversation, CancellationToken cancel)
    {
        try
        {
            return await send().ConfigureAwait(false);
        }
        catch (AdaException error) when (error.Failure == Failure.Uncertain)
        {
            var found = await RequestAsync(request, cancel).ConfigureAwait(false);
            Check(found.ConversationId == conversation);
            if (found.Status == "running") throw;
            return found;
        }
        catch (AdaException error) when (error.Failure != Failure.Unexpected)
        {
            session.Track(null);
            throw;
        }
    }

    private ReplyUpdate Finish(Reply reply, Guid conversation, string? state = null)
    {
        Check(reply.ConversationId == conversation);
        if (reply.Status != "running") session.Track(null);
        Attempt = null;
        return new ReplyUpdate(reply.Response ?? "", true, reply, state ?? reply.Status);
    }

    private static bool Ended(string state) => state is "completed" or "failed" or "cancelled" or "interrupted";

    private static void Check(bool condition)
    {
        if (!condition) throw new AdaException(Failure.Unexpected);
    }
}
