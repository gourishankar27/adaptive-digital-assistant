namespace Ada.Client;

public sealed record CoachingSettings(string[] Tactics, string Timezone, string Start, string End,
    string[] Avoid, string Tone, bool DirectConsent);
public sealed record GoalPolicy(string Version, Guid ItemId, Guid ScopeId, long Epoch, long Sequence,
    int WorkRevision, int Revision, string State, CoachingSettings? Settings, long? HoldUntil,
    string Reason, Guid? LastOperation, string? LastTactic, string? Feedback, Guid? FeedbackId, Guid? FeedbackOfferId)
{
    public GoalChange Bind() => new(Guid.NewGuid(), ScopeId, Epoch, Sequence, Revision, WorkRevision);
}
public sealed record GoalChange(Guid OperationId, Guid ScopeId, long ExpectedEpoch, long ExpectedSequence,
    int ExpectedRevision, int ExpectedWorkRevision);
public sealed record GoalOffer(Guid Id, Guid ItemId, Guid ScopeId, int Revision, int WorkRevision, long Sequence,
    string Tactic, string Line);
public sealed record CompanionResult(string Version, Guid RequestId, Guid? ReservationId, GoalOffer? Offer,
    bool SuppressCuriosity);
public sealed record CoachingPurge(string Version, Guid ItemId, GoalChange Operation, int Affected,
    long IssuedAt, string PreviewHash);
public sealed record SmallStep(string Text, int Minutes);
public sealed record GoalSteps(Guid ItemId, int Revision, int WorkRevision, SmallStep[] Steps);
public sealed record StepReview(Guid Scope, Guid Id, WorkWrite Change, Guid GoalId, int GoalRevision);

public sealed partial class AdaApi
{
    private static string Coaching(Guid id) => $"v1/work/{id:D}/coaching";

    private async Task<GoalPolicy> CheckPolicyAsync(HttpMethod verb, Guid goal, Guid scope, string suffix,
        object? payload, CancellationToken cancel)
    {
        var v = await session.SendAsync<GoalPolicy>(verb, Coaching(goal) + suffix, payload, cancel).ConfigureAwait(false);
        if (v.Version != "goal_coaching_v1" || v.Epoch != session.Owner?.DataEpoch ||
            v.ScopeId != scope || v.ItemId != goal || v.WorkRevision <= 0 || v.Revision < 0 ||
            v.State is not ("active" or "paused" or "held" or "off") ||
            v.Settings is { } s && (s.Tactics is null || s.Avoid is null || s.DirectConsent != (s.Tone == "direct")))
            throw new AdaException(Failure.Unexpected);
        return v;
    }

    public Task<GoalPolicy> GoalAsync(Guid item, Guid scope, CancellationToken cancel) =>
        CheckPolicyAsync(HttpMethod.Get, item, scope, "", null, cancel);

    public async Task<GoalPolicy> AgreeAsync(GoalPolicy old, string action, CoachingSettings? settings,
        Guid operation, CancellationToken cancel)
    {
        var b = old.Bind();
        var answer = await CheckPolicyAsync(HttpMethod.Put, old.ItemId, old.ScopeId, "", new
        {
            OperationId = operation, b.ScopeId, b.ExpectedEpoch, b.ExpectedSequence, b.ExpectedRevision,
            b.ExpectedWorkRevision, Action = action, Review = "confirm", NonSensitive = settings != null, Settings = settings
        }, cancel).ConfigureAwait(false);
        if (answer.LastOperation != operation || answer.Revision != old.Revision + 1 ||
            answer.WorkRevision != old.WorkRevision) throw new AdaException(Failure.Uncertain);
        return answer;
    }

    public async Task<CompanionResult> OfferAsync(Guid conversation, Guid request, Guid? offer,
        Guid operation, CancellationToken cancel)
    {
        var result = await session.SendAsync<CompanionResult>(HttpMethod.Post, $"v1/requests/{request:D}/coaching",
            new { OperationId = operation, ConversationId = conversation, ExpectedEpoch = session.Owner!.DataEpoch,
                Stage = offer.HasValue ? "present" : "reserve", OfferId = offer }, cancel, TimeSpan.FromSeconds(5)).ConfigureAwait(false);
        if (result.Version != "goal_coaching_v1" || result.RequestId != request ||
            result.ReservationId != null && (offer != null || result.ReservationId != operation) ||
            result.Offer is { } shown && (shown.Id != offer || string.IsNullOrEmpty(shown.Line) || shown.Line.Length > 320))
            throw new AdaException(Failure.Unexpected);
        return result;
    }

    public Task<GoalPolicy> RateAsync(GoalPolicy goal, Guid offer, string answer, Guid? replaces, CancellationToken cancel)
    {
        var b = goal.Bind();
        return CheckPolicyAsync(HttpMethod.Post, goal.ItemId, goal.ScopeId, "/events", new
        {
            b.OperationId, b.ScopeId, b.ExpectedEpoch, b.ExpectedSequence, b.ExpectedRevision, b.ExpectedWorkRevision,
            OfferId = offer, Feedback = answer, Corrects = replaces, Progress = answer == "progress"
        }, cancel);
    }

    public async Task<GoalSteps> StepsAsync(GoalPolicy goal, CancellationToken cancel)
    {
        var b = goal.Bind();
        var result = await session.SendAsync<GoalSteps>(HttpMethod.Post, Coaching(goal.ItemId) + "/steps",
            new { b.ScopeId, b.ExpectedEpoch, b.ExpectedSequence, b.ExpectedRevision, b.ExpectedWorkRevision },
            cancel, TimeSpan.FromMinutes(1)).ConfigureAwait(false);
        if (result.ItemId != goal.ItemId || result.WorkRevision != goal.WorkRevision || result.Revision != goal.Revision ||
            result.Steps is not { Length: > 0 and <= 5 } || result.Steps.Any(s => string.IsNullOrWhiteSpace(s.Text)))
            throw new AdaException(Failure.Changed);
        return result;
    }

    public async Task<StepReview> ReviewStepAsync(GoalPolicy goal, SmallStep step, CancellationToken cancel)
    {
        var id = Guid.NewGuid();
        var fields = new WorkFields("task", step.Text) { GoalId = goal.ItemId };
        var change = new WorkWrite(Guid.NewGuid(), 0, fields);
        var review = await session.SendAsync<WorkPreview>(HttpMethod.Post, $"v1/scopes/{goal.ScopeId:D}/work/{id:D}/preview",
            change, cancel).ConfigureAwait(false);
        if (review.PreviewHash?.Length != 64) throw new AdaException(Failure.Unexpected);
        return new(goal.ScopeId, id, change with { PreviewHash = review.PreviewHash }, goal.ItemId, goal.WorkRevision);
    }

    public async Task<WorkReceipt> SaveStepAsync(StepReview review, CancellationToken cancel)
    {
        var fresh = await GoalAsync(review.GoalId, review.Scope, cancel).ConfigureAwait(false);
        if (fresh.WorkRevision != review.GoalRevision || fresh.State != "active") throw new AdaException(Failure.Changed);
        var receipt = await session.SendAsync<WorkReceipt>(HttpMethod.Post,
            $"v1/scopes/{review.Scope:D}/work/{review.Id:D}", review.Change, cancel).ConfigureAwait(false);
        if (receipt.ItemId != review.Id || receipt.OperationId != review.Change.OperationId)
            throw new AdaException(Failure.Uncertain);
        return receipt;
    }

    public async Task<CoachingPurge> InspectPurgeAsync(GoalPolicy goal, CancellationToken cancel)
    {
        var b = goal.Bind();
        var preview = await session.SendAsync<CoachingPurge>(HttpMethod.Post,
            Coaching(goal.ItemId) + "/purge-preview", b, cancel).ConfigureAwait(false);
        if (preview.Operation != b || preview.ItemId != goal.ItemId || preview.Version != goal.Version ||
            preview.Affected <= 0 || preview.PreviewHash?.Length != 64) throw new AdaException(Failure.Changed);
        return preview;
    }

    public Task<GoalPolicy> PurgeCoachingAsync(CoachingPurge preview, CancellationToken cancel) =>
        CheckPolicyAsync(HttpMethod.Post, preview.ItemId, preview.Operation.ScopeId, "/purge",
            new { Preview = preview, Review = "confirm" }, cancel);
}
