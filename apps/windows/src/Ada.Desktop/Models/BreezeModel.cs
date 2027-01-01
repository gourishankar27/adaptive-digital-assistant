using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>Lets the owner try Breeze in place of Brooklyn until they change back or ADA closes.</summary>
public sealed class BreezeModel : Observable
{
    private enum Stage { Off, Starting, On }
    private readonly AppModel app;
    private readonly IBreeze breeze;
    private Stage stage;
    private int attempt;

    public BreezeModel(AppModel app, IBreeze breeze)
    {
        this.app = app;
        this.breeze = breeze;
        Switch = new Command(() => { if (stage == Stage.Off) _ = StartAsync(); else End(); });
    }

    public Command Switch { get; }
    public bool Installed => breeze.Installed;
    /// <summary>Breeze when it is ready. Brooklyn speaks while it loads and when it is off.</summary>
    public IVoice? Voice => stage == Stage.On ? breeze : null;
    public string SwitchText => stage switch { Stage.On => "Go back to Brooklyn", Stage.Starting => "Cancel", _ => "Try Breeze" };
    public string Status => stage switch
    {
        Stage.On => "Breeze is ADA's voice until you go back or quit ADA.",
        Stage.Starting => "Breeze is starting. This takes about half a minute. Brooklyn speaks until then.",
        _ => "Breeze is a larger voice that needs Docker and about 5 GB of this PC's graphics memory.",
    };

    public async Task StartAsync()
    {
        if (!Installed) return;
        var mine = ++attempt;
        To(Stage.Starting);
        try
        {
            await breeze.StartAsync();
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

    public void Refresh() => Raise(nameof(Installed));

    private void To(Stage next)
    {
        stage = next;
        Raise(nameof(SwitchText));
        Raise(nameof(Status));
        app.Reader.Refresh();
    }
}
