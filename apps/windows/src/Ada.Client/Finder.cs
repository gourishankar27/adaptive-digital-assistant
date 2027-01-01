using System.Text;

namespace Ada.Client;

public sealed record FoundItem(Guid Id, Guid? Parent, Guid ScopeId, string Space, string Kind,
    string Snippet, int Start, int End, long At)
{
    // Offsets from the server count Unicode scalars. WPF uses UTF-16.
    public (string Before, string Match, string After) Parts()
    {
        var chars = Snippet.EnumerateRunes().ToArray();
        if (Start < 0 || End < Start || End > chars.Length) throw new AdaException(Failure.Unexpected);
        int a = chars.Take(Start).Sum(c => c.Utf16SequenceLength);
        int b = chars.Take(End).Sum(c => c.Utf16SequenceLength);
        return (Snippet[..a], Snippet[a..b], Snippet[b..]);
    }
}
public sealed record FindResults(FoundItem[] Items, bool Partial, int? Cursor, int? EventOffset);
public sealed record PassageRow(Guid Id, string Heading, string Text, bool Chosen);

public sealed partial class AdaApi
{
    public async Task<FindResults> FindAsync(Guid scope, string query, string[] kinds, int cursor, Guid? target, CancellationToken token)
    {
        var page = await session.SendAsync<FindResults>(HttpMethod.Post, "v1/me/search",
            new { ScopeId = scope, Query = query, Kinds = kinds, Cursor = cursor, Target = target, Recent = query.Length == 0 },
            token, TimeSpan.FromSeconds(4)).ConfigureAwait(false);
        if (page.Items is not { Length: <= 64 } || page.Cursor <= cursor || page.Items.Any(i => i == null ||
            i.ScopeId != scope || i.Id == Guid.Empty || target is Guid k && i.Id != k ||
            i.Snippet == null || i.Space == null || i.Kind == null || kinds.Length > 0 && !kinds.Contains(i.Kind)) ||
            page.Items.GroupBy(i => i.Kind).Any(g => g.Count() > 8)) throw new AdaException(Failure.Unexpected);
        foreach (var hit in page.Items) hit.Parts();
        return page;
    }

    private sealed record SearchReminder(Guid Id, Guid ScopeId, string State, ReminderText? Definition);
    private sealed record ReminderText(string? Text);

    public async Task<PassageRow[]> ReadResultAsync(FoundItem item, int? position, CancellationToken stop)
    {
        string text;
        Guid id = item.Id;
        Task<T> Read<T>(string path) => session.SendAsync<T>(HttpMethod.Get, path, null, stop);
        switch (item.Kind)
        {
            case "chat":
                var chat = await Read<Conversation>($"v1/conversations/{item.Parent ?? id:D}").ConfigureAwait(false);
                if (chat.ScopeId != item.ScopeId || chat.Id != (item.Parent ?? id)) throw new AdaException(Failure.Changed);
                if (item.Parent.HasValue)
                {
                    if (position is not >= 0) throw new AdaException(Failure.Changed);
                    var events = await Read<ChatEvent[]>($"v1/conversations/{chat.Id:D}/events?offset={Math.Max(0, position.Value - 8)}&limit=17")
                        .ConfigureAwait(false);
                    if (events.Count(e => e.Id == id) != 1) throw new AdaException(Failure.Changed);
                    return events.Select(e => new PassageRow(e.Id, e.Role == "user" ? "You" : "ADA", e.Content, e.Id == id)).ToArray();
                }
                text = chat.Title;
                break;
            case "goal":
            case "task":
                var work = await WorkDetailAsync(item.ScopeId, id, stop).ConfigureAwait(false);
                if (work.Fields.Kind != item.Kind || work.Fields.Status == "dismissed") throw new AdaException(Failure.Changed);
                text = work.Fields.Description + "\n" + work.Fields.Status;
                break;
            case "journal":
                text = (await JournalEntryAsync(item.ScopeId, id, stop).ConfigureAwait(false)).Text;
                break;
            case "memory":
                var fact = await Read<Claim>($"v1/claims/{id:D}").ConfigureAwait(false);
                if (fact.Id != id || fact.ScopeId != item.ScopeId || fact.Status != "active") throw new AdaException(Failure.Changed);
                text = $"{fact.Subject} · {fact.Predicate}\n{fact.Value}";
                break;
            case "reminder":
                var reminder = await Read<SearchReminder>($"v1/schedules/{id:D}").ConfigureAwait(false);
                if (reminder.ScopeId != item.ScopeId || reminder.Id != id || reminder.State != "active" ||
                    reminder.Definition?.Text is not string label) throw new AdaException(Failure.Changed);
                text = label;
                break;
            default: throw new AdaException(Failure.Changed);
        }
        return [new PassageRow(id, item.Kind, text, true)];
    }
}
