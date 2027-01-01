using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>Reads one answer at a time aloud. Locking, signing out or moving to another chat stops it.</summary>
public sealed class ReaderModel : Observable
{
    public const string Sample = "Hello, I'm ADA, your AI assistant. We can take this one step at a time.";
    private readonly AppModel app;
    private readonly IVoice voice;
    private CancellationTokenSource? turn;
    private MessageRow? row;
    private bool sampling;

    public ReaderModel(AppModel app, IVoice voice)
    {
        this.app = app;
        this.voice = voice;
        Read = new Command(item => { if (item is MessageRow answer) _ = Toggle(answer); return Task.CompletedTask; });
        Try = new Command(() => { _ = TryAsync(); });
    }

    public Command Read { get; }
    public Command Try { get; }
    public bool Installed => voice.Installed;
    public bool Missing => !Installed;
    public bool Sampling { get => sampling; private set => Set(ref sampling, value, also: [nameof(TryText)]); }
    public string TryText => sampling ? "Stop" : app.Breeze.Voice is null ? "Hear Brooklyn" : "Hear Breeze";

    public void Refresh()
    {
        Raise(nameof(Installed));
        Raise(nameof(Missing));
        Raise(nameof(TryText));
    }

    private Task Toggle(MessageRow answer)
    {
        if (answer != row) return ReadAsync(answer);
        Stop();
        return Task.CompletedTask;
    }

    public async Task ReadAsync(MessageRow answer)
    {
        Stop();
        var text = SpokenText.From(answer.Text);
        if (app.Locked || text.Length == 0) return;
        app.Listener.Finish();
        row = answer;
        answer.Reading = true;
        await SpeakAsync(text);
    }

    private async Task TryAsync()
    {
        var again = !sampling;
        Stop();
        if (!again) return;
        app.Listener.Finish();
        Sampling = true;
        await SpeakAsync(Sample);
    }

    private async Task SpeakAsync(string text)
    {
        if (!Installed) { Stop(); return; }
        var mine = turn = new CancellationTokenSource();
        var breeze = app.Breeze.Voice;
        try { await Task.Run(() => (breeze ?? voice).Speak(text, mine.Token)); }
        catch (Exception) when (mine.IsCancellationRequested) { /* It was stopped. */ }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            if (breeze is not null) app.Breeze.Failed();
            app.Notice = breeze is null ? "ADA's voice stopped. The answer is still on screen." : "Breeze stopped, so Brooklyn speaks until it is back. The answer is still on screen.";
        }
        if (turn == mine) Stop();
    }

    public void Stop()
    {
        turn?.Cancel();
        turn = null;
        if (row is { } old) old.Reading = false;
        row = null;
        Sampling = false;
    }
}
