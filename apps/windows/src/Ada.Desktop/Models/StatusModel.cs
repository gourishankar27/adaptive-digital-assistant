using System.ComponentModel;
using Ada.Client;

namespace Ada.Desktop.Models;

[Flags]
public enum Signal
{
    Ready = 0, Paused = 1, Background = 2, Waiting = 4, Answering = 8, Speaking = 16,
    Transcribing = 32, Listening = 64, SignedOut = 128, Locked = 256
}

public sealed record ActivityView(Signal Signal, string Label, string Reason, bool Offline)
{
    public bool Active => Signal is Signal.Listening or Signal.Transcribing or Signal.Speaking or Signal.Answering;
    public string Accessible => Offline && Signal != Signal.Ready ? Label + " · offline" : Label;
    public string TrayText => "ADA · " + Accessible;
    public static ActivityView Choose(Signal reports, Link link)
    {
        var state = Signal.Ready;
        foreach (var candidate in Enum.GetValues<Signal>())
            if ((reports & candidate) != 0 && candidate > state) state = candidate;
        var (text, why) = state switch
        {
            Signal.Locked => ("Locked", "Unlock Windows to continue."),
            Signal.SignedOut => ("Signed out", "Sign in to continue."),
            Signal.Listening => ("Listening", "The laptop microphone is capturing your words."),
            Signal.Transcribing => ("Transcribing", "Capture ended. The recognizer is finishing the draft."),
            Signal.Speaking => ("Speaking", "Audio playback is active. Use Stop to interrupt it."),
            Signal.Answering => ("Answering", "An answer is in progress."),
            Signal.Waiting => ("Waiting", "An optional choice is on screen. It can be dismissed."),
            Signal.Background => ("Working", "The server has a current background work lease in this space."),
            Signal.Paused => ("Paused", "Optional activity is paused in Mind. Chat is available."),
            _ when link == Link.Offline => ("Offline", "The laptop service is unavailable. ADA will reconnect."),
            _ when link == Link.Connecting => ("Connecting", "ADA is checking the connection."),
            _ => ("Ready", "No active foreground operation.")
        };
        return new(state, text, why, link == Link.Offline && state < Signal.SignedOut);
    }
}

public sealed class StatusModel : Observable, IDisposable
{
    private readonly AppModel app;
    private readonly Observable[] sources;
    private ActivityView current = ActivityView.Choose(Signal.SignedOut, Link.SignedOut);
    private CancellationTokenSource poll = new();
    private Guid? observedSpace;
    private long observedRevision = -1, serial;
    private long backgroundEnd;
    private bool disposed;
    public ActivityView Current { get => current; private set => Set(ref current, value); }
    public Command Inspect { get; }
    public bool Details => app.Mind.Enabled("status", app.Mind.State?.ScopeId);

    public StatusModel(AppModel owner)
    {
        app = owner;
        sources = [app, app.Listener, app.Reader, app.Mind, app.Ideas, app.Coach];
        Inspect = new Command(() =>
        {
            if (!app.Locked && app.IsSignedIn) app.Notice = Current.Accessible + " · " + Current.Reason;
        });
        foreach (var source in sources) source.PropertyChanged += Observe;
        Refresh();
    }

    private void Observe(object? sender, PropertyChangedEventArgs e)
    {
        if (sender == app && e.PropertyName is not (nameof(app.Locked) or nameof(app.Link) or nameof(app.Busy))) return;
        if (sender == app.Mind && e.PropertyName != nameof(MindModel.Options)) return;
        Refresh();
    }

    private void Refresh()
    {
        if (disposed) return;
        var consent = Details ? app.Mind.State : null;
        if (observedSpace != consent?.ScopeId || observedRevision != (consent?.Revision ?? -1))
        {
            observedRevision = consent?.Revision ?? -1;
            observedSpace = consent?.ScopeId;
            Invalidate();
            Raise(nameof(Details));
        }
        Signal signals = Signal.Ready;
        if (app.Locked) signals |= Signal.Locked;
        if (app.Link == Link.SignedOut) signals |= Signal.SignedOut;
        if (app.Listener.On) signals |= app.Listener.Finishing ? Signal.Transcribing : Signal.Listening;
        if (app.Reader.Playing) signals |= Signal.Speaking;
        if (app.Busy) signals |= Signal.Answering;
        if (app.Coach.Offered || app.Ideas.Offered) signals |= Signal.Waiting;
        if (consent != null && backgroundEnd > Environment.TickCount64) signals |= Signal.Background;
        if (consent is { PauseBackground: true } or { PauseChoices: true }) signals |= Signal.Paused;
        var lastExplanation = Current.Accessible + " · " + Current.Reason;
        var next = ActivityView.Choose(signals, app.Link);
        if (Current != next && app.Notice == lastExplanation) app.Notice = "";
        Current = next;
    }

    private void Invalidate()
    {
        serial++;
        backgroundEnd = 0;
        poll.Cancel();
        poll.Dispose();
        poll = new();
    }

    internal async Task PollAsync(AdaApi api)
    {
        if (!Details || disposed || !ReferenceEquals(api, app.Api) || observedSpace is not Guid scope) return;
        long id = ++serial, started = Environment.TickCount64;
        var token = poll.Token;
        try
        {
            var result = await api.ActivityAsync(scope, token);
            if (token.IsCancellationRequested || id != serial || app.Api != api) return;
            backgroundEnd = result.Revision == observedRevision ? started + result.RemainingMs : 0;
            Refresh();
            if (backgroundEnd > Environment.TickCount64) _ = ExpireAsync(backgroundEnd, token);
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException)
        {
            if (id == serial && !token.IsCancellationRequested) { backgroundEnd = 0; Refresh(); }
        }
    }

    private async Task ExpireAsync(long expectedEnd, CancellationToken token)
    {
        try
        {
            while (expectedEnd == backgroundEnd && !token.IsCancellationRequested)
            {
                var wait = backgroundEnd - Environment.TickCount64;
                if (wait <= 0) { Refresh(); return; }
                await Task.Delay((int)Math.Min(wait, 60000), token);
            }
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
    }

    public void Dispose()
    {
        if (disposed) return;
        disposed = true;
        foreach (var source in sources) source.PropertyChanged -= Observe;
        poll.Cancel();
        poll.Dispose();
    }
}
