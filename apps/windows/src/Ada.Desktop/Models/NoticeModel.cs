using System.Windows.Threading;
using Ada.Client;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

public enum NoticeKind { Optional, Problem, Answer, Due }

public sealed record Card(Guid Key, Guid Scope, NoticeKind Kind, long At, Guid? Target = null)
{
    public bool Requested => Kind is NoticeKind.Due or NoticeKind.Answer;
    public string Label => Kind switch
    {
        NoticeKind.Due => "You have a reminder waiting.",
        NoticeKind.Answer => "Your answer is ready.",
        _ => "Something needs your attention in ADA."
    };
}

public readonly record struct Attention(long Uptime, bool Known, bool Free, bool Focus, bool Listening, bool Speaking, bool Locked)
{
    public bool Allowed => Uptime >= 60000 && Known && Free && !Focus && !Listening && !Speaking && !Locked;
}

/// <summary>Monotonic time, no notice bodies in the queue or in OS activation data.</summary>
public sealed class NoticeQueue
{
    private readonly List<Card> waiting = [];
    private readonly Dictionary<Guid, long> seen = [], overflow = [];
    private readonly Queue<long> recent = new();
    private Card? active;
    public int Pending => Math.Min(3, waiting.Count);
    public int Overflow => overflow.Count + Math.Max(0, waiting.Count - 3);
    public bool HasItems => active != null || waiting.Count != 0 || overflow.Count != 0;

    private void Prune(long now)
    {
        waiting.RemoveAll(c => c.At + 60000 <= now);
        if (active?.At + 60000 <= now) active = null;
        foreach (var dict in new[] { seen, overflow })
            foreach (var key in dict.Where(e => e.Value <= now).Select(e => e.Key).ToArray()) dict.Remove(key);
        while (recent.TryPeek(out var at) && at + 3600000 <= now) recent.Dequeue();
    }

    public bool Add(Card item, long now)
    {
        Prune(now);
        if (item.At > now || item.At + 60000 <= now || seen.ContainsKey(item.Key)) return false;
        seen[item.Key] = now + (item.Kind == NoticeKind.Problem ? 86400000 : 120000);
        waiting.Add(item);
        waiting.Sort((left, right) => right.Kind.CompareTo(left.Kind));
        var count = active == null ? 4 : 3;
        if (waiting.Count > count)
        {
            var tail = waiting[^1];
            overflow[tail.Key] = tail.At + 60000;
            waiting.RemoveAt(waiting.Count - 1);
        }
        return true;
    }

    public Card? Present(long now, bool canInterrupt)
    {
        Prune(now);
        if (active is { Requested: false } && !canInterrupt) active = null;
        if (active != null) return active;
        if (waiting.Count == 0) return null;
        var next = waiting[0];
        if (!next.Requested)
        {
            if (!canInterrupt || recent.Count >= 6) return null;
            recent.Enqueue(now);
        }
        waiting.RemoveAt(0);
        return active = next;
    }

    public void Resolve(Guid key)
    {
        if (active?.Key == key) active = null;
        waiting.RemoveAll(i => i.Key == key);
        overflow.Remove(key);
    }

    public void Clear()
    {
        active = null;
        waiting.Clear();
        seen.Clear();
        overflow.Clear();
        recent.Clear();
    }
}

public sealed class NoticeModel : Observable
{
    private readonly AppModel app;
    private readonly NoticeQueue queue = new();
    private readonly DispatcherTimer timer;
    private readonly long started = Environment.TickCount64;
    private CancellationTokenSource life = new();
    private Card? current;
    private long validUntil;
    private Guid? allowedSpace;
    private bool focused = true;
    private readonly HashSet<Guid> due = [];
    internal IScreenState? Screen { get; set; }
    internal event Action<Card, Func<Task<bool>>>? Toast;

    internal NoticeModel(AppModel app)
    {
        this.app = app;
        Open = new Command(async () => { if (current is { } item) await ActivateAsync(item, life.Token); });
        Dismiss = new Command(() => { if (current is { } item) Resolve(item.Key); });
        timer = new DispatcherTimer(TimeSpan.FromSeconds(1), DispatcherPriority.Background,
            (_, _) => Refresh(), Dispatcher.CurrentDispatcher);
        timer.Stop();
        app.PropertyChanged += (_, args) =>
        {
            if (args.PropertyName == nameof(app.HasNotice)) Raise(nameof(Visible));
            if (args.PropertyName is nameof(app.Locked) or nameof(app.Link) or nameof(app.Preferences) &&
                (app.Locked || app.Link != Link.Online || !app.Preferences.Notify)) Clear();
        };
    }

    public bool Visible => current != null && !app.HasNotice && !app.Locked;
    public string Label => current?.Label ?? "";
    public string More => queue.Pending + queue.Overflow > 0 ? $" · {queue.Pending + queue.Overflow} more" : "";
    public Command Open { get; }
    public Command Dismiss { get; }
    internal bool CanInvite(Guid scope)=>Enabled(scope) && !queue.HasItems && scope==allowedSpace &&
        (app.Fixture==null?Allowed(Environment.TickCount64):!focused && Screen?.Accepting()==true);

    private bool Enabled(Guid scope) => app.Preferences.Notify && app.Mind.Enabled("quiet_notices", scope);
    private bool Allowed(long now)
    {
        var free = Screen?.Accepting();
        return new Attention(now - started, free.HasValue && now < validUntil, free == true,
            focused, app.Listener.On, app.Reader.Playing, app.Locked).Allowed;
    }

    internal async Task ObserveAsync(AdaApi api)
    {
        validUntil = 0;
        allowedSpace = null;
        if (app.Mind.State?.ScopeId is not Guid scope || !Enabled(scope) || !api.Session.Capabilities.HasModes) return;
        var token = life.Token;
        var before = Environment.TickCount64;
        try
        {
            var status = await api.ModeAsync(scope, token);
            if (token.IsCancellationRequested || api != app.Api || !Enabled(scope)) return;
            focused = status.FocusUntil > 0 || status.Paused || !status.Enabled || !status.Notices ||
                status.Effective is not ("home" or "work") || app.Mind.State?.PauseChoices != false;
            validUntil = before + 15000;
            allowedSpace = scope;
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException) { /* No current authority for optional presentation. */ }
        Refresh();
    }

    // The server must already have authorized the delivery. This final check may only withhold it.
    internal bool Authorized(Guid id, Guid scope, NoticeKind kind)
    {
        var now = Environment.TickCount64;
        if (kind is not (NoticeKind.Problem or NoticeKind.Optional) || !Enabled(scope) ||
            scope != allowedSpace || !Allowed(now)) return false;
        return Enqueue(new Card(id, scope, kind, now));
    }

    internal bool Requested(Guid id, Guid scope, NoticeKind kind, Guid? conversation = null)
    {
        if (!Enabled(scope) || kind is not (NoticeKind.Due or NoticeKind.Answer)) return false;
        var card = new Card(id, scope, kind, Environment.TickCount64, conversation);
        if (kind == NoticeKind.Due) due.Add(id);
        if (Enqueue(card) && (kind == NoticeKind.Due || Screen?.Accepting() == true))
        {
            var token = life.Token;
            Toast?.Invoke(card, () => ActivateAsync(card, token));
        }
        return true;
    }

    private bool Enqueue(Card item)
    {
        if (!queue.Add(item, Environment.TickCount64)) return false;
        Refresh();
        return true;
    }

    internal void Reconcile(IEnumerable<Guid> waiting)
    {
        foreach (var id in due.Except(waiting).ToArray()) { due.Remove(id); Resolve(id); }
    }

    internal void Resolve(Guid key)
    {
        queue.Resolve(key);
        Refresh();
    }

    internal async Task<bool> ActivateAsync(Card item, CancellationToken token)
    {
        if (token.IsCancellationRequested || app.Api is not { } api || !Enabled(item.Scope)) return false;
        bool Valid() => !token.IsCancellationRequested && app.Api == api && Enabled(item.Scope) && !app.Locked;
        try
        {
            var state = await api.FeaturesAsync(item.Scope, token);
            if (!Valid() || state.Revision != app.Mind.State?.Revision ||
                !state.Features.Any(i => i.Feature == "quiet_notices" && i.Effective)) return false;
            if (item.Kind == NoticeKind.Due)
            {
                var inbox = await api.RemindersAsync(token);
                if (!Valid() || !inbox.Any(r => r.ScopeId == item.Scope && r.Id == item.Key && TodayModel.IsWaiting(r))) return false;
                app.Page = Page.Today;
            }
            else if (item.Kind == NoticeKind.Answer && item.Target is Guid id)
            {
                if (item.At + 60000 <= Environment.TickCount64) return false;
                var messages = await api.HistoryAsync(id, token);
                if (!Valid() || !messages.Any(m => m.RequestId == item.Key && m.Role == "assistant") ||
                    app.Chat.Conversations.FirstOrDefault(c => c.Id == id && c.ScopeId == item.Scope) is not { } row) return false;
                app.Page = Page.Chat;
                app.Chat.Selected = row;
            }
            else if (item.At + 60000 > Environment.TickCount64 && Allowed(Environment.TickCount64)) app.Page = Page.Today;
            else return false;
            return true;
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { return false; }
        catch (AdaException) { return false; }
        finally { if (!token.IsCancellationRequested) Resolve(item.Key); }
    }

    private void Refresh()
    {
        long now = Environment.TickCount64;
        current = queue.Present(now, queue.HasItems && Allowed(now));
        if (current is { } item && !Enabled(item.Scope)) { Clear(); return; }
        if (queue.HasItems) timer.Start(); else timer.Stop();
        Notify();
    }

    private void Notify()
    {
        Raise(nameof(Label));
        Raise(nameof(Visible));
        Raise(nameof(More));
    }

    internal void Clear()
    {
        timer.Stop();
        life.Cancel();
        life.Dispose();
        life = new();
        due.Clear();
        queue.Clear();
        current = null;
        validUntil = 0;
        allowedSpace = null;
        Notify();
    }
}
