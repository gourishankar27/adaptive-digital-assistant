using Ada.Client;
using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>Reads one answer at a time aloud. Locking, signing out or moving to another chat stops it.</summary>
public sealed partial class ReaderModel : Observable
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
        ContinueDraft=new Command(()=>Interrupt(true),()=>CanContinue);
        Resume=new Command(ResumeAsync,()=>CanResume);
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
        if (app.Locked || text.Length == 0 || app.Listener.On) return;
        row = answer;
        answer.Reading = true;
        if(app.Listener.CanExtend && app.Chat.Selected is {} chat && app.Chat.Messages.Contains(answer) &&
            answer is {Mine:false,State:RowState.Settled} && answer.RequestId!=Guid.Empty)
            checkpoint=new(answer,chat.Id,chat.ScopeId,answer.Text,new SentenceReader(text));
        await SpeakAsync(checkpoint?.Sentences ?? new SentenceReader(text,false));
    }

    private async Task TryAsync()
    {
        var again = !sampling;
        Stop();
        if (!again || app.Listener.On) return;
        Sampling = true;
        await SpeakAsync(new SentenceReader(Sample,false));
    }

    private async Task SpeakAsync(SentenceReader reading)
    {
        app.Breeze.Tick();
        if(!app.Locked && app.Breeze.Voice==null && app.Breeze.Use && app.Breeze.Installed)
            _=app.Breeze.KeepReadyAsync();
        if (app.Locked || app.Input.Busy || !Installed) { Stop(); return; }
        using var mine = turn = new CancellationTokenSource();
        app.Wake.Interrupt();
        app.Recordings.Silence();
        Raise(nameof(Playing));
        RefreshMark();
        var breeze = app.Breeze.Voice;
        bool Current() => turn == mine && !mine.IsCancellationRequested && !app.Locked;
        Task Play(IVoice engine)
        {
            var task=PlayAfter(player,engine,reading,mine.Token);
            player=Released(task);
            return task;
        }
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
        checkpoint=null;
        StopCore();
        RefreshMark();
    }

    private void StopCore()
    {
        turn?.Cancel();
        turn = null;
        Raise(nameof(Playing));
        if (row is { } old) old.Reading = false;
        row = null;
        Sampling = false;
    }
}
