using System.Text;
using System.Text.Json;

namespace Ada.Client;

public sealed record Folder(Guid Id, string Name, bool Shared, int Revision, Guid? ScopeId)
{
    public override string ToString() => Name + (Shared ? " · shared space" : "");
}
public sealed record FiledChat(Guid Id, string Title, Guid ScopeId, string Space, Guid? GroupId, string Mode, long Activity, int Revision);
public sealed record LibraryFeatures(bool Confirm, bool Incognito, bool Private, bool Preview, bool Sync);
public sealed record ChatPage(int Protocol, string Provider, Folder[] Groups, FiledChat[] Items, int Total, int? Cursor, LibraryFeatures Capabilities);
public sealed record ChatFilter(string? GroupId, string Query, long? After, long? Before);
public sealed record ChatPair(string User, string Assistant);
public sealed record ProtectedReply(string Answer, int Revision);
public sealed record ProtectedChat(Guid Id, int Revision, ChatPair[] History);
public sealed record ChatChange(Guid OperationId, long Sequence, Guid[] Ids, Guid[] Requests);
public sealed record SyncPage(Guid Owner, ChatChange[] Changes);
public sealed record ChatQuote(string Quote, long At, string Speaker, bool Whole, bool Overlap);
public sealed record ChatMemory(Guid Id, string Value, bool Keep, ChatQuote[] Quotes);
public sealed record ChatDependency(Guid Id, string Title, long At);
public sealed record ChatLabel(Guid Id, string Title, string Mode);
public sealed record RetainedMemory(Guid Id, string Value, long At, string Label);
public sealed record DetachedWork(Guid Id, string Description, bool Reminder);
public sealed record RemovalPreview(Guid OperationId, Guid Token, Guid[] Ids, ChatMemory[] Memories, ChatDependency[] Affected, string[] Blockers, int RenamedSpaces, Dictionary<string,int> Counts, ChatLabel[] Conversations, DetachedWork[] Work, int PrivateTurns);
public sealed record ChatCreated(Guid Id, Guid ScopeId);
internal sealed record Chunk(string? Delta, string? Answer);

public sealed partial class AdaApi
{
    private const string Library = "v1/chat-library/";
    public bool HasLibrary => Session.Capabilities.ConversationLibrary == "ada-conversations-v1";

    public Task<RetainedMemory[]> RetainedAsync(CancellationToken cancel) =>
        HasLibrary ? Session.SendAsync<RetainedMemory[]>(HttpMethod.Get, Library + "retained", null, cancel)
            : throw new AdaException(Failure.Unexpected);

    public Task<T> LibraryAsync<T>(string action, object payload, CancellationToken cancel = default)
    {
        if (!HasLibrary || action is not ("search" or "groups" or "new" or "move" or "open" or "private" or "changes" or "status" or "ack" or "preview" or "confirm"))
            throw new AdaException(Failure.Unexpected);
        return Session.SendAsync<T>(HttpMethod.Post, Library + action, payload, cancel, TimeSpan.FromMinutes(3));
    }

    public async Task<string> IncognitoAsync(IReadOnlyList<ChatPair> history, string content, Action<string> append, CancellationToken cancel)
    {
        if (!HasLibrary) throw new AdaException(Failure.Unexpected);
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        timeout.CancelAfter(TimeSpan.FromMinutes(3));
        var token = await Session.TokenAsync(null, timeout.Token);
        using var response = await http.OpenStreamAsync(Library + "incognito", token, timeout.Token,
            new { request_id = Guid.NewGuid(), content, history, stream = true });
        using var reader = new StreamReader(await response.Content.ReadAsStreamAsync(timeout.Token), new UTF8Encoding(false, true));
        var left = AdaHttp.MaxBody;
        while (await reader.ReadLineAsync(timeout.Token) is { } line)
        {
            if ((left -= line.Length) < 0) break;
            var chunk = JsonSerializer.Deserialize<Chunk>(line, AdaHttp.Json);
            timeout.Token.ThrowIfCancellationRequested();
            if (chunk?.Answer is { Length: >0 } answer) return answer;
            if (chunk?.Delta is not { } text) break;
            append(text);
        }
        throw new AdaException(Failure.Unexpected);
    }
}
