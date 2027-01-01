using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>Lets the owner try Breeze in place of Brooklyn until they change back or ADA closes.</summary>
public sealed class BreezeModel : Observable
{
    private enum Stage { Off, Starting, On }
    private readonly AppModel app;
    private readonly IBreeze breeze;
    private Stage stage;
    private bool small;
    private int attempt;

    public BreezeModel(AppModel app, IBreeze breeze)
    {
        this.app = app;
        this.breeze = breeze;
        Switch = new Command(() => { if (stage == Stage.Off) _ = StartAsync(false); else End(); });
        TrySmall = new Command(() => _ = StartAsync(true));
    }

    public Command Switch { get; }
    public Command TrySmall { get; }
    public bool Installed => breeze.Installed;
    public bool CanTrySmall => stage == Stage.Off && breeze.SmallInstalled;
    /// <summary>Breeze when it is ready. Brooklyn speaks while it loads and when it is off.</summary>
    public IVoice? Voice => stage == Stage.On ? breeze : null;
    public string SwitchText => stage switch { Stage.On => "Go back to Brooklyn", Stage.Starting => "Cancel", _ => "Try light Breeze" };
    public string Status => stage switch
    {
        Stage.On => $"The {(small ? "small" : "light")} Breeze is ADA's voice until you go back or quit ADA.",
        Stage.Starting => $"Breeze is starting. This takes {(small ? "about a minute" : "up to two minutes")}. Brooklyn speaks until then.",
        _ => "Breeze is a larger voice that needs Docker. Light needs about 4.5 GB of this PC's graphics memory" + (breeze.SmallInstalled ? ", and small about 2.2 GB." : "."),
    };

    public async Task StartAsync(bool small)
    {
        if (stage != Stage.Off || !(small ? breeze.SmallInstalled : Installed)) return;
        this.small = small;
        var mine = ++attempt;
        To(Stage.Starting);
        try
        {
            await breeze.StartAsync(small);
            if (mine == attempt) To(Stage.On);
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            if (mine != attempt) return; // It was cancelled.
            To(Stage.Off);
            app.Notice = "Breeze did not start. Check that Docker Desktop is open and that no game or other AI program is using the graphics card.";
        }
    }

    public void End()
    {
        attempt++;
        app.Reader.Stop();
        breeze.End();
        To(Stage.Off);
    }

    public void Refresh()
    {
        Raise(nameof(Installed));
        Raise(nameof(CanTrySmall));
        Raise(nameof(Status));
    }

    private void To(Stage next)
    {
        stage = next;
        Raise(nameof(SwitchText));
        Raise(nameof(CanTrySmall));
        Raise(nameof(Status));
        app.Reader.Refresh();
    }
}
