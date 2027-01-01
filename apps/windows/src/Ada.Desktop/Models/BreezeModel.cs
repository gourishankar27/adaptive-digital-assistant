using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>Tracks this client's use of the single server-managed Breeze worker.</summary>
public sealed class BreezeModel(AppModel app, IBreeze breeze) : Observable
{
    private enum Stage { Off, Starting, On }
    private Stage stage;
    private int attempt, failures;
    private DateTime next;
    private bool resting;
    internal Func<DateTime> Clock { get; set; }=()=>DateTime.UtcNow;
    private DateTime prepared;
    private long? generation;
    internal void Tick()
    {
        if(stage==Stage.On && !app.Reader.Playing && (Clock()<prepared || Clock()-prepared>=TimeSpan.FromMinutes(5)))
            Detach();
    }

    internal void Interest(bool microphone=false) =>
        _=InterestAsync(app.Mind.Enabled("voice_ready",app.Mind.State?.ScopeId),microphone);

    internal Task InterestAsync(bool enabled,bool microphone=false)
    {
        if(!enabled || !app.Preferences.ReadAloud && !(microphone && app.Preferences.AnswerSpoken))
            return Task.CompletedTask;
        Tick();
        return KeepReadyAsync();
    }

    internal void Arrived()
    {
        // Older hosts can still start on sign-in. Only explicit interest renews the cache.
        if(app.Mind.Options.Any(o=>o.Option.Feature=="voice_ready"))Interest();
        else _=KeepReadyAsync();
    }
    internal void Rest(Client.SharedVoice? report)
    {
        resting=report!=null && report.Reason!="available";
        bool replaced=report!=null && generation!=null && generation!=report.Generation;
        generation=report?.Generation;
        if(resting && stage!=Stage.Off || stage==Stage.On && (replaced || report is { State: not "ready" })) Detach();
        else Refresh();
    }

    public bool Installed => breeze.Installed;
    public IVoice? Voice => stage == Stage.On && Use && Installed ? breeze : null;
    public bool Use
    {
        get => app.Preferences.Breeze;
        set
        {
            if (value == Use) return;
            app.Update(p => p with { Breeze = value });
            if (value) _ = KeepReadyAsync();
            else End();
            Raise();
        }
    }

    private string Fallback => app.Reader.HasBrooklyn ? "Brooklyn can speak on this PC." : "Answers stay on screen.";
    public string Status => stage switch
    {
        _ when resting && Use => "Shared Breeze is resting. " + Fallback,
        Stage.On => "Your phone and desktop share one Breeze on the ADA server. Turning it off here only affects this PC.",
        Stage.Starting => "The server is starting Breeze. This can take about a minute. " + Fallback,
        _ when !Use => "Breeze is off on this PC. " + Fallback,
        _ when failures > 0 => "ADA will retry Breeze when the server is ready. " + Fallback,
        _ => "Waiting for the ADA server. " + Fallback,
    };

    public async Task KeepReadyAsync()
    {
        if (resting || app.Locked || stage != Stage.Off || !Use || !Installed || Clock() < next) return;
        var mine = ++attempt;
        To(Stage.Starting);
        try
        {
            await breeze.StartAsync();
            if (mine != attempt) return;
            failures = 0;
            prepared=Clock();
            To(Stage.On);
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            if (mine != attempt) return;
            next = Clock() + Wait(++failures);
            To(Stage.Off);
            if (error is Client.AdaException { Failure: Client.Failure.SignedOut } refusal) app.Failed(refusal);
        }
    }

    internal static TimeSpan Wait(int failures) => TimeSpan.FromSeconds(Math.Min(600, 25 * Math.Pow(2, failures - 1)));

    /// <summary>Refresh the server connection without cancelling the current Brooklyn fallback.</summary>
    public void Failed()
    {
        Detach();
        _ = KeepReadyAsync();
    }

    public void End()
    {
        app.Reader.Stop();
        resting=false;
        generation=null;
        Detach();
    }

    private void Detach()
    {
        attempt++;
        failures = 0;
        next = default;
        breeze.End();
        To(Stage.Off);
    }

    public void Refresh()
    {
        Raise(nameof(Installed));
        Raise(nameof(Status));
    }

    private void To(Stage now)
    {
        stage = now;
        Refresh();
        app.Reader.Refresh();
    }
}
