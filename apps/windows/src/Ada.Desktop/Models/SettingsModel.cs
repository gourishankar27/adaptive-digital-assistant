using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

public sealed record Feature(string Name, string Detail, bool On)
{
    public string State => On ? "On" : "Off";
}

public sealed class SettingsModel : Observable
{
    private readonly AppModel app;
    private readonly Startup startup;
    private bool shortcutTaken;

    public SettingsModel(AppModel app, Startup startup)
    {
        this.app = app;
        this.startup = startup;
        SignOut = new Command(app.SignOutAsync);
    }

    public Command SignOut { get; }
    public CheckupModel Checkup => app.Checkup;
    public ReviewPanel Panel=>app.Panel;
    public InputModel Input=>app.Input;
    public WeatherModel Weather=>app.Weather;
    public HelpBook Help => app.Help;
    public EdgeModel Edge => app.Edge;
    public string Shortcut => HotKey.Label;
    public string Version => typeof(SettingsModel).Assembly.GetName().Version?.ToString(3) ?? "";
    public string Owner => app.OwnerName;
    public string Address => app.Server?.Text ?? "";
    public string Model => app.Api?.Session.Capabilities is { Model.Length: > 0 } c ? c.Model : "";

    public bool StartWithWindows
    {
        get => startup.IsOn;
        set
        {
            try { startup.Turn(value); }
            catch (Exception error) when (error is UnauthorizedAccessException or System.IO.IOException or System.Security.SecurityException)
            {
                app.Notice = "Windows did not allow that change.";
            }
            Raise();
            app.Help.Refresh();
        }
    }
    public bool Notify { get => app.Preferences.Notify; set { app.Update(p => p with { Notify = value }); Raise(); } }
    public bool HideFromCapture { get => app.Preferences.HideFromCapture; set { app.Update(p => p with { HideFromCapture = value }); Raise(); } }
    public ReaderModel Reader => app.Reader;
    public ListenerModel Listener => app.Listener;
    public BreezeModel Breeze => app.Breeze;
    public bool AnswerSpoken { get => app.Preferences.AnswerSpoken; set { app.Update(p => p with { AnswerSpoken = value }); if (!value) app.Reader.Stop(); Raise(); } }
    public bool ReadAloud { get => app.Preferences.ReadAloud; set { app.Update(p => p with { ReadAloud = value }); if (!value) app.Reader.Stop(); Raise(); } }
    public bool UseShortcut { get => app.Preferences.Shortcut; set { app.Update(p => p with { Shortcut = value }); Raise(); } }
    public bool ShortcutTaken { get => shortcutTaken; set => Set(ref shortcutTaken, value); }

    /// <summary>What this ADA server has switched on, so an unavailable feature never looks broken.</summary>
    public IReadOnlyList<Feature> Features => app.Api?.Session is { State: Client.SessionState.SignedIn, Capabilities: var c }
        ?
        [
            new("Live answers", "Words appear as ADA writes them", c.Streaming),
            new("Memory", "Facts and preferences you approved", c.StructuredMemory),
            new("Tasks and goals", "Shared with your phone", c.HasWork),
            new("Modes", "Home, work and public", c.HasModes),
            new("Focus", "Hold nudges for 25 minutes", c.HasModes && c.OutreachFocus),
            new("Journal", "Files on the ADA laptop", c.HasJournal),
        ]
        : [];

    public void Refresh()
    {
        app.Reader.Refresh();
        app.Listener.Refresh();
        app.Breeze.Refresh();
        foreach (var name in new[] { nameof(Owner), nameof(Address), nameof(Model), nameof(Features), nameof(StartWithWindows) }) Raise(name);
    }
}
