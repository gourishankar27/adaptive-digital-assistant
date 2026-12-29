using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Text.RegularExpressions;
using System.Windows.Data;
using System.Windows.Threading;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record ConversationRow(Guid Id, string Title, Guid ScopeId, long CreatedAt)
{
    public string When => Words.Day(CreatedAt);
    public override string ToString() => Title;
}

public sealed record SourceRow(string Label, string Title, string Quote);

public enum RowState { Settled, Writing, Stopping, NotSent, Unknown, NoAnswer }

public sealed partial class MessageRow : Observable
{
    private string text = "", problem = "";
    private RowState state;
    private bool sourcesOpen;

    public required bool Mine { get; init; }
    public Guid RequestId { get; init; }
    public string Time { get; init; } = "";
    /// <summary>Speech that nobody checked before it was sent.</summary>
    public bool Unchecked { get; init; }
    public string Text { get => text; set => Set(ref text, value, also: [nameof(HasSources), nameof(IsThinking), nameof(HasText)]); }
    public RowState State
    {
        get => state;
        set => Set(ref state, value, also: [nameof(IsThinking), nameof(IsWriting), nameof(HasProblem), nameof(CanRetry), nameof(CanCheck), nameof(HasSources)]);
    }
    public string Problem { get => problem; set => Set(ref problem, value); }
    public bool HasText => text.Length > 0;
    public bool IsWriting => state is RowState.Writing or RowState.Stopping;
    public bool IsThinking => IsWriting && text.Length == 0;
    public bool HasProblem => state is RowState.NotSent or RowState.Unknown or RowState.NoAnswer;
    public bool CanRetry => state is RowState.NotSent or RowState.NoAnswer;
    public bool CanCheck => state is RowState.Unknown;
    public bool HasSources => !Mine && !IsWriting && Labels().IsMatch(text);
    public bool SourcesOpen { get => sourcesOpen; set => Set(ref sourcesOpen, value); }
    public ObservableCollection<SourceRow> Sources { get; } = [];

    [GeneratedRegex(@"\[[MDC][1-9][0-9]*\]")]
    private static partial Regex Labels();
}

/// <summary>Conversations and the one answer in progress. The main window and quick panel share it.</summary>
public sealed class ChatModel : Observable
{
    private const int Shown = 60;
    private readonly AppModel app;
    private readonly DispatcherTimer paint;
    private readonly List<ChatEvent> history = [];
    private ConversationRow? selected;
    private Space? newSpace;
    private string draft = "", search = "", turnText = "";
    private bool loading, hasEarlier, placed;
    private int version, shown = Shown;
    private Turn? turn;

    private sealed class Turn(Guid conversation, Guid request, string question, bool memory, MessageRow answer)
    {
        public Guid Conversation => conversation;
        public Guid Request => request;
        public string Question => question;
        public bool Memory => memory;
        public MessageRow Answer => answer;
        public CancellationTokenSource Stop { get; set; } = new();
        public bool Active { get; set; }
    }

    public ChatModel(AppModel app)
    {
        this.app = app;
        paint = new DispatcherTimer(TimeSpan.FromMilliseconds(60), DispatcherPriority.Background, (_, _) => Paint(), Dispatcher.CurrentDispatcher);
        paint.Stop();
        Visible = CollectionViewSource.GetDefaultView(Conversations);
        Visible.Filter = row => search.Length == 0 || ((ConversationRow)row).Title.Contains(search, StringComparison.CurrentCultureIgnoreCase);
        New = new Command(StartNew, () => app.Link == Link.Online);
        Send = new Command(SendAsync, () => CanSend);
        StopAnswer = new Command(StopAsync, () => turn is { Active: true, Answer.State: RowState.Writing });
        Retry = new Command(row => row is MessageRow message ? RetryAsync(message) : Task.CompletedTask);
        Check = new Command(app.BeatAsync);
        ShowSources = new Command(row => row is MessageRow message ? SourcesAsync(message) : Task.CompletedTask);
        Earlier = new Command(() => { shown += Shown; Rebuild(); });
    }

    public ObservableCollection<ConversationRow> Conversations { get; } = [];
    public ObservableCollection<MessageRow> Messages { get; } = [];
    public ObservableCollection<Space> Spaces { get; } = [];
    public ICollectionView Visible { get; }
    public Command New { get; }
    public Command Send { get; }
    public Command StopAnswer { get; }
    public Command Retry { get; }
    public Command Check { get; }
    public Command ShowSources { get; }
    public Command Earlier { get; }
    /// <summary>Raised when the newest text should be brought into view. True forces it.</summary>
    public event Action<bool>? Grew;

    /// <summary>Whether someone can currently see the chat, set by the windows.</summary>
    public Func<bool> IsWatched { get; set; } = () => false;

    public string Draft { get => draft; set => Set(ref draft, value, also: [nameof(CanSend)]); }
    public string Search { get => search; set { if (Set(ref search, value)) { Visible.Refresh(); Raise(nameof(Selected)); } } }
    public bool Loading { get => loading; private set => Set(ref loading, value, also: [nameof(ShowsWelcome)]); }
    public bool HasEarlier { get => hasEarlier; private set => Set(ref hasEarlier, value); }
    public bool UseMemory
    {
        get => app.Preferences.UseMemory;
        set { app.Update(p => p with { UseMemory = value }); Raise(); }
    }
    public Space? NewSpace { get => newSpace; set => Set(ref newSpace, value); }
    public bool IsNew => selected is null;
    public bool ShowsWelcome => Messages.Count == 0 && !Loading;
    public Guid? ScopeId => selected?.ScopeId;
    public string Title => selected?.Title ?? "New chat";
    public bool CanSend => app.Link == Link.Online && turn is not { Active: true } && !string.IsNullOrWhiteSpace(draft) && !Loading;

    public ConversationRow? Selected
    {
        get => selected;
        set
        {
            // Filtering the list clears its selection; the open conversation stays open.
            if (value is null || !Set(ref selected, value, also: [nameof(IsNew), nameof(Title)])) return;
            app.Update(p => p with { Conversation = value.Id });
            _ = OpenAsync(value);
        }
    }

    public async Task LoadAsync()
    {
        var mine = ++version;
        Loading = Messages.Count == 0;
        await app.TryAsync(async api =>
        {
            var rows = await api.ConversationsAsync();
            var scopes = await api.ScopesAsync();
            if (mine != version) return;
            Fill(rows);
            var chosen = NewSpace;
            Spaces.Clear();
            Spaces.Add(new Space(null, "New private space"));
            foreach (var scope in scopes.OrderByDescending(s => s.CreatedAt)) Spaces.Add(new Space(scope.Id, scope.Name));
            NewSpace = Spaces.FirstOrDefault(s => s == chosen) ?? Spaces[0];
            var pending = api.Session.Pending;
            if (placed && selected is null && pending is null)
            {
                // A reconnect must not move a half-written message into another chat.
                Loading = false;
                return;
            }
            placed = true;
            var wanted = pending?.ConversationId ?? selected?.Id ?? app.Preferences.Conversation;
            var next = Conversations.FirstOrDefault(c => c.Id == wanted) ?? Conversations.FirstOrDefault();
            if (next is null)
            {
                Loading = false;
                StartNew();
                return;
            }
            Set(ref selected, next, nameof(Selected), nameof(IsNew), nameof(Title));
            await OpenAsync(next);
            if (pending is not null && turn is not { Active: true }) _ = ResumeAsync(api, pending);
        });
        if (mine == version) Loading = false;
    }

    private void Fill(List<Conversation> rows)
    {
        var next = rows.Select(c => new ConversationRow(c.Id, c.Title, c.ScopeId, c.CreatedAt)).OrderByDescending(c => c.CreatedAt).ToList();
        if (next.SequenceEqual(Conversations)) return;
        Conversations.Clear();
        foreach (var row in next) Conversations.Add(row);
        Raise(nameof(Selected)); // Refilling the list cleared its highlight.
    }

    private async Task OpenAsync(ConversationRow row)
    {
        var mine = ++version;
        shown = Shown;
        history.Clear();
        Rebuild();
        Loading = true;
        await app.TryAsync(async api =>
        {
            var events = await api.HistoryAsync(row.Id);
            if (mine != version) return;
            history.AddRange(events);
        });
        if (mine != version) return;
        Loading = false;
        Rebuild();
        Grew?.Invoke(true);
    }

    private void StartNew()
    {
        version++;
        var last = selected?.ScopeId;
        Set(ref selected, null, nameof(Selected), nameof(IsNew), nameof(Title));
        history.Clear();
        Loading = false;
        NewSpace = Spaces.FirstOrDefault(s => s.Id is not null && s.Id == last) ?? Spaces.FirstOrDefault();
        Rebuild();
    }

    private void Rebuild()
    {
        Messages.Clear();
        HasEarlier = history.Count > shown;
        var recent = history.Skip(Math.Max(0, history.Count - shown)).ToList();
        var answered = history.Where(e => e.Role == "assistant").Select(e => e.RequestId).ToHashSet();
        foreach (var item in recent)
        {
            if (item.RequestId == turn?.Request) continue;
            Messages.Add(new MessageRow
            {
                Mine = item.Role == "user", Text = item.Content, RequestId = item.RequestId,
                Time = Words.Time(item.CreatedAt), Unchecked = item.TrustClass == "spoken_unreviewed",
            });
            if (item is { Role: "user", RequestStatus: "failed" } && !answered.Contains(item.RequestId))
                Messages.Add(new MessageRow { Mine = false, RequestId = item.RequestId, State = RowState.NoAnswer, Problem = "ADA did not finish this answer." });
        }
        if (turn is not null && turn.Conversation == selected?.Id)
        {
            Messages.Add(new MessageRow { Mine = true, Text = turn.Question, RequestId = turn.Request, Time = Words.Now });
            Messages.Add(turn.Answer);
        }
        Raise(nameof(ShowsWelcome));
    }

    private async Task SendAsync()
    {
        var text = draft.Trim();
        if (!CanSend || text.Length is 0 or > AdaApi.MaxMessage) return;
        if (selected is null && !await CreateAsync(text)) return;
        Draft = "";
        Settle();
        await AskAsync(new Turn(selected!.Id, Guid.NewGuid(), text, UseMemory, new MessageRow { Mine = false, Time = Words.Now, State = RowState.Writing }));
    }

    private async Task<bool> CreateAsync(string text)
    {
        ConversationRow? made = null;
        var uncertain = false;
        await app.TryAsync(async api =>
        {
            var row = await api.CreateAsync(Words.TitleFrom(text), NewSpace?.Id);
            made = new ConversationRow(row.Id, row.Title, row.ScopeId, row.CreatedAt);
        }, error =>
        {
            uncertain = error.Failure == Failure.Uncertain;
            app.Notice = uncertain ? "The connection dropped while starting the chat. Check the list before sending again." : error.Friendly;
        });
        if (uncertain) await app.TryAsync(async api => Fill(await api.ConversationsAsync()));
        if (made is null) return false;
        Conversations.Insert(0, made);
        Set(ref selected, made, nameof(Selected), nameof(IsNew), nameof(Title));
        app.Update(p => p with { Conversation = made.Id });
        return true;
    }

    private Task AskAsync(Turn next)
    {
        turn = next;
        Rebuild();
        Grew?.Invoke(true);
        return FollowAsync(next, (api, stop) => api.AskAsync(next.Conversation, next.Request, next.Question, next.Memory, false, stop));
    }

    private Task ResumeAsync(AdaApi api, PendingReply pending)
    {
        if (turn?.Request != pending.RequestId)
        {
            var asked = history.FirstOrDefault(e => e.RequestId == pending.RequestId && e.Role == "user")?.Content ?? "";
            turn = asked.Length == 0 ? null
                : new Turn(pending.ConversationId, pending.RequestId, asked, true, new MessageRow { Mine = false, Time = Words.Now });
            if (turn is null)
            {
                // The message never reached this conversation. Clearing the marker lets the owner carry on.
                api.Session.Track(null);
                return Task.CompletedTask;
            }
        }
        turn!.Answer.State = RowState.Writing;
        Rebuild();
        return FollowAsync(turn, (_, stop) => api.ContinueAsync(pending, stop));
    }

    private async Task FollowAsync(Turn mine, Func<AdaApi, CancellationToken, IAsyncEnumerable<ReplyUpdate>> source)
    {
        if (app.Api is not { } api) return;
        mine.Stop = new CancellationTokenSource();
        mine.Active = true;
        turnText = mine.Answer.Text;
        app.Busy = true;
        Raise(nameof(CanSend));
        paint.Start();
        try
        {
            await foreach (var update in source(api, mine.Stop.Token))
            {
                turnText = update.Text;
                if (update.State == "cancel_requested") mine.Answer.State = RowState.Stopping;
                if (update.Finished) Finish(mine, update);
            }
        }
        catch (OperationCanceledException) { /* Locked or signed out. The answer continues on the server. */ }
        catch (AdaException error)
        {
            app.Failed(error);
            var settled = api.Session.Pending is null;
            mine.Answer.Problem = error.Failure switch
            {
                Failure.Changed when settled => "This conversation moved on. Copy the message and send it again.",
                _ when settled => "Not sent. " + error.Friendly,
                _ => "ADA can't be reached. It may still be answering.",
            };
            mine.Answer.State = settled ? RowState.NotSent : RowState.Unknown;
        }
        finally
        {
            mine.Active = false;
            if (turn == mine || turn is null)
            {
                paint.Stop();
                app.Busy = false;
            }
            Raise(nameof(CanSend));
        }
    }

    private void Finish(Turn mine, ReplyUpdate update)
    {
        var row = mine.Answer;
        var reply = update.Reply;
        if (reply?.Status == "completed")
        {
            row.Text = update.Text;
            row.State = RowState.Settled;
            if (!IsWatched()) app.Tell("ADA answered", "Your answer is ready.", Page.Chat);
        }
        else
        {
            row.Problem = update.State == "cancelled" ? "Stopped." : "ADA did not finish this answer.";
            row.State = RowState.NoAnswer;
        }
        Grew?.Invoke(false);
    }

    private void Paint()
    {
        if (turn is not { Active: true } live || live.Answer.Text == turnText || !live.Answer.IsWriting) return;
        live.Answer.Text = turnText;
        Grew?.Invoke(false);
    }

    /// <summary>Moves the finished exchange into history so the next one starts clean.</summary>
    private void Settle()
    {
        if (turn is null) return;
        if (turn.Answer.State == RowState.Settled && turn.Conversation == selected?.Id)
        {
            var now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
            history.RemoveAll(e => e.RequestId == turn.Request);
            history.Add(new ChatEvent(Guid.NewGuid(), "user", turn.Question, "user_explicit", turn.Request, "completed", now));
            history.Add(new ChatEvent(Guid.NewGuid(), "assistant", turn.Answer.Text, "model_generated", turn.Request, "completed", now));
        }
        turn = null;
    }

    private Task StopAsync()
    {
        if (turn is not { Active: true } live || app.Api?.Attempt is not { } attempt || attempt.Request != live.Request) return Task.CompletedTask;
        live.Answer.State = RowState.Stopping;
        return app.TryAsync(api => api.StopAsync(attempt.Request, attempt.Number));
    }

    private Task RetryAsync(MessageRow row)
    {
        if (app.Link != Link.Online || turn is { Active: true }) return Task.CompletedTask;
        if (turn is not null && row == turn.Answer)
        {
            // The same identifier and words, so ADA can never answer one question twice.
            row.Text = "";
            row.State = RowState.Writing;
            return AskAsync(turn);
        }
        Draft = history.FirstOrDefault(e => e.RequestId == row.RequestId && e.Role == "user")?.Content ?? Draft;
        return Task.CompletedTask;
    }

    private async Task SourcesAsync(MessageRow row)
    {
        if (row.SourcesOpen) { row.SourcesOpen = false; return; }
        var id = row.RequestId != Guid.Empty ? row.RequestId : turn?.Answer == row ? turn.Request : Guid.Empty;
        await app.TryAsync(async api =>
        {
            var reply = await api.RequestAsync(id);
            row.Sources.Clear();
            foreach (var c in reply.Citations)
                row.Sources.Add(new SourceRow(c.Label, $"{c.Subject}, {c.Predicate}: {c.Value}" + (c.Conflict ? " (sources disagree)" : ""), c.Evidence.Quote));
            foreach (var d in reply.DocumentCitations)
                row.Sources.Add(new SourceRow(d.Label, $"{d.Filename}, lines {d.LineStart} to {d.LineEnd}", d.Evidence.Quote));
            if (row.Sources.Count == 0) row.Sources.Add(new SourceRow("", "This source is no longer available.", ""));
            row.SourcesOpen = true;
        });
    }

    public void Clear()
    {
        version++;
        placed = false;
        turn?.Stop.Cancel();
        turn = null;
        turnText = "";
        paint.Stop();
        app.Busy = false;
        history.Clear();
        Messages.Clear();
        Conversations.Clear();
        Spaces.Clear();
        Draft = "";
        Search = "";
        HasEarlier = false;
        Loading = false;
        Set(ref selected, null, nameof(Selected), nameof(IsNew), nameof(Title));
        Raise(nameof(ShowsWelcome));
    }
}
