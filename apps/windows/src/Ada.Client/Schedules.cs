namespace Ada.Client;

public sealed record SentenceReview(string Kind, Guid? SourceId, Guid? DecisionId, Guid? ScheduleId)
{
    public Guid Issued { get; init; }
}
public sealed record Suggestion(Guid ScopeId, string Timezone, string Text, string? Day, string? StartLocal,
    string? Needs, string Frequency, int Count);
public sealed record Commitment(Guid ScopeId, Guid RequestId, Guid ItemId, string Action, string? WhenText,
    string Prompt, SourcePin Pin);
public sealed record Intent(string Text, string Timezone, string StartLocal, string Frequency, int Count,
    string Fold, DateTimeOffset ExpiresAt, string Kind = "reminder", string Gap = "reject",
    int AllowedStart = 0, int AllowedEnd = 1440, string Channel = "inbox");
public sealed record Occurrence(long At, string Local);
public sealed record Scheduled(Guid Id, Guid ScopeId, int Generation, string State, Intent? Definition, long? NextAt);
public sealed record ScheduleResult(Guid OperationId, string Action, string State, Guid? ScheduleId, Guid? ItemId,
    int? Generation, Intent? Definition, Occurrence[]? Occurrences, long? PreviewExpiresAt, ScheduleResult? SchedulePreview);
public sealed record DesktopReview(Guid ScheduleId, int ExpectedGeneration, Guid? RequestId, long Revision,
    long Epoch, long ClockRevision, Guid? Commitment=null);
public sealed record PendingSchedule(Guid Owner, long Epoch, Guid ScopeId, Guid OperationId, string Action, Guid Target)
{
    public bool Work => Action is "save" or "reminder_confirm";
    public string ReceiptPath => $"v1/{(Work ? "work" : "scheduling")}/receipts/{OperationId:D}";
    public void Check(ScheduleResult result)
    {
        if (result.OperationId != OperationId || result.Action != Action || result.State != "completed" ||
            (Action == "save" ? result.ItemId != Target : Action != "policy" && result.ScheduleId != Target))
            throw new AdaException(Failure.Unexpected);
    }
}

public sealed partial class AdaApi
{
    public async Task<SentenceReview> SentenceAsync(FeatureState state, Guid request, CancellationToken ct)
    {
        var issued = Guid.NewGuid();
        var result = await session.SendAsync<SentenceReview>(HttpMethod.Post,
            $"v1/requests/{request:D}/reminder-review",
            new { OperationId = issued, ExpectedRevision = state.Revision, state.Epoch, state.ScopeId }, ct);
        if (result.Kind switch
        {
            "none" => result.SourceId != null || result.DecisionId != null || result.ScheduleId != null,
            "direct" => result.SourceId == null || result.ScheduleId == null || result.DecisionId != null,
            "promise" => result.SourceId == null || result.DecisionId == null || result.ScheduleId != null,
            _ => true
        }) throw new AdaException(Failure.Unexpected);
        return result with { Issued = issued };
    }

    public async Task<Commitment> PromiseAsync(Guid scope, Guid request, Guid source, CancellationToken ct)
    {
        var r = await session.SendAsync<Commitment>(HttpMethod.Get,
            $"v1/scopes/{scope:D}/outreach/promises/{source:D}", null, ct);
        if (r.ScopeId != scope || r.RequestId != request || r.Pin?.SourceVersionId != source ||
            string.IsNullOrWhiteSpace(r.Action)) throw new AdaException(Failure.Unexpected);
        return r;
    }

    public async Task<Suggestion> SuggestAsync(Guid scope, string timezone, string message, CancellationToken ct)
    {
        var r = await session.SendAsync<Suggestion>(HttpMethod.Post,
            $"v1/scopes/{scope:D}/schedules/suggest", new { timezone, message }, ct);
        if (r.ScopeId != scope || r.Timezone != timezone || r.Frequency is not ("once" or "daily" or "weekly") ||
            r.Count is < 1 or > 100 || r.Needs is not (null or "time" or "past") || string.IsNullOrWhiteSpace(r.Text))
            throw new AdaException(Failure.Unexpected);
        return r;
    }

    public async Task<Scheduled[]> ScheduledAsync(Guid scope, CancellationToken ct)
    {
        var rows = await session.SendAsync<Scheduled[]>(HttpMethod.Get, $"v1/scopes/{scope:D}/schedules", null, ct);
        if (rows.Any(r => r == null || r.ScopeId != scope || r.Generation < 1)) throw new AdaException(Failure.Unexpected);
        return rows.Where(r => r.Definition is { Kind: "reminder", Channel: "inbox" } && r.State != "deleted").ToArray();
    }

    public async Task<ScheduleResult> PreviewScheduleAsync(Guid scope, Intent definition, DesktopReview desktop,
        WorkItem? work, CancellationToken ct)
    {
        var operation = Guid.NewGuid();
        var path = work == null ? $"v1/scopes/{scope:D}/schedules/preview" : $"v1/work/{work.Id:D}/reminder-preview";
        object body = work == null ? new { OperationId = operation, definition, desktop } :
            new { OperationId = operation, definition, desktop, ExpectedRevision = work.Revision };
        var result = await session.SendAsync<ScheduleResult>(HttpMethod.Post, path, body, ct);
        if (work != null)
        {
            if (result.OperationId != operation || result.ItemId != work.Id || result.Action != "reminder_preview")
                throw new AdaException(Failure.Unexpected);
            result = result.SchedulePreview ?? throw new AdaException(Failure.Unexpected);
        }
        if (result.OperationId != operation || result.Action != "preview" || result.State != "completed" ||
            result.Definition != definition || result.Occurrences == null || result.PreviewExpiresAt == null ||
            result.Occurrences.Length == 0 || result.Occurrences.Length != definition.Count || result.Occurrences[0]?.Local != definition.StartLocal ||
            result.Occurrences.Any(x => x == null || x.At <= DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()))
            throw new AdaException(Failure.Changed);
        return result;
    }

    // Only identifiers go into the existing protected session. A lost reply always leads to a read.
    public async Task<ScheduleResult?> RecoverScheduleAsync(PendingSchedule op, CancellationToken ct)
    {
        if (op != session.PendingSchedule || session.Owner?.Id != op.Owner || session.Owner.DataEpoch != op.Epoch)
            throw new AdaException(Failure.Changed);
        try
        {
            var result = await session.SendAsync<ScheduleResult>(HttpMethod.Get, op.ReceiptPath, null, ct);
            op.Check(result);
            session.TrackSchedule(op, true);
            return result;
        }
        catch (AdaException e) when (e.Status == 404 && e.Code is "work_receipt_not_found" or "schedule_receipt_not_found")
        {
            // An in-flight request may still finish. Keep the identifiers until the owner reviews status.
            return null;
        }
    }

    public async Task<ScheduleResult> ApplyScheduleAsync(Guid scope, Guid target, string action, Guid operation,
        string path, object body, CancellationToken ct)
    {
        var owner = session.Owner ?? throw new AdaException(Failure.SignedOut);
        if (session.PendingSchedule != null) throw new AdaException(Failure.Changed);
        var op = new PendingSchedule(owner.Id, owner.DataEpoch, scope, operation, action, target);
        ct.ThrowIfCancellationRequested();
        session.TrackSchedule(op);
        try
        {
            var result = await session.SendAsync<ScheduleResult>(HttpMethod.Post, path, body, ct);
            op.Check(result);
            session.TrackSchedule(op, true);
            return result;
        }
        catch (AdaException e) when (e.Failure is Failure.Offline or Failure.Invalid or Failure.Changed or Failure.Hidden
            or Failure.Expired or Failure.TooLarge or Failure.Busy)
        {
            session.TrackSchedule(op, true);
            throw;
        }
        catch (AdaException e) when (e.Failure is Failure.Uncertain or Failure.Server or Failure.Unexpected)
        {
            var receipt = await RecoverScheduleAsync(op, ct);
            if (receipt != null) return receipt;
            throw;
        }
    }

    public void ReleaseCheckedSchedule(PendingSchedule op) => session.TrackSchedule(op, true);
}
