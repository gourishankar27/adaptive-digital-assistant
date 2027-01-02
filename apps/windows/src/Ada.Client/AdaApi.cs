using System.Globalization;

namespace Ada.Client;

/// <summary>Everything the app asks of ADA, as owner-scoped calls. No admin, database or model access.</summary>
public sealed partial class AdaApi(AdaHttp http, Session session)
{
    public const int MaxMessage = 4000;

    public Session Session => session;

    public async Task<bool> IsReadyAsync(CancellationToken cancel = default)
    {
        try
        {
            return (await http.SendAsync<Health>(HttpMethod.Get, "health/ready", null, null, cancel, TimeSpan.FromSeconds(12)).ConfigureAwait(false)).Status == "ready";
        }
        catch (AdaException)
        {
            return false;
        }
    }

    public Task<List<Conversation>> ConversationsAsync(CancellationToken cancel = default) => PagesAsync<Conversation>("v1/conversations", 100, 20, cancel);
    public Task<List<Scope>> ScopesAsync(CancellationToken cancel = default) => PagesAsync<Scope>("v1/scopes", 100, 20, cancel);

    /// <summary>The whole conversation, oldest first, up to 2,000 messages.</summary>
    public Task<List<ChatEvent>> HistoryAsync(Guid conversation, CancellationToken cancel = default) =>
        PagesAsync<ChatEvent>($"v1/conversations/{conversation}/events", 200, 10, cancel);

    public async Task<Conversation> CreateAsync(string title, Guid? scope, CancellationToken cancel = default)
    {
        var styles = await session.SendAsync<List<Personality>>(HttpMethod.Get, "v1/personalities", null, cancel).ConfigureAwait(false);
        var style = styles.FirstOrDefault()
            ?? await session.SendAsync<Personality>(HttpMethod.Post, "v1/personalities", new PersonalityInput(), cancel).ConfigureAwait(false);
        var body = new Dictionary<string, object> { ["personality_id"] = style.Id, ["title"] = title };
        // Pin the snapshot at creation. Older hosts keep their original request and no chat is upgraded.
        if (Session.Capabilities.NewChatPromptVersion == "ada-baseline-v6")
            body["prompt_version"] = Session.Capabilities.NewChatPromptVersion;
        if (scope is { } chosen) body["scope_id"] = chosen;
        return await session.SendAsync<Conversation>(HttpMethod.Post, "v1/conversations", body, cancel).ConfigureAwait(false);
    }

    // Tasks and goals

    public Task<List<WorkItem>> WorkAsync(Guid scope, CancellationToken cancel = default) => OwnedAsync<WorkItem>(scope, "work", w => w.ScopeId, cancel);

    public Task<WorkReceipt> AddWorkAsync(Guid scope, WorkFields fields, CancellationToken cancel = default) =>
        SaveWorkAsync(scope, Guid.NewGuid(), 0, fields, cancel);

    public Task<WorkReceipt> SetWorkStatusAsync(WorkItem item, string status, CancellationToken cancel = default) =>
        SaveWorkAsync(item.ScopeId, item.Id, item.Revision, item.Fields with { Status = status }, cancel);

    private async Task<WorkReceipt> SaveWorkAsync(Guid scope, Guid item, int revision, WorkFields fields, CancellationToken cancel)
    {
        var path = $"v1/scopes/{scope}/work/{item}";
        var change = new WorkWrite(Guid.NewGuid(), revision, fields);
        var preview = await session.SendAsync<WorkPreview>(HttpMethod.Post, path + "/preview", change, cancel).ConfigureAwait(false);
        return await session.SendAsync<WorkReceipt>(HttpMethod.Post, path, change with { PreviewHash = preview.PreviewHash }, cancel).ConfigureAwait(false);
    }

    // Mode and focus

    public async Task<ModePanel> ModeAsync(Guid scope, CancellationToken cancel = default) =>
        CheckMode(await session.SendAsync<ModePanel>(HttpMethod.Get, $"v1/scopes/{scope}/outreach/mode", null, cancel).ConfigureAwait(false), scope);

    public async Task<ModePanel> SetModeAsync(ModePanel current, string selected, CancellationToken cancel = default) =>
        CheckMode(await session.SendAsync<ModePanel>(HttpMethod.Put, $"v1/scopes/{current.ScopeId}/outreach/mode",
            new ModeChange(Guid.NewGuid(), current.Epoch, current.Revision, selected, current.Zone, current.QuietStart, current.QuietEnd,
                current.Enabled, current.Paused, current.Speech, current.Notices), cancel).ConfigureAwait(false), current.ScopeId);

    public async Task<ModePanel> FocusAsync(ModePanel current, int minutes, CancellationToken cancel = default) =>
        CheckMode(await session.SendAsync<ModePanel>(HttpMethod.Post, $"v1/scopes/{current.ScopeId}/outreach/focus",
            new FocusChange(Guid.NewGuid(), current.Epoch, current.Revision, minutes, false), cancel).ConfigureAwait(false), current.ScopeId);

    private ModePanel CheckMode(ModePanel mode, Guid scope)
    {
        Check(mode.ScopeId == scope && mode.Epoch == session.Owner?.DataEpoch);
        return mode;
    }

    // Reminders

    public Task<SchedulePolicy> ReminderPolicyAsync(CancellationToken cancel = default) =>
        session.SendAsync<SchedulePolicy>(HttpMethod.Get, "v1/scheduling/policy", null, cancel);

    public Task<List<ReminderItem>> RemindersAsync(CancellationToken cancel = default) =>
        session.SendAsync<List<ReminderItem>>(HttpMethod.Get, "v1/scheduling/inbox", null, cancel);

    public Task<ReminderReceipt> CloseReminderAsync(Guid item, bool done, CancellationToken cancel = default) =>
        session.SendAsync<ReminderReceipt>(HttpMethod.Post, $"v1/scheduling/inbox/{item}/actions",
            new ReminderAction(Guid.NewGuid(), done ? "acknowledge" : "dismiss"), cancel);

    // Memory

    public Task<List<Claim>> ClaimsAsync(Guid scope, CancellationToken cancel = default) => OwnedAsync<Claim>(scope, "claims", c => c.ScopeId, cancel);

    public Task<List<Proposal>> SuggestionsAsync(Guid scope, CancellationToken cancel = default) =>
        OwnedAsync<Proposal>(scope, "memory-proposals", p => p.ScopeId, cancel);

    public Task<ProposalReceipt> ReviewAsync(Proposal item, bool accept, CancellationToken cancel = default)
    {
        if (accept && item.Conflicts.Count > 0) throw new InvalidOperationException("A conflicting suggestion needs the full review.");
        return session.SendAsync<ProposalReceipt>(HttpMethod.Post, $"v1/memory-proposals/{item.Id}/review",
            new ProposalReview(item.Revision, item.ReviewHash, item.Candidate, Guid.NewGuid(), accept ? "accept" : "reject",
                accept ? "Approved in ADA for Windows" : "Dismissed in ADA for Windows"), cancel);
    }

    // Journal

    public async Task<JournalAccess> JournalAccessAsync(Guid scope, CancellationToken cancel = default)
    {
        var access = await session.SendAsync<JournalAccess>(HttpMethod.Get, $"v1/scopes/{scope}/journal/access", null, cancel).ConfigureAwait(false);
        Check(access.ScopeId == scope && access.Epoch == session.Owner?.DataEpoch);
        return access;
    }

    public Task<JournalAccess> SetJournalAsync(JournalAccess current, bool enabled, CancellationToken cancel = default) =>
        session.SendAsync<JournalAccess>(HttpMethod.Put, $"v1/scopes/{current.ScopeId}/journal/access",
            new JournalConsent(Guid.NewGuid(), current.Epoch, current.Sequence, current.Revision, enabled), cancel);

    public Task<JournalPage> JournalAsync(Guid scope, string query = "", CancellationToken cancel = default) =>
        session.SendAsync<JournalPage>(HttpMethod.Post, $"v1/scopes/{scope}/journal/search", new JournalSearch(query), cancel);

    public async Task<JournalEntry> JournalEntryAsync(Guid scope, Guid entry, CancellationToken cancel = default)
    {
        var found = await session.SendAsync<JournalEntry>(HttpMethod.Get, $"v1/scopes/{scope}/journal/entries/{entry}", null, cancel).ConfigureAwait(false);
        Check(found.EntryId == entry);
        return found;
    }

    /// <summary>Shows exactly what would be written. Nothing is saved until <see cref="ConfirmJournalAsync"/>.</summary>
    public async Task<(JournalChange Change, JournalReview Review)> PreviewJournalAsync(JournalAccess access, DateOnly day, string text, CancellationToken cancel = default)
    {
        var change = new JournalChange(Guid.NewGuid(), access.Epoch, access.Sequence, access.Revision, Guid.NewGuid(),
            day.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture), text);
        var review = await session.SendAsync<JournalReview>(HttpMethod.Post, $"v1/scopes/{access.ScopeId}/journal/preview", change, cancel).ConfigureAwait(false);
        Check(review.OperationId == change.OperationId && review is { Overwrite: false, Conflict: false });
        return (change, review);
    }

    public Task<JournalReceipt> ConfirmJournalAsync(Guid scope, JournalChange change, JournalReview review, CancellationToken cancel = default) =>
        session.SendAsync<JournalReceipt>(HttpMethod.Post, $"v1/scopes/{scope}/journal/confirm",
            new JournalConfirm(change, review.IssuedAt, review.PreviewHash), cancel);

    // Shared helpers

    private async Task<List<T>> OwnedAsync<T>(Guid scope, string part, Func<T, Guid> owner, CancellationToken cancel)
    {
        var rows = await session.SendAsync<List<T>>(HttpMethod.Get, $"v1/scopes/{scope}/{part}", null, cancel).ConfigureAwait(false);
        Check(rows.TrueForAll(row => owner(row) == scope));
        return rows;
    }

    private async Task<List<T>> PagesAsync<T>(string path, int size, int most, CancellationToken cancel)
    {
        var all = new List<T>();
        for (var page = 0; page < most; page++)
        {
            var rows = await session.SendAsync<List<T>>(HttpMethod.Get, $"{path}?limit={size}&offset={page * size}", null, cancel).ConfigureAwait(false);
            all.AddRange(rows);
            if (rows.Count < size) break;
        }
        return all;
    }
}
