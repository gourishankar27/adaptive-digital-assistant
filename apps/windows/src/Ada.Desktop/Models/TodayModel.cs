using System.Collections.ObjectModel;
using System.Globalization;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record WorkRow(WorkItem Item, string Text, string Detail, bool Late, bool Done)
{
    public bool IsGoal => Item.Fields.Kind == "goal";
    public bool SupportsCoach { get; init; }
    public bool CanRemind { get; init; }
    public bool CanCoach => SupportsCoach && IsGoal && Item.Fields.Status == "planned" && Item.Provenance == "owner_created"
        && Item.Fields.OriginRequestId == null && Item.Fields.Pins is { Count: 0 };
}
public sealed record WorkGroup(string Name, IReadOnlyList<WorkRow> Rows);
public sealed record ReminderRow(Guid Id, string Text, string When);

/// <summary>Tasks, goals, reminders, and the shared mode.</summary>
public sealed class TodayModel : SpacePage
{
    private ModePanel? mode;
    private SchedulePolicy? policy;
    private string newTask = "", due = "No date";
    private bool newIsGoal;
    public WeatherModel Weather=>App.Weather;
    private Space? target;

    public TodayModel(AppModel app) : base(app)
    {
        PropertyChanged+=(_,e)=>{if(e.PropertyName==nameof(Space) && app.Page==Page.Today)app.Panel.Clear();};
        Add = new Command(AddAsync, () => App.Link == Link.Online && !string.IsNullOrWhiteSpace(newTask) && target?.Id is not null);
        Finish = new Command(row => row is WorkRow work ? SetAsync(work, work.Done ? "planned" : "done") : Task.CompletedTask);
        CloseReminder = new Command(row => row is ReminderRow reminder ? CloseAsync(reminder) : Task.CompletedTask);
        Focus = new Command(() => ChangeAsync((api, now) => api.FocusAsync(now, now.FocusUntil > 0 ? 0 : 25)), () => CanFocus);
    }

    public Command Add { get; }
    public CoachModel Coach => App.Coach;
    public MoveModel Moves => App.Moves;
    public ReviewPanel Panel => App.Panel;
    public ScheduleModel Schedules => App.Schedules;
    public Command Finish { get; }
    public Command CloseReminder { get; }
    public Command Focus { get; }
    public ObservableCollection<WorkGroup> Groups { get; } = [];
    public ObservableCollection<ReminderRow> Reminders { get; } = [];
    public IReadOnlyList<string> DueChoices { get; } = ["No date", "Today", "Tomorrow", "Next week"];

    public string Greeting => App.OwnerName.Length > 0 ? $"{Words.Greeting}, {App.OwnerName}" : Words.Greeting;
    public string DateText => DateTime.Now.ToString("dddd, d MMMM", CultureInfo.CurrentCulture);
    public string NewTask { get => newTask; set => Set(ref newTask, value); }
    public string Due { get => due; set => Set(ref due, value); }
    public bool NewIsGoal { get => newIsGoal; set => Set(ref newIsGoal, value); }
    /// <summary>Where a new item is saved, chosen separately from what the list shows.</summary>
    public Space? Target { get => target; set { if(Set(ref target, value) && App.Page==Page.Today)Panel.Clear(); } }
    public IEnumerable<Space> Targets => Spaces.Where(s => s.Id is not null);
    public bool IsEmpty => Groups.Count == 0 && !Loading && !Moves.Visible;
    public bool HasReminders => Reminders.Count > 0;
    public string ReminderNote => policy switch
    {
        { GloballyEnabled: false } => "Reminders are switched off on your ADA server.",
        { Enabled: false } => "Reminders are off for your account.",
        _ when Reminders.Count == 0 => "Nothing waiting.",
        _ => "",
    };
    public string Mode
    {
        get => mode?.Selected ?? "";
        set { if (CanSetMode && value != Mode) _ = ChangeAsync((api, now) => api.SetModeAsync(now, value)); }
    }
    public bool CanSetMode => mode is not null && App.Link == Link.Online;
    public bool CanFocus => CanSetMode && App.Api?.Session.Capabilities.OutreachFocus == true;
    public bool IsFocused => mode is { FocusUntil: > 0 };
    public string FocusLabel => IsFocused ? "End focus" : "Focus for 25 min";
    public string ModeNote => mode switch
    {
        null when App.Api?.Session.Capabilities.HasModes != true => "Modes are switched off on your ADA server.",
        null => "",
        { FocusUntil: > 0 } => $"Focusing until {Words.Time(mode.FocusUntil)}. ADA holds other nudges.",
        { Selected: "auto" } => $"Automatic. Right now ADA acts as if you are {Place(mode.Effective)}.",
        _ => $"ADA acts as if you are {Place(mode.Effective)} on every device.",
    };

    private static string Place(string mode) => mode switch { "home" => "at home", "work" => "at work", _ => "in public" };

    public static bool IsWaiting(ReminderItem item)
    {
        var now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        return item is { State: "unread" or "snoozed", Text.Length: > 0 } && item.AvailableAt <= now && item.ExpiresAt > now;
    }

    protected override async Task FillAsync(AdaApi api, Func<bool> current)
    {
        Raise(nameof(Greeting));
        Raise(nameof(DateText));
        Raise(nameof(Targets));
        Target ??= Targets.FirstOrDefault(s => s.Id == App.Chat.ScopeId) ?? Targets.FirstOrDefault();
        var offered = api.Session.Capabilities;
        var anywhere = Space?.Id ?? Spaces.FirstOrDefault(s => s.Id is not null)?.Id;
        var modeNow = offered.HasModes && anywhere is { } scope ? await api.ModeAsync(scope) : null;
        if (!current()) return;
        Show(modeNow);
        if (offered.HasReminders)
        {
            var rules = await api.ReminderPolicyAsync();
            var waiting = (await api.RemindersAsync()).Where(IsWaiting).ToList();
            if (!current()) return;
            policy = rules;
            Reminders.Clear();
            foreach (var item in waiting) Reminders.Add(new ReminderRow(item.Id, item.Text!, Words.Time(item.AvailableAt)));
            Raise(nameof(HasReminders));
            Raise(nameof(ReminderNote));
        }
        var work = offered.HasWork ? await GatherAsync(id => api.WorkAsync(id)) : [];
        if (!current()) return;
        Arrange(work);
        await Moves.RefreshAsync();
        Raise(nameof(IsEmpty));
    }

    private void Arrange(List<WorkItem> items)
    {
        var today = DateTime.Today;
        var open = items.Where(w => w.Fields.Status is "planned" or "deferred" or "unknown").ToList();
        Groups.Clear();
        Group("Overdue", open.Where(w => w is { Overdue: true, Fields.Kind: "task" }));
        Group("Today", open.Where(w => w is { Overdue: false, DueAt: not null, Fields.Kind: "task" } && Words.Local(w.DueAt.Value).Date <= today));
        Group("Coming up", open.Where(w => w is { Overdue: false, DueAt: not null, Fields.Kind: "task" } && Words.Local(w.DueAt.Value).Date > today));
        Group("Any time", open.Where(w => w is { DueAt: null, Fields.Kind: "task" }));
        Group("Goals", open.Where(w => w.Fields.Kind == "goal"));
        Group("Done today", items.Where(w => w.Fields.Status == "done" && Words.Local(w.UpdatedAt).Date == today));
        Raise(nameof(IsEmpty));
    }

    private void Group(string name, IEnumerable<WorkItem> items)
    {
        var rows = items.OrderBy(w => w.DueAt ?? long.MaxValue).ThenBy(w => w.CreatedAt).Select(w =>
        {
            var parts = new[]
            {
                w.DueAt is { } at ? Words.Time(at) : "",
                w.Fields.Status == "deferred" ? "Put off" : "",
                ShowsNames ? NameOf(w.ScopeId) : "",
            };
            return new WorkRow(w, w.Fields.Description, string.Join("  ·  ", parts.Where(p => p.Length > 0)), w.Overdue, w.Fields.Status == "done")
            {
                CanRemind = Schedules.Available && w.Fields.Status == "planned",
                SupportsCoach = App.Api?.Session.Capabilities.GoalCoaching == "goal_coaching_v1" &&
                    App.Mind.State?.Features.Any(f => f.Feature == "goal_coaching_v1") == true
            };
        }).ToList();
        if (rows.Count > 0) Groups.Add(new WorkGroup(name, rows));
    }

    private async Task AddAsync()
    {
        if (Target?.Id is not { } scope) return;
        var fields = new WorkFields(NewIsGoal ? "goal" : "task", NewTask.Trim());
        var when = Due switch
        {
            "Today" => DateTime.Now.Hour < 18 ? DateTime.Today.AddHours(18) : DateTime.Today.AddHours(23).AddMinutes(30),
            "Tomorrow" => DateTime.Today.AddDays(1).AddHours(9),
            "Next week" => DateTime.Today.AddDays(7).AddHours(9),
            _ => (DateTime?)null,
        };
        if (when is { } at)
            fields = fields with { DueLocal = at.ToString("yyyy-MM-ddTHH:mm", CultureInfo.InvariantCulture), Timezone = Zone };
        if (!await App.TryAsync(api => api.AddWorkAsync(scope, fields))) return;
        NewTask = "";
        Due = "No date";
        await LoadAsync();
    }

    private static string Zone =>
        TimeZoneInfo.Local.HasIanaId ? TimeZoneInfo.Local.Id
        : TimeZoneInfo.TryConvertWindowsIdToIanaId(TimeZoneInfo.Local.Id, RegionInfo.CurrentRegion.TwoLetterISORegionName, out var name)
            || TimeZoneInfo.TryConvertWindowsIdToIanaId(TimeZoneInfo.Local.Id, out name) ? name : "UTC";

    private async Task SetAsync(WorkRow row, string status)
    {
        await App.TryAsync(api => api.SetWorkStatusAsync(row.Item, status));
        await LoadAsync();
    }

    private async Task CloseAsync(ReminderRow row)
    {
        if (!await App.TryAsync(api => api.CloseReminderAsync(row.Id, done: true))) return;
        Reminders.Remove(row);
        Raise(nameof(HasReminders));
        Raise(nameof(ReminderNote));
    }

    private async Task ChangeAsync(Func<AdaApi, ModePanel, Task<ModePanel>> change)
    {
        if (mode is not { } now) return;
        if (!await App.TryAsync(async api => Show(await change(api, now))))
            await App.TryAsync(async api => Show(await api.ModeAsync(now.ScopeId)), _ => Show(now));
    }

    private void Show(ModePanel? next)
    {
        mode = next;
        foreach (var name in new[] { nameof(Mode), nameof(ModeNote), nameof(CanSetMode), nameof(CanFocus), nameof(IsFocused), nameof(FocusLabel) }) Raise(name);
    }

    public override void Clear()
    {
        base.Clear();
        Groups.Clear();
        Reminders.Clear();
        policy = null;
        Target = null;
        NewTask = "";
        Show(null);
        Raise(nameof(IsEmpty));
        Raise(nameof(HasReminders));
    }
}
