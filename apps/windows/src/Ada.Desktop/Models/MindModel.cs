using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record OptionRow(FeatureOption Option)
{
    public string Name => Option.Label;
    public string Group => Option.Feature switch
    {
        "time_sense" or "followups" or "quiet_notices" or "scheduling" or "goal_coaching_v1" or
            "patterns" or "routine_activity" or "own_promises" => "Time, goals and reminders",
        "ideas" or "honest_friend" or "shelf" or "drawings" or "opinions" or "customs" or
            "weekly" or "mind" => "Thoughts and creativity",
        "talk_flow" or "voice_ready" or "step_aside" or "continue_thought" or "desktop_wake" or
            "mic_check" or "word_fixes" => "Voice and conversation",
        "memory_changes" or "memory_checks" or "memory_test" or "night_memory" or "auto_memory" or
            "recall" or "recall_link" or "recall_sleep" or "forget" or "sureness" => "Memory",
        "curiosity_open" or "self_study" or "notebook" or "documents" or "look_up" or "books" or
            "dictionary" or "corrections" or "auto_meanings" or "global_dictionary" => "Learning and words",
        "commands" or "music" or "resume" or "edge_panel" or "weather" or "free_memory" or
            "routines" => "On this laptop",
        "growth" or "life" or "diary" or "style" or "said_by" or "moves" or "search" => "Daily life",
        _ => "Background work and tools"
    };
    public string Action => (Option.Enabled ? "Turn off" : "Allow") + " in this space";
    public string Description => Option.Reason switch
    {
        "ready" => Option.Device is null ? "Allowed" : "Allowed on supported devices",
        "freedom_off" => Option.Enabled ? "On when freedom resumes" : "Off",
        "choices_paused" => "Paused across all spaces",
        "prerequisite" => "Needs " + string.Join(", ", Option.Requires.Select(key=>key.Replace('_',' '))),
        "restore_review" => "Restored settings need your review",
        "personal_space_needed" => "Create a personal space first",
        "off" => "Off",
        _ => "Unavailable"
    };
}

/// <summary>Scopes are deliberately separate. The server owns both pause switches.</summary>
public sealed partial class MindModel : Observable
{
    private readonly AppModel app;
    private FeatureState? state;
    private CancellationTokenSource? request;
    private bool working;
    private Space? space;
    private PromptState? prompt;
    private Space[] spaces = [];
    private string message = "";

    public MindModel(AppModel app)
    {
        this.app = app;
        Reload = new Command(LoadAsync, () => !Working);
        Toggle = new Command(p => p is OptionRow row
            ? ChangeAsync(row.Option.Feature, !row.Option.Enabled, true)
            : Task.CompletedTask, p => CanChange && p is OptionRow row && state!.Features.Contains(row.Option) &&
                (row.Option.Enabled || HelpBook.Grants.ContainsKey(row.Option.Feature)));
        Freedom = new Command(() => ChangeAsync("freedom", !FreedomOn, false), () => CanChange);
        Choices = new Command(() => ChangeAsync("pause_choices", !state!.PauseChoices, false), () => CanChange);
        Background = new Command(() => ChangeAsync("pause_background", !state!.PauseBackground, false), () => CanChange);
        Move = new Command(() => ChangeAsync("settings_home", true, true), () => CanChange && CanBeHome);
        Upgrade = new Command(UpgradeAsync, () => CanChange && CanUpgrade);
        Topic = new Command(ControlAsync, p => CanChange && p is DecisionRow row && row.CanControl);
        Explain = new Command(ExplainAsync, p => CanChange && p is DecisionRow && app.Status.Details);
        EarlierDecisions = new Command(() => RefreshAsync(null, timeline?.Cursor), () => CanChange && HasMore);
        UseZone = new Command(() => SetZoneAsync(EditZone.Trim()), () => CanChange && HasClock &&
            !string.IsNullOrWhiteSpace(EditZone) && EditZone.Trim() != localClock?.Zone);
        ClearZone = new Command(() => SetZoneAsync(null), () => CanChange && localClock is { Zone: not null, Automatic: false });
        FollowZone = new Command(() => EditZone = machineZone ?? "", () => CanChange && machineZone != null);
    }

    public Command Reload { get; }
    public Command Toggle { get; }
    public Command Freedom { get; }
    public bool FreedomOn
    {
        get=>state?.Freedom==true;
        set
        {
            if(value==FreedomOn)return;
            if(Freedom.CanExecute(null))Freedom.Execute(null);
            else Raise(nameof(FreedomOn));
        }
    }
    public IEnumerable<IGrouping<string, OptionRow>> PermissionGroups =>
        Options.GroupBy(o => o.Group).OrderBy(g => g.Key);
    public Command Choices { get; }
    public Command Background { get; }
    public Command Move { get; }
    public Command Upgrade { get; }
    public Command Topic { get; }
    public Command Explain { get; }
    public Command EarlierDecisions { get; }
    public Command UseZone { get; }
    public Command ClearZone { get; }
    public Command FollowZone { get; }
    public bool CanUpgrade => prompt is { Enabled: false } && app.Chat.Selected?.Id == prompt.ConversationId &&
        app.Chat.ScopeId == space?.Id && state?.Features.Any(f => f.Enabled) == true;
    public string UpgradeTitle => CanUpgrade ? $"Use optional context in “{app.Chat.Selected?.Title}”" : "";
    public bool CanBeHome => state?.CanBeHome is true;
    public string HomeTarget => $"Move pause settings and save receipts to {Space?.Name}";
    public bool Available => state is not null;
    public ReviewPanel Panel => app.Panel;
    public WakeModel Wake=>app.Wake;
    public bool DocumentsAvailable => Hosts("documents");
    public bool LaptopAvailable => Hosts("laptop");
    public bool WorkshopAvailable => Hosts("workshop");
    public bool Working { get => working; private set => Set(ref working, value, also: [nameof(Idle),nameof(CanChange)]); }
    public bool Idle => !Working;
    public string Message { get => message; private set => Set(ref message, value); }
    public Space[] Spaces => spaces;
    public Space? Space
    {
        get => space;
        set
        {
            if (value is null || Working || !spaces.Contains(value) || !Set(ref space, value)) return;
            app.Panel.Clear();
            Timeline(null);
            ClockView(null);
            _ = LoadAsync();
        }
    }

    internal FeatureState? State => state;
    public OptionRow[] Options => state?.Features.Select(f => new OptionRow(f)).ToArray() ?? [];
    public string ChoicesLabel => state?.PauseChoices == true ? "Resume ADA’s own choices" : "Pause ADA’s own choices";
    public string BackgroundLabel => state?.PauseBackground == true ? "Resume background work" : "Pause background work";
    public string Storage => state?.HomeId is { } home
        ? $"Settings are protected in {spaces.FirstOrDefault(s => s.Id == home)?.Name ?? "your personal space"}."
        : "Start a chat in a new private space to create a home for settings.";
    public bool CanChange => !Working && state?.HomeId is not null && state.ScopeId == space?.Id &&
        !app.Locked && app.Link == Link.Online;
    private bool Hosts(string name) => state?.Features.Any(f => f.Page == name) == true;
    internal bool Enabled(string key, Guid? scope) => state?.ScopeId == scope && scope is not null &&
        state!.Features.Any(f => f.Feature == key && f.Effective) && !app.Locked && app.Link == Link.Online;

    private void Notify()
    {
        foreach (var member in new[] { nameof(Available), nameof(Options), nameof(PermissionGroups), nameof(FreedomOn), nameof(Spaces), nameof(Space),
            nameof(Storage), nameof(ChoicesLabel), nameof(BackgroundLabel), nameof(DocumentsAvailable),
            nameof(LaptopAvailable), nameof(WorkshopAvailable), nameof(CanChange), nameof(CanBeHome),
            nameof(HomeTarget), nameof(CanUpgrade), nameof(UpgradeTitle) }) Raise(member);
    }

    private CancellationTokenSource Start()
    {
        request?.Cancel();
        request = new();
        Working = true;
        return request;
    }

    private bool Current(CancellationTokenSource mine, AdaApi api) =>
        request == mine && !mine.IsCancellationRequested && app.Api == api &&
        !app.Locked && app.Link == Link.Online && api.Session.Owner is not null;

    public Task LoadAsync() => RefreshAsync(null);

    private async Task UpgradeAsync()
    {
        if (app.Api is not { } api || !CanUpgrade || prompt is not { } offered) return;
        var mine = Start();
        try
        {
            var result = await api.PromptAsync(offered.ConversationId, offered, mine.Token);
            if (!Current(mine, api) || app.Chat.Selected?.Id != result.ConversationId) return;
            prompt = result;
            Message = "Future replies in this chat can use the context you allow.";
            Notify();
        }
        catch (OperationCanceledException) when (mine.IsCancellationRequested) { }
        catch (AdaException ex)
        {
            if (Current(mine, api)) { prompt = null; Message = ex.Friendly; Notify(); }
        }
        finally
        {
            if (request == mine) { request = null; Working = false; }
            mine.Dispose();
        }
    }

    private async Task ChangeAsync(string key, bool value, bool scoped)
    {
        if (!CanChange || state is null) return;
        var change = new FeatureChange(Guid.NewGuid(), state.Revision, state.Epoch, state.HomeId,
            scoped ? space?.Id : null, key, value);
        await RefreshAsync(change);
    }

    private async Task RefreshAsync(FeatureChange? change, Guid? before = null)
    {
        if (app.Api is not { } api || app.Locked || app.Link != Link.Online) return;
        var mine = Start();
        Message = change is null ? "Checking your choices…" : "Saving your choice…";
        try
        {
            var choices = app.Chat.Spaces.Where(s => s.Id.HasValue).ToArray();
            var selected = choices.FirstOrDefault(s => s.Id == (space?.Id ?? app.Chat.ScopeId)) ?? choices.FirstOrDefault();
            var minimum = state?.Revision ?? 0;
            var note = "";
            if (change is not null)
            {
                try
                {
                    var receipt = await api.ChangeFeatureAsync(change, mine.Token);
                    minimum = receipt.Revision;
                    note = "Saved";
                }
                catch (AdaException ex) when (ex.Failure is Failure.Uncertain or Failure.Changed)
                {
                    note = "The setting may have changed. Check the latest value below.";
                }
                if (!Current(mine, api)) return;
            }
            var next = await api.FeaturesAsync(selected?.Id, mine.Token);
            if (!Current(mine, api)) return;
            if (next.Revision < minimum) throw new AdaException(Failure.Changed);
            OwnerClock? clock = null;
            if (selected?.Id is Guid sid && next.Features.Any(f => f.Feature == "time_sense" && f.Effective))
            {
                try
                {
                    clock = await api.ClockAsync(sid, mine.Token);
                    if (!Current(mine, api)) return;
                    var zone = WindowsZone();
                    if (clock.Revision == next.Revision && (clock.Zone == null || clock.Automatic) &&
                        zone != null && zone != clock.Zone)
                    {
                        clock = await api.ClockAsync(sid, mine.Token, clock, zone, automatic: true);
                        next = await api.FeaturesAsync(sid, mine.Token);
                    }
                }
                catch (AdaException e) when (e.Failure is Failure.Hidden or Failure.Changed or Failure.Invalid)
                {
                    note = "Windows time couldn’t be updated. Your saved choices still apply.";
                    clock = null;
                }
                if (!Current(mine, api)) return;
                if (clock != null && clock.Revision != next.Revision)
                {
                    clock = null;
                    note = "Your settings changed. Refresh to see the new time zone.";
                }
            }
            PromptState? offer = null;
            if (app.Page == Page.Mind && app.Chat.Selected is { } current &&
                current.ScopeId == selected?.Id && next.Features.Any(f => f.Enabled))
            {
                try { offer = await api.PromptAsync(current.Id, null, mine.Token); }
                catch (AdaException error) when (error.Failure == Failure.Hidden) { }
                if (!Current(mine, api)) return;
            }
            DecisionPage? page = null;
            if (app.Page == Page.Mind && selected?.Id is Guid id &&
                next.Freedom && next.Features.Any(f => f.Feature == "mind" && f.Enabled))
            {
                try { page = await api.DecisionsAsync(id, before, mine.Token); }
                catch (AdaException error) when (error.Failure == Failure.Hidden) { }
                if (!Current(mine, api)) return;
                if (page != null && page.Revision != next.Revision)
                {
                    page = null;
                    note = "Permissions changed. Refresh to see current decisions.";
                }
            }
            Timeline(page);
            prompt = offer;
            var first = state == null;
            state = next;
            spaces = choices;
            space = selected;
            ObserveZone(first);
            ClockView(clock);
            Message = next.Reason == "restore_review" ? "Review your restored choices before resuming." : note;
            Notify();
        }
        catch (OperationCanceledException) when (mine.IsCancellationRequested) { }
        catch (AdaException error)
        {
            if (request == mine && app.Api == api && error.Failure == Failure.SignedOut)
            {
                app.Failed(error);
                return;
            }
            if (!Current(mine, api)) return;
            var visible = Available;
            Clear();
            if (visible && app.Page is Page.Mind or Page.Documents or Page.Laptop or Page.Workshop)
            {
                app.Page = Page.Chat;
                app.Notice = error.Friendly;
            }
        }
        finally
        {
            if (request == mine) { request = null; Working = false; }
            mine.Dispose();
        }
    }

    internal void Clear()
    {
        request?.Cancel();
        request = null;
        state = null;
        Timeline(null);
        machineZone = null;
        ClockView(null);
        prompt = null;
        space = null;
        spaces = [];
        Working = false;
        Message = "";
        Notify();
    }
}
