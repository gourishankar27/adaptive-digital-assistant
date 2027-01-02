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
    private bool sourcesOpen, reading;

    public required bool Mine { get; init; }
    public Guid RequestId { get; set; }
    public string Time { get; init; } = "";
    /// <summary>Speech that nobody checked before it was sent.</summary>
    public bool Unchecked { get; init; }
    public string Text { get => text; set => Set(ref text, value, also: [nameof(HasSources), nameof(IsThinking), nameof(HasText), nameof(HasAnswer)]); }
    public RowState State
    {
        get => state;
        set => Set(ref state, value, also: [nameof(IsThinking), nameof(IsWriting), nameof(HasProblem), nameof(CanRetry), nameof(CanCheck), nameof(HasSources), nameof(HasAnswer)]);
    }
    public string Problem { get => problem; set => Set(ref problem, value); }
    public bool HasText => text.Length > 0;
    public bool IsWriting => state is RowState.Writing or RowState.Stopping;
    public bool IsThinking => IsWriting && text.Length == 0;
    public bool HasProblem => state is RowState.NotSent or RowState.Unknown or RowState.NoAnswer;
    private bool joined;
    public bool Joined {get=>joined;internal set=>Set(ref joined,value,also:[nameof(CanRetry)]);}
    public bool CanRetry => !Joined && state is RowState.NotSent or RowState.NoAnswer;
    public bool CanCheck => state is RowState.Unknown;
    public bool HasAnswer => !Mine && state == RowState.Settled && HasText;
    public bool HasSources => HasAnswer && Labels().IsMatch(text);
    public bool SourcesOpen { get => sourcesOpen; set => Set(ref sourcesOpen, value); }
    public ObservableCollection<SourceRow> Sources { get; } = [];
    /// <summary>ADA is reading this answer aloud.</summary>
    public bool Reading { get => reading; set => Set(ref reading, value); }

    [GeneratedRegex(@"\[[MDC][1-9][0-9]*\]")]
    private static partial Regex Labels();
}

/// <summary>Conversations and the one answer in progress. The main window and quick panel share it.</summary>
public sealed partial class ChatModel : Observable
{
    private const int Shown = 60;
    private readonly AppModel app;
    internal AppModel Host => app;
    public ReaderModel Reader => app.Reader;
    public CoachModel Coach => app.Coach;
    public IdeaModel Ideas => app.Ideas;
    public ScheduleModel Schedules => app.Schedules;
    public VocabularyModel Vocabulary => app.Vocabulary;
    public MeaningModel Meanings => app.Meanings;
    public LexiconModel Lexicon => app.Lexicon;
    public ReviewPanel Panel => app.Panel;
    public CheckupModel Checkup => app.Checkup;
    public ReviewModel Review => app.Review;
    internal Func<bool> ExtrasVisible { get; set; } = () => false;
    public ListenerModel Listener => app.Listener;
    private readonly Dictionary<Guid,DraftOrigins> drafts = [];
    private readonly DraftHistory edits = new();
    private DraftOrigins origins = DraftOrigins.From("");
    internal event Action? DraftReplaced;
    internal int Caret { get; set; }
    internal int Selection { get; set; }
    internal bool Composing { get; set; }
    private readonly SemaphoreSlim syncing = new(1, 1);
    internal event Action<ChatChange>? Removed;
    private long removalGeneration;
    private long removalSequence;
    internal bool RemovalSynced(long sequence) => sequence > 0 && removalSequence >= sequence;
    // Local invalidation precedes acknowledgement, which can fail and be retried.
    private long removalRevision;
    private void SwitchDraft(Guid? destination)
    {
        if(app.Page==Page.Chat) app.Panel.Clear();
        Coach.Clear();
        Ideas.Clear();
        Schedules.Clear();
        Vocabulary.Clear();
        Meanings.Clear();
        Lexicon.Clear();
        Review.Clear();
        Checkup.Clear();
        app.Listener.Drop();
        var source = selected?.Id ?? Guid.Empty;
        if (Draft.Length > 0) drafts[source] = origins;
        else drafts.Remove(source);
        Replace(drafts.GetValueOrDefault(destination ?? Guid.Empty, DraftOrigins.From("")));
        spoken = false;
    }

    public async Task SyncRemovedAsync(AdaApi api)
    {
        if (!api.HasLibrary || app.Locked || api != app.Api) return;
        var generation = removalGeneration;
        await syncing.WaitAsync();
        try
        {
            if (generation == removalGeneration && api == app.Api && !app.Locked)
                await ReconcileAsync(api, generation);
        }
        finally { syncing.Release(); }
    }

    private async Task ReconcileAsync(AdaApi api, long generation)
    {
        var owner = api.Session.Owner;
        while (true)
        {
            var changes = await api.LibraryAsync<SyncPage>("changes", new { after = removalSequence });
            if (app.Locked || app.Api != api || generation != removalGeneration || owner != api.Session.Owner) return;
            if (changes.Owner != owner?.Id) throw new AdaException(Failure.Changed);
            if (changes.Changes.Length == 0) return;
            var last = removalSequence;
            foreach (var change in changes.Changes)
            {
                if (change.Sequence != last + 1) throw new AdaException(Failure.Changed);
                removalRevision++;
                app.Memory.ClearOrigin();
                app.Panel.LibraryChanged(change);
                app.Memory.Facts.Clear();
                app.Memory.Suggestions.Clear();
                Coach.Clear();
                Ideas.Clear();
                Schedules.Clear();
                Vocabulary.Clear();
                Meanings.Clear();
                Lexicon.Clear();
                Review.Clear();
                Checkup.Clear();
                var ids = change.Ids.ToHashSet();
                var requests = change.Requests.ToHashSet();
                foreach (var removed in requests) app.Notices.Resolve(removed);
                if (api.Session.Pending is { } pending && (ids.Contains(pending.ConversationId) || requests.Contains(pending.RequestId)))
                    api.Session.Track(null);
                if (turn is not null && (ids.Contains(turn.Conversation) || requests.Contains(turn.Request)))
                {
                    turn.Stop.Cancel();
                    turn = null;
                    turnText = "";
                    paint.Stop();
                    app.Busy = false;
                }
                if (selected is not null && (ids.Contains(selected.Id) || history.Any(e => requests.Contains(e.RequestId))))
                {
                    if (ids.Contains(selected.Id)) Draft = "";
                    StartNew();
                }
                foreach (var id in ids) drafts.Remove(id);
                foreach (var row in Conversations.Where(r => ids.Contains(r.Id)).ToArray()) Conversations.Remove(row);
                if (app.Preferences.Conversation is Guid previous && ids.Contains(previous))
                    app.Update(p => p with { Conversation = null });
                Removed?.Invoke(change);
                last = change.Sequence;
            }
            var ack = await api.LibraryAsync<System.Text.Json.JsonElement>("ack", new { after = last });
            if (app.Locked || app.Api != api || generation != removalGeneration || owner != api.Session.Owner) return;
            if (!ack.TryGetProperty("sequence", out var sequence) || !sequence.TryGetInt64(out var n) || n < last)
                throw new AdaException(Failure.Changed);
            removalSequence = last;
            if (app.Page==Page.Memory) await app.Memory.LoadAsync();
            if (changes.Changes.Length < 100) return;
        }
    }
    private readonly DispatcherTimer paint;
    private readonly List<ChatEvent> history = [];
    private ConversationRow? selected;
    private Space? newSpace;
    private string draft = "", search = "", turnText = "";
    private bool loading, hasEarlier, placed, spoken;
    private int version, shown = Shown;
    private Turn? turn;
    // The reply is already visible. Only a simulated jump straight to night needs to
    // wait for the optional work. Sending the next message must remain independent.
    internal Task AfterReply => turn?.Additions ?? Task.CompletedTask;

    private sealed class Turn(Guid conversation, Guid request, string question, bool memory, MessageRow answer, bool spoken = false)
    {
        public Guid Conversation => conversation;
        public Guid Request => request;
        public string Question => question;
        public bool Memory => memory;
        public MessageRow Answer => answer;
        /// <summary>The owner asked by voice, so ADA answers by voice.</summary>
        public bool Spoken => spoken;
        public bool Wake {get;init;}
        public OriginRange[]? Ranges { get; set; }
        public Correction? Correction { get; set; }
        public Guid OriginOperation { get; } = Guid.NewGuid();
        public bool First { get; set; } = true;
        public long Started {get;}=Environment.TickCount64;
        public DraftOrigins? Original {get;init;}
        public JoinMark? Joined {get;init;}
        public bool SawText {get;set;}
        public TaskCompletionSource Ended {get;}=new(TaskCreationOptions.RunContinuationsAsynchronously);
        public Task Additions { get; set; } = Task.CompletedTask;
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
        SendSeparately=new Command(ConfirmSeparate,()=>CheckDuplicate && CanSend);
        JoinThought=new Command(JoinAsync,()=>OfferJoin);
        ReviewVoice = new Command(() =>
        {
            Replace(Vocabulary.Review(origins));
        }, () => CanReviewVoice);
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
    public Command ReviewVoice { get; }
    public bool CanReviewVoice => origins.Codes.Contains('D') && !app.Listener.On &&
        app.Mind.Enabled("said_by", ScopeId ?? NewSpace?.Id);
    public Command StopAnswer { get; }
    public Command Retry { get; }
    public Command Check { get; }
    public Command ShowSources { get; }
    public Command Earlier { get; }
    /// <summary>Raised when the newest text should be brought into view. True forces it.</summary>
    public event Action<bool>? Grew;

    /// <summary>Whether someone can currently see the chat, set by the windows.</summary>
    public Func<bool> IsWatched { get; set; } = () => false;

    private bool fromWake;
    internal void WakeDraft(string text)
    {
        if(!app.Locked && draft=="")
        {
            Hear(text);
            fromWake=true;
            spoken=false;
        }
    }
    public string Draft
    {
        get => draft;
        set { Vocabulary.Clear(); Replace(DraftOrigins.From(value)); }
    }

    private void Replace(DraftOrigins value, bool edited = false)
    {
        if (!edited) { edits.Clear(); Caret = value.Text.Length; Selection = 0; Composing = false; }
        if (string.IsNullOrWhiteSpace(value.Text)) spoken = false;
        if(value.Text.Length==0)fromWake=false;
        origins = value;
        ResetRepeat();
        draftJoin=null;
        Review.Draft(value.Text, value.Codes.All(c => c is 'T' or 'V' or 'D'));
        if (value.Text.Length > 0 && Ideas.Offered) Ideas.Clear();
        if (value.Text.Length > 0 && Meanings.Visible && app.Page == Page.Chat) Meanings.Clear();
        if (app.Page == Page.Chat && (Lexicon.Asking || Lexicon.Visible)) Lexicon.Clear();
        if (value.Text.Length > 0 && Schedules.IsOpen && app.Page == Page.Chat) Schedules.Clear();
        Set(ref draft, value.Text, nameof(Draft), nameof(CanSend));
        UpdateJoin();
        Raise(nameof(CanReviewVoice));
        if (!edited) DraftReplaced?.Invoke();
    }

    internal void Edit(string text, int at, int removed, int added, char origin, bool undo = false, bool redo = false)
    {
        if (app.Locked || text == draft || app.Listener.On) return;
        if (added > 0) app.Breeze.Interest();
        var changed = origins.Edit(text, at, removed, added, origin);
        Vocabulary.Edited();
        Replace(edits.Change(origins, changed, undo, redo), true);
    }

    internal void InsertSuggestion(string words) => Replace(DraftOrigins.From(words, 'B'));

    /// <summary>Words from the microphone. The owner sees them here before anything is sent.</summary>
    internal void Hear(string text, int keep = 0, SpellingMark[]? marks = null)
    {
        var next = origins.Dictate(text, keep);
        foreach (var m in marks ?? [])
            if (m.Unsure)
                next = next with { Codes = next.Codes[..m.Start] + new string('U', m.End-m.Start) + next.Codes[m.End..] };
        Replace(next);
        spoken = true;
    }

    internal void ListeningChanged() { Raise(nameof(CanSend)); Raise(nameof(CanReviewVoice)); }

    public string Search { get => search; set { if (Set(ref search, value)) { Visible.Refresh(); Raise(nameof(Selected)); } } }
    public bool Loading { get => loading; private set => Set(ref loading, value, also: [nameof(ShowsWelcome)]); }
    public bool HasEarlier { get => hasEarlier; private set => Set(ref hasEarlier, value); }
    public bool UseMemory
    {
        get => app.Preferences.UseMemory;
        set { app.Update(p => p with { UseMemory = value }); Raise(); }
    }
    public Space? NewSpace { get => newSpace; set { if (Set(ref newSpace, value)) Vocabulary.Clear(); } }
    public bool IsNew => selected is null;
    public bool ShowsWelcome => Messages.Count == 0 && !Loading;
    public Guid? ScopeId => selected?.ScopeId;
    public string Title => selected?.Title ?? "New chat";
    public bool CanSend => !joining && app.Link == Link.Online && turn is not { Active: true } && !string.IsNullOrWhiteSpace(draft) && !Loading && !app.Listener.On;

    public ConversationRow? Selected
    {
        get => selected;
        set
        {
            // Filtering the list clears its selection; the open conversation stays open.
            if (value is null || value == selected) return;
            SwitchDraft(value.Id);
            Set(ref selected, value, also: [nameof(IsNew), nameof(Title)]);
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
            await SyncRemovedAsync(api);
            if (mine != version) return;
            var snapshot = removalRevision;
            var rows = await api.ConversationsAsync();
            var scopes = await api.ScopesAsync();
            if (mine != version || snapshot != removalRevision) return;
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
            if (pending is not null && api.Session.Pending == pending && turn is not { Active: true })
                _ = ResumeAsync(api, pending);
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
        SwitchDraft(null);
        Set(ref selected, null, nameof(Selected), nameof(IsNew), nameof(Title));
        history.Clear();
        Loading = false;
        NewSpace = Spaces.FirstOrDefault();
        Rebuild();
    }

    private void Rebuild()
    {
        app.Reader.Stop();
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
        if(!fromWake && !HasJoinedDraft && await app.Actions.Submit(origins,ScopeId??NewSpace?.Id))return;
        var explicitSeparate=separately;
        separately=false;
        if(!explicitSeparate && app.Listener.CanExtend && turn is {Answer.State:RowState.Settled} last &&
            selected?.Id==last.Conversation && TalkFlow.Similar(last.Question,text,Environment.TickCount64-last.Started))
        {
            repeat=last.Request;
            Raise(nameof(CheckDuplicate));
            app.Notice="You just asked something similar. Send this as a separate question?";
            return;
        }
        if (UseMemory && origins.Codes.All(c=>c is 'T' or 'V' or 'D') && await Panel.AskSource(text))
        {
            if (Panel.Visible && text==draft.Trim()) Draft="";
            return;
        }
        Panel.Clear();
        Coach.Clear();
        Ideas.Clear();
        Schedules.Clear();
        var aloud = spoken;
        var waking=fromWake;
        var ranges = origins.Ranges();
        var original=origins;
        var joined=draftJoin;
        var correction = Vocabulary.Take(text);
        Meanings.Clear();
        Lexicon.Clear();
        Checkup.Clear();
        if (!Review.Support) Review.Clear();
        if (selected is null && !await CreateAsync(text)) return;
        if (selected is null || app.Locked || text != draft.Trim()) return;
        Draft = "";
        Settle();
        await AskAsync(new Turn(selected!.Id, Guid.NewGuid(), text, UseMemory, new MessageRow { Mine = false, Time = Words.Now, State = RowState.Writing }, aloud)
            { Ranges = ranges, Correction = correction, Original=original, Joined=joined,Wake=waking });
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
        if (uncertain) await app.TryAsync(async api =>
        {
            var snapshot = removalRevision;
            var rows = await api.ConversationsAsync();
            if (snapshot == removalRevision && app.Api == api && !app.Locked) Fill(rows);
        });
        if (made is null || app.Locked || selected is not null || app.Api is null) return false;
        Conversations.Insert(0, made);
        drafts.Remove(Guid.Empty);
        Set(ref selected, made, nameof(Selected), nameof(IsNew), nameof(Title));
        app.Update(p => p with { Conversation = made.Id });
        return true;
    }

    private Task AskAsync(Turn next)
    {
        turn = next;
        next.Answer.RequestId = next.Request;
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
        turn!.First = false;
        turn.Answer.RequestId = turn.Request;
        turn.Answer.State = RowState.Writing;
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
                if (turn != mine || mine.Stop.IsCancellationRequested) return;
                turnText = update.Text;
                mine.SawText|=turnText.Length>0;
                UpdateJoin();
                if (update.State == "cancel_requested") mine.Answer.State = RowState.Stopping;
                if (update.Finished)
                {
                    Finish(mine, update);
                    if (update.Reply is { Status: "completed" } complete)
                        await CompletedAsync(api, mine, complete);
                }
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
            mine.Ended.TrySetResult();
            UpdateJoin();
            if (turn == mine || turn is null)
            {
                paint.Stop();
                app.Busy = false;
            }
            Raise(nameof(CanSend));
        }
    }

    private async Task CompletedAsync(AdaApi api, Turn mine, Reply complete)
    {
        bool Current() => mine == turn && app.Api == api && !app.Locked && !mine.Stop.IsCancellationRequested &&
            app.Link == Link.Online && selected?.Id == mine.Conversation;
        if (mine.Ranges is null || !Current() || ScopeId is not Guid scope ||
            app.Mind.State?.Features.Any(f => f.Feature == "said_by") != true) return;
        try
        {
            var consent = await api.FeaturesAsync(scope, mine.Stop.Token);
            if (!Current() || !consent.Features.Any(x => x.Feature == "said_by" && x.Effective)) return;
            if (consent.Features.Any(x => x.Feature == "honest_friend" && x.Effective) && ReviewModel.NeedsSupport(mine.Question)) return;
            var origin = await api.AnnotateAsync(mine.OriginOperation, mine.Request, mine.Conversation, complete.Attempt,
                mine.Question, mine.Ranges, consent, mine.Stop.Token);
            if (Current() && mine.First && mine.Memory && mine.Correction is { } fix)
                await Vocabulary.OfferAsync(api, scope, fix, origin, mine.Stop.Token);
            bool Visible() => Current() && app.Page == Page.Chat && ExtrasVisible() && !app.Listener.On &&
                Draft.Length == 0 && mine.First && complete.Attempt == 1 && mine.Memory &&
                mine.Ranges.All(s => s.Origin is "typed" or "reviewed_voice" or "dictated");
            bool uncheckedSpeech = mine.Ranges.Any(s=>s.Origin=="dictated");
            if (!uncheckedSpeech && Visible() && mine.Question.Length <= 8000) Review.Offer(consent, mine.Request);
            async Task AdditionsAsync()
            {
                try
                {
                    var operation = Guid.NewGuid();
                    var reading = await api.ReadTurnAsync(consent,mine.Request,operation,mine.Stop.Token);
                    if (!Visible() || reading.Result == "quiet") return;
                    if (reading.Result == "challenge")
                    {
                        var id = await api.DeliveryAsync(scope,mine.Request,operation,mine.Stop.Token);
                        if (!Visible()) return;
                        Review.Challenge(mine.Request,reading.Text!);
                        if (Review.Shown) await api.DecisionActionAsync(scope,id,"rendered",consent,mine.Stop.Token);
                        return;
                    }
                    if (reading.Result == "idea")
                    {
                        await Ideas.AfterAsync(api,consent,mine.Request,Visible,mine.Stop.Token);
                        if (!Visible() || Ideas.Offered) return;
                    }
                    if (!uncheckedSpeech) await RemainingAsync(reading.Result == "unavailable");
                }
                catch(OperationCanceledException) { }
                catch(AdaException error) { if (Current() && error.Failure == Failure.SignedOut) app.Failed(error); }
            }
            async Task RemainingAsync(bool separate)
            {
                if (await Panel.CorrectPromiseAsync(api,consent,mine.Request,Visible,mine.Stop.Token))return;
                if (separate && await Meanings.AfterAsync(api, consent, mine.Request, mine.Question, Visible, mine.Stop.Token)) return;
                if (await Schedules.AfterAsync(api, consent, mine.Request, mine.Question, Visible, mine.Stop.Token)) return;
                if (await Lexicon.AskAsync(api, consent, mine.Request, mine.Question, Visible, mine.Stop.Token)) return;
                if (await Coach.AfterAsync(api, consent, mine.Conversation, mine.Request, Visible, mine.Stop.Token)) return;
                if (separate && Visible()) await Ideas.AfterAsync(api, consent, mine.Request, Visible, mine.Stop.Token);
                if (Visible() && !Ideas.Offered) await Panel.AskAfterAsync(api,consent,mine.Request,Visible,mine.Stop.Token);
                if (Visible() && !Ideas.Offered) await Panel.ConnectAfterAsync(api,consent,mine.Request,Visible,mine.Stop.Token);
                if (Visible() && !Ideas.Offered) await Panel.MentionAfterAsync(api,consent,mine.Request,Visible,mine.Stop.Token);
                if (Visible() && !Ideas.Offered) await Panel.CallbackAsync(api,consent,mine.Request,Visible,mine.Stop.Token);
            }
            if (Visible()) mine.Additions = AdditionsAsync();
        }
        catch (AdaException error)
        {
            // Provenance is optional. A lost receipt cannot invalidate a completed answer.
            if (Current() && error.Failure == Failure.SignedOut) app.Failed(error);
            else if (Current()) app.Notice = "Answer saved. Word origins couldn't be verified for learning.";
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
            if (!IsWatched())
            {
                if (ScopeId is not Guid scope || !app.Notices.Requested(mine.Request, scope, NoticeKind.Answer, mine.Conversation))
                    app.Tell("ADA answered", "Your answer is ready.", Page.Chat);
            }
            // A closed window stays silent, because others may be in the room.
            else if (!mine.Wake && (app.Preferences.ReadAloud || (mine.Spoken && app.Preferences.AnswerSpoken)) && !app.Listener.On &&
                turn == mine && mine.Conversation == selected?.Id) _ = app.Reader.ReadAsync(row);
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
        UpdateJoin();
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
        if (app.Link != Link.Online || joining || row.Joined || draftJoin!=null || turn is { Active: true }) return Task.CompletedTask;
        if (turn is not null && row == turn.Answer)
        {
            // The same identifier and words, so ADA can never answer one question twice.
            row.Text = "";
            row.State = RowState.Writing;
            turn.First = false;
            return AskAsync(turn);
        }
        if (history.FirstOrDefault(e => e.RequestId == row.RequestId && e.Role == "user")?.Content is { } old)
            Replace(DraftOrigins.From(old, 'R'));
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
        app.Listener.Drop();
        drafts.Clear();
        removalGeneration++;
        removalRevision++;
        removalSequence = 0;
        version++;
        placed = false;
        turn?.Stop.Cancel();
        turn = null;
        turnText = "";
        paint.Stop();
        app.Busy = false;
        history.Clear();
        app.Reader.Stop();
        Messages.Clear();
        Conversations.Clear();
        Spaces.Clear();
        NewSpace = null;
        Draft = "";
        Search = "";
        HasEarlier = false;
        Loading = false;
        Set(ref selected, null, nameof(Selected), nameof(IsNew), nameof(Title));
        Raise(nameof(ShowsWelcome));
    }
}
