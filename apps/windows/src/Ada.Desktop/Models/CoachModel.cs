using Ada.Client;

namespace Ada.Desktop.Models;

/// <summary>One visible review or one delivery. Nothing here joins a message row.</summary>
public sealed class CoachModel : Observable
{
    private readonly AppModel app;
    private CancellationTokenSource lifetime = new();
    private string message = "", start = "09:00", end = "19:00", zone = "", avoid = "";
    private bool direct, confirmed, busy;
    private WorkItem? target;
    private GoalPolicy? policy;
    private GoalOffer? offer;
    private StepReview? preview;
    private CoachingPurge? purge;
    private SmallStep[] steps = [];
    private (Guid Id, Guid Scope, FeatureState Consent)? receipt;

    public CoachModel(AppModel app)
    {
        this.app = app;
        Open = new Command(p => p is WorkRow r ? OpenAsync(r.Item) : Task.CompletedTask,
            p => p is WorkRow r && r.CanCoach && !Busy);
        Close = new Command(Clear);
        Apply = new Command(p => p is string s ? PerformAsync(s) : Task.CompletedTask, Allowed);
        Pick = new Command(p => p is SmallStep step ? PerformAsync("preview", step) : Task.CompletedTask,
            p => p is SmallStep step && steps.Contains(step) && !Busy);
    }

    public Command Open { get; }
    public Command Close { get; }
    public Command Apply { get; }
    public Command Pick { get; }
    public string Message { get => message; private set => Set(ref message, value); }
    public bool Busy { get => busy; private set => Set(ref busy, value, also: [nameof(Idle)]); }
    public bool Idle => !Busy;
    public bool IsOpen => target != null;
    public string Goal => target?.Fields.Description ?? "";
    public bool Offered => offer != null;
    public string Line => offer?.Line ?? "";
    public bool HasPolicy => policy != null;
    public bool Enrolled => policy?.Revision > 0;
    public bool CanResume => policy is { Revision: > 0, State: "paused" or "held" or "off" } &&
        policy.Reason is not ("goal_changed" or "correction_pending");
    public bool NeedsReview => policy?.Reason == "goal_changed";
    public bool HasPending => app.Preferences.PendingCoachHold.HasValue;
    public string Zone { get => zone; set => Set(ref zone, value); }
    public string Start { get => start; set => Set(ref start, value); }
    public string End { get => end; set => Set(ref end, value); }
    public string Avoid { get => avoid; set => Set(ref avoid, value); }
    public bool Direct { get => direct; set => Set(ref direct, value); }
    public bool Confirmed { get => confirmed; set => Set(ref confirmed, value); }
    public Option[] Tactics { get; } = [new("step", "Small step"), new("question", "Question"),
        new("timing", "Change timing"), new("rehearse", "Practice"), new("encourage", "Encouragement")];
    public sealed class Option(string key, string name) : Observable
    {
        private bool selected;
        public string Key => key;
        public string Name => name;
        public bool Selected { get => selected; set => Set(ref selected, value); }
    }
    public SmallStep[] Steps => steps;
    public bool HasPreview => preview != null;
    public bool CanErase => purge != null;
    public bool CanAsk => policy is { State: "active", Settings: { } s } && s.Tactics.Contains("step") &&
        app.Api?.Session.Capabilities.CoachingSteps == "ada-coach-steps-v1";
    public string TaskMessage => preview == null ? "" : $"Create task “{preview.Change.Fields.Description}” under this goal. No date or reminder.";
    public string PurgeMessage => purge == null ? "" : $"Erase {purge.Affected} coaching records, including the agreement and feedback. Keep the goal and its existing reminders.";
    public string FeedbackText => policy?.FeedbackId is { } && (offer == null || policy.FeedbackOfferId == offer.Id)
        ? "Feedback recorded · " + policy.Feedback?.Replace('_', ' ') + ". Choose again to correct it." : "";
    public bool FeedbackEditable => Offered || policy?.FeedbackId != null;
    public string Status => policy switch
    {
        { Reason: "goal_changed" } => "Goal edited · review the boundaries again. Any paused reminder stays paused.",
        { Reason: "correction_pending" } => "Paused for a correction",
        { State: "held", HoldUntil: { } ms } => $"Held until {DateTimeOffset.FromUnixTimeMilliseconds(ms).ToLocalTime():g} on this laptop",
        { State: "paused" } => "Paused",
        { State: "active", Reason: "outside_hours" } => "Active · outside coaching hours",
        { State: "active" } => "Active · waiting for a good moment",
        { State: "off" } => "Off",
        _ => ""
    };

    private void Notify()
    {
        foreach (var label in new[] { nameof(IsOpen), nameof(Goal), nameof(Offered), nameof(Line), nameof(Status),
            nameof(HasPolicy), nameof(Enrolled), nameof(CanResume), nameof(NeedsReview), nameof(FeedbackText),
            nameof(FeedbackEditable), nameof(CanAsk), nameof(Steps), nameof(HasPreview), nameof(TaskMessage),
            nameof(CanErase), nameof(PurgeMessage), nameof(HasPending) }) Raise(label);
    }

    private void Show(GoalPolicy detail)
    {
        policy = detail;
        if (detail.LastOperation != null && detail.LastOperation == app.Preferences.PendingCoachHold)
            app.RecordCoachHold(null);
        if (target != null)
        {
            var s = detail.Settings;
            Start = s?.Start ?? "09:00";
            End = s?.End ?? "19:00";
            Zone = s?.Timezone ?? app.Mind.SuggestedZone;
            Avoid = string.Join(", ", s?.Avoid ?? []);
            Direct = s?.DirectConsent == true;
            foreach (var item in Tactics)
                item.Selected = s?.Tactics.Contains(item.Key) ?? item.Key is "step" or "encourage";
            Confirmed = false;
        }
        preview = null;
        purge = null;
        Notify();
    }

    internal void Clear()
    {
        var was = lifetime;
        lifetime = new();
        was.Cancel();
        was.Dispose();
        receipt = null;
        target = null;
        policy = null;
        offer = null;
        steps = [];
        preview = null;
        purge = null;
        Avoid = Zone = Start = End = Message = "";
        Confirmed = Direct = Busy = false;
        foreach (var option in Tactics) option.Selected = false;
        Notify();
    }

    private bool Current(AdaApi api, CancellationToken token) => !token.IsCancellationRequested &&
        !app.Locked && app.Api == api && app.Link == Link.Online;

    private async Task OpenAsync(WorkItem goal)
    {
        Clear();
        if (app.Api is not { } api || app.Locked || app.Page != Page.Today) return;
        target = goal;
        Notify();
        var token = lifetime.Token;
        Busy = true;
        try
        {
            var detail = await api.GoalAsync(goal.Id, goal.ScopeId, token);
            var permissions = await api.FeaturesAsync(goal.ScopeId, token);
            if (!Current(api, token)) return;
            if (detail.WorkRevision != goal.Revision) throw new AdaException(Failure.Changed);
            Show(detail);
            if (!permissions.Features.Any(f => f.Feature == "goal_coaching_v1" && f.Effective))
                Message = "In Mind, allow decision history, word origins and goal help for this space. You can still pause or erase an existing agreement.";
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException error) { if (Current(api, token)) Message = error.Friendly; }
        finally { if (!token.IsCancellationRequested) Busy = false; }
    }

    private bool Allowed(object? p) => p is string action && !Busy && !app.Locked &&
        app.Link == Link.Online && policy != null && action switch
        {
            "save" => Confirmed && Tactics.Any(t => t.Selected) && Zone.Length > 0 && Start.Length == 5 && End.Length == 5,
            "resume" => CanResume,
            "ask" => CanAsk,
            "create" => HasPreview,
            "erase" => CanErase,
            "release" => HasPending,
            "helped" or "unhelpful" or "bad_timing" or "wrong" or "progress" or "dismiss" => FeedbackEditable,
            "pause" or "stop" or "not_today" or "inspect" => Enrolled,
            _ => false
        };

    private async Task PerformAsync(string action, SmallStep? selected = null)
    {
        if (app.Api is not { } api || policy is not { } old) return;
        var token = lifetime.Token;
        Busy = true;
        Message = "";
        try
        {
            if (action == "release")
            {
                if (!app.RecordCoachHold(null)) Message = "Could not clear the local hold.";
                return;
            }
            if (action == "ask")
            {
                var fresh = (await api.StepsAsync(old, token)).Steps;
                if (!Current(api, token)) return;
                steps = fresh;
                preview = null;
                return;
            }
            if (action == "preview" && selected != null)
            {
                var plan = await api.ReviewStepAsync(old, selected, token);
                if (Current(api, token)) preview = plan;
                return;
            }
            if (action == "create" && preview is { } task)
            {
                preview = null;
                steps = [];
                await api.SaveStepAsync(task, token);
                if (Current(api, token)) Message = "Task added. The goal is unchanged.";
                return;
            }
            if (action == "inspect")
            {
                var review = await api.InspectPurgeAsync(old, token);
                if (Current(api, token)) purge = review;
                return;
            }
            GoalPolicy answer;
            if (action == "erase" && purge is { } deletion)
            {
                purge = null;
                answer = await api.PurgeCoachingAsync(deletion, token);
            }
            else if (action is "save" or "pause" or "stop" or "not_today" or "resume")
            {
                var operation = Guid.NewGuid();
                CoachingSettings? settings = null;
                if (action is "save" or "resume")
                {
                    var fresh = await api.FeaturesAsync(old.ScopeId, token);
                    if (!Current(api, token)) return;
                    if (!fresh.Features.Any(f => f.Feature == "goal_coaching_v1" && f.Effective))
                    {
                        Message = "Allow goal help in Mind for this space first.";
                        return;
                    }
                }
                if (action == "save")
                {
                    settings = new(Tactics.Where(t => t.Selected).Select(t => t.Key).ToArray(), Zone.Trim(),
                        Start.Trim(), End.Trim(), Avoid.Split(',', StringSplitOptions.TrimEntries | StringSplitOptions.RemoveEmptyEntries),
                        Direct ? "direct" : "supportive", Direct);
                    action = old.Revision == 0 ? "enroll" : "update";
                }
                if (action is "pause" or "stop" or "not_today" && !app.RecordCoachHold(operation))
                {
                    Message = "Couldn't save the pending hold on this laptop. No request sent.";
                    return;
                }
                answer = await api.AgreeAsync(old, action, settings, operation, token);
            }
            else
            {
                var key = offer?.Id ?? old.FeedbackOfferId;
                if (!key.HasValue) return;
                answer = await api.RateAsync(old, key.Value, action,
                    key == old.FeedbackOfferId ? old.FeedbackId : null, token);
            }
            if (!Current(api, token)) return;
            Show(answer);
            steps = [];
            if (offer != null && action is "not_today" or "pause" or "stop" or "dismiss") Clear();
            else Message = action == "erase" ? "Coaching history erased." : "Saved";
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException error)
        {
            if (!Current(api, token)) return;
            preview = null;
            purge = null;
            steps = [];
            if (error.Failure == Failure.SignedOut) app.Failed(error);
            else
            {
                Message = error.Failure is Failure.Uncertain or Failure.Changed
                    ? "Check Today before trying again. The saved state may have changed." : error.Friendly;
                if (error.Failure is Failure.Changed or Failure.Uncertain) policy = null;
            }
        }
        finally { if (!token.IsCancellationRequested) { Busy = false; Notify(); } }
    }

    internal async Task<bool> AfterAsync(AdaApi api, FeatureState consent, Guid conversation, Guid request,
        Func<bool> visible, CancellationToken turn)
    {
        if (!consent.Features.Any(f => f.Feature == "goal_coaching_v1" && f.Effective)) return false;
        if (app.Preferences.PendingCoachHold != null || !visible() || consent.ScopeId is not Guid scope) return true;
        var life = lifetime.Token;
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(life, turn);
        var token = stop.Token;
        bool Present() => Current(api, token) && visible() && app.Preferences.PendingCoachHold == null;
        try
        {
            var held = await api.OfferAsync(conversation, request, null, Guid.NewGuid(), token);
            if (!Present() || held.ReservationId == null) return held.SuppressCuriosity;
            var operation = Guid.NewGuid();
            var result = await api.OfferAsync(conversation, request, held.ReservationId, operation, token);
            if (!Present() || result.Offer is not { } current || current.ScopeId != scope) return true;
            var check = await api.GoalAsync(current.ItemId, scope, token);
            if (!Present() || check.WorkRevision != current.WorkRevision || check.Revision != current.Revision ||
                check.Sequence != current.Sequence || check.State != "active" || check.Reason != "waiting_for_opening") return true;
            var key = await api.DeliveryAsync(scope, request, operation, token);
            if (!Present()) return true;
            receipt = (key, scope, consent);
            policy = check;
            offer = current;
            Notify();
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException error) { if (Present() && error.Failure == Failure.SignedOut) app.Failed(error); }
        return true;
    }

    internal async Task RenderedAsync()
    {
        if (!Offered || receipt is not { } pending || app.Api is not { } api || !app.Chat.ExtrasVisible() || app.Locked) return;
        receipt = null;
        var token = lifetime.Token;
        try { await api.DecisionActionAsync(pending.Scope, pending.Id, "rendered", pending.Consent, token); }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException) { if (Current(api, token)) Clear(); }
    }

    internal async Task RecheckAsync(AdaApi api)
    {
        if (!Offered || Busy || policy is not { } old) return;
        var token = lifetime.Token;
        try
        {
            var fresh = await api.GoalAsync(old.ItemId, old.ScopeId, token);
            var state = await api.FeaturesAsync(old.ScopeId, token);
            if (!Current(api, token) || policy != old || Busy) return;
            if (fresh.State != old.State || fresh.Revision != old.Revision || fresh.Sequence != old.Sequence ||
                fresh.WorkRevision != old.WorkRevision || fresh.FeedbackId != old.FeedbackId ||
                !state.Features.Any(f => f.Feature == "goal_coaching_v1" && f.Effective)) Clear();
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException) { if (Current(api, token)) Clear(); }
    }
}
