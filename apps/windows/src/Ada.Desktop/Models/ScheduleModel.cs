using System.Globalization;
using System.Net.Http;
using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record ScheduleRow(Scheduled Item, WorkItem? Task)
{
    public string When => Item.NextAt is { } n ? $"Next · {Words.Time(n)} on this laptop" : Item.State;
    public string Summary => $"{Item.Definition!.Text} · {Item.Definition.Timezone} · {Item.State}";
}

public sealed class ScheduleModel : Observable
{
    private readonly AppModel app;
    private CancellationTokenSource life = new();
    private FeatureState? grants;
    private OwnerClock? clock;
    private SchedulePolicy? policy;
    private WorkItem? work;
    private Commitment? promise;
    private ScheduleResult? preview;
    private DesktopReview? binding;
    private ScheduleRow? deleting;
    private PendingSchedule? checkedMissing;
    private WorkWrite? task;
    private Guid scope;
    private string title = "", note = "", sentence = "", wording = "", at = "", repeat = "once", times = "1", fold = "reject";
    private bool busy, open;

    public ScheduleModel(AppModel app)
    {
        this.app = app;
        Close = new Command(Clear);
        Open = new Command(p => p switch
        {
            WorkRow r => LoadAsync(r.Item.ScopeId, r.Item),
            _ when app.Today.Target?.Id is Guid sid => LoadAsync(sid),
            _ => Task.CompletedTask
        }, _ => !Busy && !IsOpen);
        Act = new Command(p => RunAsync((api, ct) => ChangeAsync(api, (string)p!, ct)),
            p => p is string && !Busy && IsOpen);
        Edit = new Command(p => { if (p is ScheduleRow r && Rows.Contains(r)) Select(r); return Task.CompletedTask; },
            _ => !Busy && !Awaiting && !Pending);
        Remove = new Command(p =>
        {
            if (p is ScheduleRow r && Rows.Contains(r))
            {
                deleting = r;
                Note = $"Cancel “{r.Item.Definition!.Text}” and all its remaining occurrences in {Title}? Existing tasks stay.";
                Changed();
            }
            return Task.CompletedTask;
        }, _ => !Busy && !Awaiting && !Pending);
        app.Mind.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName != nameof(MindModel.Options)) return;
            Raise(nameof(Available));
            if (grants != null && (!app.Mind.Enabled("scheduling", scope) ||
                grants.Revision != app.Mind.State?.Revision)) Clear();
        };
    }

    public Command Open { get; }
    public Command Close { get; }
    public Command Act { get; }
    public Command Edit { get; }
    public Command Remove { get; }
    public bool Available => app.Mind.Options.Any(o => o.Option.Feature == "scheduling");
    public bool IsOpen { get => open; private set => Set(ref open, value); }
    public bool Busy { get => busy; private set => Set(ref busy, value, also: [nameof(Ready)]); }
    public bool Ready => !Busy;
    public bool Awaiting => preview != null || task != null || deleting != null;
    public bool Pending => app.Api?.Session.PendingSchedule != null;
    public bool MayRelease => checkedMissing != null;
    public bool CanEnable => policy is { Enabled: false, GloballyEnabled: true } && !Pending;
    public bool CanEdit => binding != null && !Awaiting && !Pending && policy is { Enabled: true, GloballyEnabled: true };
    public bool CanAsk => CanEdit && work == null;
    public bool Bound => work != null;
    public bool CanSaveTask => CanEdit && promise != null;
    public string Title => title;
    public string Source { get; private set; } = "";
    public string Note { get => note; private set => Set(ref note, value); }
    public string Sentence { get => sentence; set => Set(ref sentence, value); }
    public string Wording { get => wording; set => Set(ref wording, value); }
    public string At { get => at; set => Set(ref at, value); }
    public string Repeat { get => repeat; set { if (Set(ref repeat, value) && value == "once") Times = "1"; } }
    public string Times { get => times; set => Set(ref times, value); }
    public string Fold { get => fold; set => Set(ref fold, value); }
    public string[] Frequencies { get; } = ["once", "daily", "weekly"];
    public string[] Overlaps { get; } = ["reject", "first", "second"];
    public ScheduleRow[] Rows { get; private set; } = [];

    private void Changed()
    {
        foreach (var prop in new[] { nameof(Awaiting), nameof(Title), nameof(CanEdit), nameof(CanAsk),
            nameof(CanEnable), nameof(CanSaveTask), nameof(Source), nameof(Rows), nameof(Bound), nameof(Pending), nameof(MayRelease) }) Raise(prop);
    }

    public void Clear()
    {
        var old = life;
        life = new();
        old.Cancel();
        old.Dispose();
        IsOpen = Busy = false;
        grants = null;
        policy = null;
        clock = null;
        checkedMissing = null;
        Rows = [];
        Select(null);
        title = Source = Note = "";
        Changed();
    }

    private void Select(ScheduleRow? row, WorkItem? item = null, Guid? request = null, Guid? target = null)
    {
        deleting = null;
        preview = null;
        promise = null;
        task = null;
        work = item ?? row?.Task;
        var def = row?.Item.Definition;
        binding = grants != null && clock?.Zone != null ?
            new(target ?? row?.Item.Id ?? Guid.NewGuid(), row?.Item.Generation ?? 0, request, grants.Revision, grants.Epoch, clock.ClockRevision) : null;
        Source = work != null ? "Linked to an existing goal or task. Edit the task to change its wording."
            : row != null ? "Replace all future occurrences of this reminder." : "";
        Note = Sentence = "";
        Wording = work?.Fields.Description ?? def?.Text ?? "";
        At = def?.StartLocal?.Replace('T', ' ') ?? "";
        Repeat = def?.Frequency ?? "once";
        Times = (def?.Count ?? 1).ToString(CultureInfo.InvariantCulture);
        Fold = def?.Fold ?? "reject";
        if (def != null && def.Timezone != clock?.Zone)
        {
            At = "";
            Note = "The old time zone differs. Choose a new local time explicitly.";
        }
        Changed();
    }

    internal static bool Candidate(string text) => text.Length <= 1000 && !text.Contains('\n') &&
        Regex.IsMatch(text.Trim(), @"^(?:(?:please |(?:can|could|would) you )?(?:remind me\b|set (?:a |an? \w+ )?reminder\b)|I(?: will|'ll|’ll| promise to) (?:call|text|email|meet|send|finish|review|read|write|study|practice|submit|visit|pay|return|bring|buy|check|help|pick up) \w[\w :\-]{0,260}[.!]?$)",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    internal async Task<bool> AfterAsync(AdaApi api, FeatureState state, Guid request, string words, Func<bool> visible,
        CancellationToken turn)
    {
        if (!Candidate(words) || !visible() || state.ScopeId is not Guid sid ||
            !state.Features.Any(x => x.Feature == "scheduling" && x.Effective) || Busy || IsOpen) return false;
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(life.Token, turn);
        deadline.CancelAfter(TimeSpan.FromSeconds(8));
        var ct = deadline.Token;
        try
        {
            var result = await api.SentenceAsync(state, request, ct);
            if (!visible() || ct.IsCancellationRequested || result.Kind == "none") return false;
            var card = result.Kind == "promise" ? await api.PromiseAsync(sid, request, result.SourceId!.Value, ct) : null;
            if (!visible() || ct.IsCancellationRequested) return true;
            await LoadAsync(sid, review: result, statement: words, request: request, card: card, visible: visible);
            return true;
        }
        catch (OperationCanceledException) { return true; }
        catch (AdaException error)
        {
            if (visible() && !ct.IsCancellationRequested)
            {
                if (error.Failure == Failure.SignedOut) app.Failed(error);
                else if (!words.StartsWith("I", StringComparison.OrdinalIgnoreCase))
                    app.Notice = "No reminder was set. Open Today to review a time.";
            }
            return true;
        }
    }

    private Task LoadAsync(Guid sid, WorkItem? row = null, SentenceReview? review = null, string statement = "",
        Guid? request = null, Commitment? card = null, Func<bool>? visible = null) =>
        RunAsync(async (api, ct) =>
        {
            var state = await api.FeaturesAsync(sid, ct);
            ct.ThrowIfCancellationRequested();
            if (!state.Features.Any(x => x.Feature == "scheduling" && x.Effective))
            {
                app.Notice = "Choose this space in Mind to enable word origins, time and reminder review.";
                return;
            }
            var local = await api.ClockAsync(sid, ct);
            var rules = await api.ReminderPolicyAsync(ct);
            var items = await LoadRows(api, sid, ct);
            if (review?.DecisionId is Guid expected && request is Guid source &&
                (await api.DeliveryAsync(sid, source, review.Issued, ct)) != expected) return;
            ct.ThrowIfCancellationRequested();
            if (local.Revision != state.Revision || visible?.Invoke() == false) return;
            if (row != null && (row.ScopeId != sid || row.Fields.Status != "planned")) return;
            var edit = items.FirstOrDefault(x => x.Item.Id == row?.ScheduleId);
            if (row?.ScheduleId != null && edit == null)
            {
                app.Notice = "This task's reminder changed. Refresh the task before editing.";
                return;
            }
            scope = sid;
            Rows = items;
            grants = state;
            policy = rules;
            clock = local;
            title = (app.Mind.Spaces.FirstOrDefault(s => s.Id == scope)?.Name ?? scope.ToString("D")) +
                " · ADA inbox · " + (clock.Zone ?? "no time zone");
            Select(edit, row, review?.Kind == "direct" ? request : null, review?.ScheduleId);
            promise = card;
            if (review != null) Source = (card == null ? "Your request" : "Possible commitment") + " · “" + statement + "”";
            if (card != null)
            {
                Wording = card.Action;
                Note = "Save a task or review a separate reminder. Nothing has been scheduled.";
            }
            else if (review != null) Sentence = statement;
            if (Pending) Note = "Check the previous operation before another change.";
            else if (local.Zone == null) Note = "Choose a time zone in Mind before scheduling.";
            else if (!rules.GloballyEnabled) Note = "The scheduler is disabled on this server.";
            else if (!rules.Enabled) Note = "Account reminders are off. Enabling inbox scheduling applies to all clients. Old schedules remain paused.";
            Changed();
            IsOpen = true;
            if (review?.DecisionId is Guid decision)
            {
                await System.Windows.Threading.Dispatcher.Yield(System.Windows.Threading.DispatcherPriority.ContextIdle);
                ct.ThrowIfCancellationRequested();
                if (visible?.Invoke() != true || !IsOpen) { Clear(); return; }
                await api.DecisionActionAsync(scope, decision, "rendered", state, ct);
            }
            if (review?.Kind == "direct" && CanEdit) await Suggest(api, ct);
        });

    internal async Task DraftAsync(Guid sid,string wording,Func<bool> current,PromiseLine? offer=null)
    {
        if(Busy || IsOpen){app.Notice="Finish the current reminder review first.";return;}
        await LoadAsync(sid,visible:current);
        if(IsOpen && sid==scope && current())
        {
            if(offer is {Schedule: Guid key} && binding!=null)
            {
                binding=binding with {ScheduleId=key,Commitment=offer.Id};
                Source="ADA offered · "+offer.Quote+" Enter your own one-time reminder and time.";
                Changed();
            }
            Wording=wording;
        }
    }

    private static async Task<ScheduleRow[]> LoadRows(AdaApi api, Guid sid, CancellationToken ct)
    {
        var schedules = await api.ScheduledAsync(sid, ct);
        if (schedules.Length == 0) return [];
        var items = await api.WorkAsync(sid, ct);
        return schedules.Select(s => new ScheduleRow(s, items.FirstOrDefault(w => w.ScheduleId == s.Id))).ToArray();
    }

    private async Task RunAsync(Func<AdaApi, CancellationToken, Task> action)
    {
        if (Busy || app.Api is not { } api || app.Locked || app.Link != Link.Online) return;
        Busy = true;
        var ct = life.Token;
        try { await action(api, ct); }
        catch (OperationCanceledException) { }
        catch (AdaException e)
        {
            if (ct.IsCancellationRequested) return;
            if (e.Failure == Failure.SignedOut) { app.Failed(e); return; }
            var message = Pending ? "The result is unknown. Check status before another change." :
                e.Code == "schedule_calendar_invalid" ? "Check this local time. For a repeated hour choose first or second. A missing hour needs another time." :
                e.Code == "schedule_window_invalid" ? "Choose a future time in the next year." :
                e.Failure == Failure.Changed ? "The preview, task, grant or zone changed. Close and reload before confirming." :
                e.Friendly;
            if (IsOpen)
            {
                if (!Pending && e.Failure is Failure.Changed or Failure.Expired) Back();
                Note = message;
            }
            else app.Notice = message;
        }
        finally { if (!ct.IsCancellationRequested) { Busy = false; Changed(); } }
    }

    private async Task Suggest(AdaApi api, CancellationToken ct)
    {
        if (!CanAsk || string.IsNullOrWhiteSpace(Sentence)) return;
        var query = Sentence;
        Suggestion result;
        try { result = await api.SuggestAsync(scope, clock!.Zone!, query, ct); }
        catch (AdaException e) when (e.Failure is not (Failure.SignedOut or Failure.Offline))
        {
            if (!ct.IsCancellationRequested)
                Note = "I couldn't determine the reminder. Enter the wording and local date and time below.";
            return;
        }
        ct.ThrowIfCancellationRequested();
        if (Sentence != query) return;
        Wording = result.Text;
        Repeat = result.Frequency;
        Times = result.Count.ToString(CultureInfo.InvariantCulture);
        At = result.Needs == null ? result.StartLocal?.Replace('T', ' ') ?? "" : "";
        if (At.Length > 0) await Preview(api, ct);
        else Note = result.Needs switch
        {
            "past" => "That time has passed. What future date and time should I use?",
            _ when result.Day != null => $"What time on {result.Day}?",
            _ => "What date and local time should I use?"
        };
    }

    private void Back()
    {
        preview = null;
        task = null;
        deleting = null;
        Note = "";
        Changed();
    }

    private async Task Preview(AdaApi api, CancellationToken ct)
    {
        if (!CanEdit || binding == null) return;
        if(binding.Commitment!=null && Repeat!="once"){Note="Use a one-time reminder for a commitment.";return;}
        if (!DateTime.TryParseExact(At.Trim(), "yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture,
            DateTimeStyles.None, out var local) || !int.TryParse(Times, out int count) || count is < 1 or > 100 ||
            Repeat == "once" && count != 1 || string.IsNullOrWhiteSpace(Wording))
        {
            Note = "Enter reminder text, date and time (YYYY-MM-DD HH:mm), and 1–100 occurrences. A one-time reminder needs 1.";
            return;
        }
        var end = new DateTimeOffset(DateTime.UtcNow.Date.AddDays(366), TimeSpan.Zero);
        var intent = new Intent(Wording.Trim(), clock!.Zone!, local.ToString("yyyy-MM-ddTHH:mm", CultureInfo.InvariantCulture), Repeat, count, Fold, end);
        var next = await api.PreviewScheduleAsync(scope, intent, binding, work, ct);
        ct.ThrowIfCancellationRequested();
        preview = next;
        string action = binding.ExpectedGeneration == 0 ? "Create" : "Replace";
        string recurrence = Repeat == "once" ? "One reminder" : $"{count} reminders · {Repeat}";
        string overlap = Fold == "reject" ? "" : $" · {Fold} occurrence of a repeated hour";
        Note = $"{action} · {intent.Text}\n{recurrence}{overlap} · inbox expiry {end:u}\n" +
            string.Join("\n", next.Occurrences!.Select(o =>
                $"{o.Local.Replace('T', ' ')} · {DateTimeOffset.FromUnixTimeMilliseconds(o.At):u}")) +
            $"\nReview valid until {Words.Time(next.PreviewExpiresAt!.Value)} on this laptop.";
        Changed();
    }

    private async Task PreviewPromise(AdaApi api, CancellationToken ct)
    {
        if (promise == null || !CanSaveTask || string.IsNullOrWhiteSpace(Wording)) return;
        var write = new WorkWrite(Guid.NewGuid(), 0, new WorkFields("task", Wording.Trim()) { Pins = [promise.Pin] });
        var result = await api.Session.SendAsync<WorkPreview>(HttpMethod.Post,
            $"v1/scopes/{scope:D}/work/{promise.ItemId:D}/preview", write, ct);
        ct.ThrowIfCancellationRequested();
        if (string.IsNullOrWhiteSpace(result.PreviewHash)) throw new AdaException(Failure.Unexpected);
        task = write with { PreviewHash = result.PreviewHash };
        Note = $"Create task · {write.Fields.Description}\nKeep the link to your statement in this space. No reminder or due time.";
        Changed();
    }

    private async Task ChangeAsync(AdaApi api, string action, CancellationToken ct)
    {
        if (action == "back") { Back(); return; }
        if (action == "status" && api.Session.PendingSchedule is { } op)
        {
            var receipt = await api.RecoverScheduleAsync(op, ct);
            ct.ThrowIfCancellationRequested();
            if (receipt == null)
            {
                checkedMissing = op;
                Note = "No receipt yet. It may still arrive. Check again, or clear the local warning after reviewing the destination manually. Nothing will be resent.";
                if (op.ScopeId == scope) await Reload(api, ct);
                return;
            }
            await Completed(api, receipt, ct);
            return;
        }
        if (action == "release" && checkedMissing != null && checkedMissing == api.Session.PendingSchedule)
        {
            api.ReleaseCheckedSchedule(checkedMissing);
            Clear();
            return;
        }
        if (Pending || grants == null || policy == null) return;
        if (action == "suggest") { await Suggest(api, ct); return; }
        if (action == "preview") { await Preview(api, ct); return; }
        if (action == "task") { await PreviewPromise(api, ct); return; }
        if (action == "new" && !Awaiting) { Select(null); return; }
        var fresh = await api.FeaturesAsync(scope, ct);
        ct.ThrowIfCancellationRequested();
        if (fresh.Revision != grants.Revision || fresh.Epoch != grants.Epoch ||
            !fresh.Features.Any(x => x.Feature == "scheduling" && x.Effective))
        {
            Clear();
            app.Notice = "Reminder access changed. Reopen Today.";
            return;
        }
        var operation = Guid.NewGuid();
        ScheduleResult result;
        if (action == "enable" && CanEnable)
        {
            result = await api.ApplyScheduleAsync(scope, scope, "policy", operation, "v1/scheduling/policy",
                new { OperationId = operation, ExpectedRevision = policy.Revision, Enabled = true }, ct);
            var updated = await api.ReminderPolicyAsync(ct);
            ct.ThrowIfCancellationRequested();
            policy = updated;
        }
        else if (action != "confirm") return;
        else if (deleting != null)
        {
            var item = deleting.Item;
            result = await api.ApplyScheduleAsync(scope, item.Id, "action", operation, $"v1/schedules/{item.Id:D}/actions",
                new { OperationId = operation, ExpectedGeneration = item.Generation, Action = "delete" }, ct);
        }
        else if (task != null && promise != null)
            result = await api.ApplyScheduleAsync(scope, promise.ItemId, "save", task.OperationId,
                $"v1/scopes/{scope:D}/work/{promise.ItemId:D}", task, ct);
        else if (preview != null && binding != null)
        {
            if (preview.PreviewExpiresAt <= DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()) throw new AdaException(Failure.Expired);
            var key = binding.ScheduleId;
            object payload = work == null
                ? new { OperationId = operation, PreviewId = preview.OperationId, binding.ExpectedGeneration, ConsentRevision = policy.Revision }
                : new { OperationId = operation, PreviewId = preview.OperationId, binding.ExpectedGeneration, ConsentRevision = policy.Revision,
                    ScheduleId = key, ExpectedRevision = work.Revision, Review = "confirm" };
            result = await api.ApplyScheduleAsync(scope, key, work == null ? "confirm" : "reminder_confirm", operation,
                work == null ? $"v1/schedules/{key:D}/confirm" : $"v1/work/{work.Id:D}/reminder-confirm", payload, ct);
        }
        else return;
        await Completed(api, result, ct);
    }

    private async Task Reload(AdaApi api, CancellationToken ct)
    {
        var items = await LoadRows(api, scope, ct);
        ct.ThrowIfCancellationRequested();
        Rows = items;
        Changed();
        if (app.Page == Page.Today) await app.Today.LoadAsync();
    }

    private async Task Completed(AdaApi api, ScheduleResult result, CancellationToken ct)
    {
        ct.ThrowIfCancellationRequested();
        var line = result.Action switch
        {
            "policy" => "Inbox scheduling enabled",
            "save" => "Task saved without a reminder",
            "action" => "Remaining reminders cancelled",
            _ => "Reminder confirmed"
        };
        if (result.Action != "policy") Select(null);
        checkedMissing = null;
        Note = $"{line} · Receipt {result.OperationId:D}";
        try { await Reload(api, ct); }
        catch (AdaException e) when (e.Failure != Failure.SignedOut)
        {
            if (!ct.IsCancellationRequested) { Rows = []; Note += "\nReopen Today to refresh the schedule."; }
        }
    }
}
