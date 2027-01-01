using Ada.Client;

namespace Ada.Desktop.Models;

public sealed class EdgeModel : Observable
{
    private readonly AppModel app;
    private string message = "", timer = "";
    private bool folded;
    private ReminderItem? next;
    internal bool Attached { get; set; }
    internal event Action? ToggleRequested;
    internal event Action? Change;

    internal EdgeModel(AppModel app)
    {
        this.app = app;
        Toggle = new Command(() => ToggleRequested?.Invoke(), () => Eligible && Enabled && Attached);
        Fold = new Command(() =>
        {
            Folded = !Folded;
            Change?.Invoke();
        }, () => !app.Chat.Composing && !app.Listener.On);
    }

    public Command Toggle { get; }
    public Command Fold { get; }
    public bool Eligible => app.Mind.Enabled("edge_panel", app.Chat.ScopeId);
    public string Message { get => message; internal set => Set(ref message, value); }
    public string Timer { get => timer; internal set => Set(ref timer, value); }
    public bool Folded { get => folded; private set => Set(ref folded, value); }
    public string Reminder => Eligible && next != null && next.ScopeId == app.Chat.ScopeId && TodayModel.IsWaiting(next)
        ? "Reminder · " + Words.Time(next.AvailableAt) + " · " + next.Text : "";
    public bool Enabled
    {
        get => app.Preferences.EdgeEnabled;
        set
        {
            if (value && !Eligible || Enabled == value) return;
            app.Update(p => p with { EdgeEnabled = value });
            Raise();
        }
    }
    public bool Left
    {
        get => app.Preferences.EdgeLeft;
        set { if (value != Left) app.Update(p => p with { EdgeLeft = value }); Raise(); }
    }
    public string[] Keys { get; } = ["E", "D", "Q", "J"];
    public string Key
    {
        get => Keys.Contains(app.Preferences.EdgeKey) ? app.Preferences.EdgeKey : "E";
        set { if (Keys.Contains(value) && value != Key) { app.Update(p => p with { EdgeKey = value }); Raise(); } }
    }

    internal void Reminders(IEnumerable<ReminderItem> due)
    {
        next = Eligible ? due.Where(r => r.ScopeId == app.Chat.ScopeId && TodayModel.IsWaiting(r))
            .OrderBy(r => r.AvailableAt).FirstOrDefault() : null;
        Raise(nameof(Reminder));
    }

    internal void Refresh()
    {
        if (!Eligible) { next = null; Timer = ""; }
        Raise(nameof(Eligible));
        Raise(nameof(Reminder));
    }

    internal async Task RecheckAsync(AdaApi api)
    {
        if (!Eligible || !Enabled || app.Chat.ScopeId is not Guid id) return;
        try
        {
            var state = await api.FeaturesAsync(id);
            if (api == app.Api && id == app.Chat.ScopeId && !state.Features.Any(f => f.Feature == "edge_panel" && f.Effective))
                await app.Mind.LoadAsync();
        }
        catch (AdaException) { if (api == app.Api) app.Mind.Clear(); }
    }
}
