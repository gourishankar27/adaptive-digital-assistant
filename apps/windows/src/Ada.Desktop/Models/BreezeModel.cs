using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>Keeps Breeze, ADA's voice on this PC, ready while the app is open. Brooklyn speaks whenever it is not.</summary>
public sealed class BreezeModel(AppModel app, IBreeze breeze) : Observable
{
    private enum Stage { Off, Starting, On }
    private const string Cost = "Breeze uses 2.2 GB of this PC's graphics memory while ADA is open.";
    private Stage stage;
    private int attempt, failures;
    private DateTime next;

    public bool Installed => breeze.Installed;
    public IVoice? Voice => stage == Stage.On ? breeze : null;
    public bool Use
    {
        get => app.Preferences.Breeze;
        set
        {
            if (value == Use) return;
            app.Update(p => p with { Breeze = value });
            failures = 0;
            next = default;
            if (value) _ = KeepReadyAsync();
            else End();
            Raise();
        }
    }
    public string Status => stage switch
    {
        Stage.On => Cost + " Turn it off when a game needs that, and Brooklyn speaks, as on your phone.",
        Stage.Starting => "Breeze is starting, which takes about a minute. Brooklyn speaks until then.",
        _ when !Use => "Brooklyn speaks, as on your phone. " + Cost,
        _ when failures > 0 => "Breeze did not start, so Brooklyn speaks. ADA tries again by itself. Check that Docker Desktop is open and that no game is using the graphics card.",
        _ => "Breeze is not running, so Brooklyn speaks.",
    };

    /// <summary>Starts Breeze unless it runs, is off or failed a moment ago. Docker often starts later than ADA.</summary>
    public async Task KeepReadyAsync()
    {
        if (stage != Stage.Off || !Use || !Installed || DateTime.UtcNow < next) return;
        var mine = ++attempt;
        To(Stage.Starting);
        try
        {
            await breeze.StartAsync();
            if (mine != attempt) return; // It was turned off meanwhile.
            failures = 0;
            To(Stage.On);
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            if (mine != attempt) return;
            next = DateTime.UtcNow + Wait(++failures);
            To(Stage.Off);
        }
    }

    internal static TimeSpan Wait(int failures) => TimeSpan.FromSeconds(Math.Min(600, 25 * Math.Pow(2, failures - 1)));

    /// <summary>It stopped while it was speaking, so it is loaded again.</summary>
    public void Failed()
    {
        End();
        _ = KeepReadyAsync();
    }

    private void End()
    {
        attempt++;
        app.Reader.Stop();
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
        Raise(nameof(Status));
        app.Reader.Refresh();
    }
}
