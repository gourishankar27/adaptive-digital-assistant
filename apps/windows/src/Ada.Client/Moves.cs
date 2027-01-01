namespace Ada.Client;

public sealed record MoveItem(Guid Id, string Source, Guid Target, string Stamp, string Text, string Bucket, long? Due,
    bool Suggestion, int Deferrals);
public sealed record MoveList(Guid ScopeId, long Epoch, long Revision, string Timezone, MoveItem[] Items,
    Dictionary<string, int> Counts, int Total, int? Cursor, string[] Partial, string[] Disabled);
public sealed record MoveReceipt(int Revision);

public sealed partial class AdaApi
{
    public async Task<WorkItem> WorkDetailAsync(Guid scope, Guid id, CancellationToken token)
    {
        var item = await session.SendAsync<WorkItem>(HttpMethod.Get, $"v1/work/{id:D}", null, token).ConfigureAwait(false);
        if (item.Id != id || item.ScopeId != scope || item.Fields == null) throw new AdaException(Failure.Changed);
        return item;
    }

    public async Task<MoveList> MovesAsync(Guid scope, string? source, int cursor, CancellationToken token)
    {
        var path = $"v1/me/moves?scope_id={scope:D}" + (source is null ? "" :
            $"&source={Uri.EscapeDataString(source)}&cursor={cursor}");
        var list = await session.SendAsync<MoveList>(HttpMethod.Get, path, null, token).ConfigureAwait(false);
        if (list.ScopeId != scope || list.Epoch != session.Owner?.DataEpoch || list.Items is not { Length: <= 12 }
            || list.Counts == null || list.Partial == null || list.Disabled == null ||
            list.Items.Any(i => i == null || string.IsNullOrWhiteSpace(i.Text) || i.Stamp is not { Length: 32 } ||
                string.IsNullOrWhiteSpace(i.Source) || source != null && source != i.Source) ||
            list.Total != list.Counts.Values.Sum(c => (long)c) || list.Items.DistinctBy(i => i.Id).Count() != list.Items.Length ||
            list.Items.GroupBy(i => i.Source).Any(g => g.Count() > Math.Min(3, list.Counts.GetValueOrDefault(g.Key))))
            throw new AdaException(Failure.Unexpected);
        return list;
    }

    public async Task RecheckMoveAsync(MoveList page, MoveItem item, CancellationToken token)
    {
        CheckMove(page, item);
        var current = await session.SendAsync<MoveItem>(HttpMethod.Get,
            $"v1/me/moves/{item.Id:D}?scope_id={page.ScopeId:D}&stamp={Uri.EscapeDataString(item.Stamp)}",
            null, token).ConfigureAwait(false);
        if (current != item) throw new AdaException(Failure.Changed);
    }

    private void CheckMove(MoveList page, MoveItem item)
    {
        if (session.Owner?.DataEpoch != page.Epoch || !page.Items.Contains(item)) throw new AdaException(Failure.Changed);
    }

    public Task<MoveReceipt> MoveAsync(MoveList page, MoveItem item, string action, CancellationToken token)
    {
        CheckMove(page, item);
        return session.SendAsync<MoveReceipt>(HttpMethod.Post, $"v1/me/moves/{item.Id:D}/actions",
            new { OperationId = Guid.NewGuid(), page.Epoch, ExpectedRevision = page.Revision, page.ScopeId, item.Stamp, Action = action }, token);
    }

    public Task<ReminderReceipt> ReviewedReminderAsync(MoveList page, MoveItem item, CancellationToken token)
    {
        CheckMove(page, item);
        if (item.Source != "reminder") throw new AdaException(Failure.Changed);
        return session.SendAsync<ReminderReceipt>(HttpMethod.Post, $"v1/scheduling/inbox/{item.Target:D}/reviewed",
            new { OperationId = Guid.NewGuid(), page.Epoch, ExpectedRevision = page.Revision, page.ScopeId, item.Stamp, Confirm = true }, token);
    }

    private sealed record StudyAccess(Guid ScopeId, long Epoch, long Sequence, int Revision, bool Enabled);
    private sealed record PracticeKey(Guid RecordId, int Revision, bool Active, string? Question);
    private sealed record PracticeKeys(PracticeKey[] Items);
    private sealed record Citation(string Quote);
    private sealed record PracticeResult(Citation? Citation);

    public async Task<string> StudyPassageAsync(MoveList page, MoveItem item, CancellationToken token)
    {
        CheckMove(page, item);
        var path = $"v1/scopes/{page.ScopeId:D}/study/";
        var access = await session.SendAsync<StudyAccess>(HttpMethod.Get, path + "access", null, token).ConfigureAwait(false);
        if (!access.Enabled || access.ScopeId != page.ScopeId || access.Epoch != page.Epoch)
            throw new AdaException(Failure.Changed);
        var cards = await session.SendAsync<PracticeKeys>(HttpMethod.Get, path + "cards", null, token).ConfigureAwait(false);
        var card = cards.Items.FirstOrDefault(c => c.Active && c.RecordId == item.Target);
        if (card?.Question == null || !card.Question.StartsWith(item.Text, StringComparison.Ordinal)) throw new AdaException(Failure.Changed);
        var result = await session.SendAsync<PracticeResult>(HttpMethod.Post, path + "practice",
            new { OperationId = Guid.NewGuid(), ExpectedEpoch = access.Epoch, ExpectedSequence = access.Sequence,
                ExpectedRevision = access.Revision, Review = "confirm", card.RecordId, card.Revision, Action = "source" }, token).ConfigureAwait(false);
        return result.Citation?.Quote ?? throw new AdaException(Failure.Changed);
    }

    public Task<System.Text.Json.JsonElement> SkipQuestionAsync(MoveList page, MoveItem item, CancellationToken token)
    {
        CheckMove(page, item);
        if (item.Source != "question") throw new AdaException(Failure.Changed);
        return session.SendAsync<System.Text.Json.JsonElement>(HttpMethod.Post,
            $"v1/curiosity/questions/{item.Target:D}/actions", new { OperationId = Guid.NewGuid(), Action = "skip" }, token);
    }
}
