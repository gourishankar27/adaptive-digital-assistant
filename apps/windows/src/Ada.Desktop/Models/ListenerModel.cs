using Ada.Client;
using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>
/// Writes what the owner says into the message box. It listens only after a press, never sends anything by
/// itself, and stops when the chat is hidden, changed or locked.
/// </summary>
public sealed class ListenerModel : Observable
{
    private readonly AppModel app;
    private readonly IHearing hearing;
    private Recording? now;

    private sealed class Recording(string before)
    {
        public string Before => before;
        public CancellationTokenSource Finish { get; } = new();
        public CancellationTokenSource Drop { get; } = new();
    }

    public ListenerModel(AppModel app, IHearing hearing)
    {
        this.app = app;
        this.hearing = hearing;
        Press = new Command(() => { if (On) Finish(); else _ = ListenAsync(); });
    }

    public Command Press { get; }
    public bool Installed => hearing.Installed;
    public bool Missing => !Installed;
    public bool On => now is not null;
    public bool Finishing => now?.Finish.IsCancellationRequested == true;

    public void Refresh()
    {
        Raise(nameof(Installed));
        Raise(nameof(Missing));
    }

    public async Task ListenAsync()
    {
        if (On || !Installed || app.Locked) return;
        app.Reader.Stop(); // ADA must not hear herself.
        app.Breeze.Interest(microphone:true);
        app.Vocabulary.Clear();
        app.Notice = "";
        var before = app.Chat.Draft.TrimEnd();
        if (before.Length > 0) before += " ";
        var room = AdaApi.MaxMessage - before.Length;
        if (room <= 0) { app.Notice = "This message is already as long as it can be."; return; }
        var mine = now = new Recording(before);
        Changed();
        var words = new Progress<string>(text => Show(mine, text));
        try
        {
            var all = await Task.Run(() => hearing.Listen(words, room, mine.Finish.Token, mine.Drop.Token));
            if (now != mine) return;
            Show(mine, all);
            if (app.Chat.Flow ? !TalkFlow.Words(all) : string.IsNullOrWhiteSpace(all)) app.Notice = "ADA didn't hear any words.";
            else await app.Vocabulary.FinalAsync(mine.Before, all, mine.Drop.Token);
        }
        catch (Exception) when (mine.Drop.IsCancellationRequested) { /* It was stopped. */ }
        catch (MicrophoneException error) { if (now == mine) app.Notice = error.Message; }
        catch (Exception error) when (error is not OutOfMemoryException) { if (now == mine) app.Notice = "Listening stopped. The words so far are in the message box."; }
        if (now != mine) return;
        now = null;
        Changed();
    }

    private void Show(Recording mine, string text)
    {
        if (now != mine || text.Length == 0) return;
        if(app.Chat.Flow && !TalkFlow.Words(text))return;
        var all = app.Chat.Flow ? TalkFlow.Append(mine.Before,text) : mine.Before + text;
        app.Chat.Hear(all.Length > AdaApi.MaxMessage ? all[..AdaApi.MaxMessage] : all, mine.Before.TrimEnd().Length);
    }

    /// <summary>Stops the microphone and keeps every word.</summary>
    public void Finish()
    {
        now?.Finish.Cancel();
        Raise(nameof(Finishing));
    }

    /// <summary>Stops at once. Words already in the message box stay there.</summary>
    public void Drop()
    {
        if (now is not { } old) return;
        now = null;
        old.Drop.Cancel();
        Changed();
    }

    private void Changed()
    {
        Raise(nameof(On));
        app.Chat.ListeningChanged();
    }
}
