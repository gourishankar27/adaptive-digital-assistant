using Ada.Client;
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
    public bool HasBrooklyn => voice.Installed;
    public bool Installed => app.Breeze.Voice is not null || HasBrooklyn;
    public bool Playing => turn is not null;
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
        app.Breeze.Tick();
        if(!app.Locked && app.Breeze.Voice==null && app.Breeze.Use && app.Breeze.Installed)
            _=app.Breeze.KeepReadyAsync();
        if (app.Locked || !Installed) { Stop(); return; }
        using var mine = turn = new CancellationTokenSource();
        Raise(nameof(Playing));
        var breeze = app.Breeze.Voice;
        bool Current() => turn == mine && !mine.IsCancellationRequested && !app.Locked;
        Task Play(IVoice engine) => Task.Run(() => engine.Speak(text, mine.Token), mine.Token);
        try
        {
            if (breeze is null) { await Play(voice); return; }
            try { await Play(breeze); }
            catch (Exception error) when (error is not OutOfMemoryException)
            {
                if (!Current()) return;
                if (error is AdaException { Failure: Failure.SignedOut } signedOut)
                {
                    app.Failed(signedOut);
                    return;
                }
                if (error is not AdaException { Code: "laptop_voice_busy" }) app.Breeze.Failed();
                if (!Current()) return;
                if (error is SpeechInterruptedException)
                {
                    app.Notice = "Speech stopped. Use the speaker button to replay the answer.";
                    return;
                }
                if (!HasBrooklyn)
                {
                    app.Notice = "Breeze is unavailable. The answer is still on screen.";
                    return;
                }
                app.Notice = "Brooklyn is reading this answer while Breeze is unavailable.";
                await Play(voice);
            }
        }
        catch (Exception error) when (error is not OutOfMemoryException)
        {
            if (Current()) app.Notice = "ADA's voice stopped. The answer is still on screen.";
        }
        finally { if (turn == mine) Stop(); }
    }

    public void Stop()
    {
        turn?.Cancel();
        turn = null;
        Raise(nameof(Playing));
        if (row is { } old) old.Reading = false;
        row = null;
        Sampling = false;
    }
}
