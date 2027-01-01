using Ada.Client;

namespace Ada.Desktop.Models;

public sealed class IdeaModel : Observable
{
    private readonly AppModel app;
    private CancellationTokenSource lifetime = new();
    private Guid request;
    private Guid? pending;
    private FeatureState? state;
    private IdeaResult? idea;
    private bool busy;
    private string why = "";
    public IdeaModel(AppModel app)
    {
        this.app = app;
        Apply = new Command(p => ActAsync((string)p!), p => p is string && Offered && !busy);
    }

    public Command Apply { get; }
    public string Line => idea?.Text ?? "";
    public string Why { get => why; private set => Set(ref why, value); }
    public bool Offered => idea?.Text != null;

    private void Show(IdeaResult? current)
    {
        Why = "";
        idea = current;
        Raise(nameof(Line));
        Raise(nameof(Offered));
    }

    internal void Clear()
    {
        var previous = lifetime;
        lifetime = new();
        previous.Cancel();
        previous.Dispose();
        state = null;
        pending = null;
        busy = false;
        request = default;
        Show(null);
    }

    private bool Ready(AdaApi api, CancellationToken token) => !token.IsCancellationRequested &&
        api == app.Api && !app.Locked && app.Link == Link.Online && app.Page == Page.Chat &&
        app.Chat.ExtrasVisible() && !app.Listener.On && !app.Coach.Offered && app.Chat.Draft.Length == 0;

    internal async Task AfterAsync(AdaApi api, FeatureState consent, Guid id, Func<bool> visible, CancellationToken turn)
    {
        if (!consent.Features.Any(f => f.Feature == "ideas" && f.Effective) || consent.ScopeId is not Guid scope) return;
        using var budget = CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token, turn);
        budget.CancelAfter(TimeSpan.FromSeconds(6));
        var token = budget.Token;
        bool Current() => Ready(api, token) && visible();
        if (!Current()) return;
        try
        {
            var first = await api.IdeaAsync(consent, id, "think", null, Guid.NewGuid(), token);
            if (!Current() || first.OfferId == null) return;
            var op = Guid.NewGuid();
            var card = await api.IdeaAsync(consent, id, "show", first.OfferId, op, token);
            if (card.Text == null || !Current()) return;
            var key = await api.DeliveryAsync(scope, id, op, token);
            if (!Current()) return;
            state = consent;
            request = id;
            pending = key;
            Show(card);
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException e) { if (Current() && e.Failure == Failure.SignedOut) app.Failed(e); }
    }

    internal async Task RenderedAsync()
    {
        var token = lifetime.Token;
        if (app.Api is not { } api || !Ready(api, token) || !Offered ||
            pending is not Guid key || state?.ScopeId is not Guid scope) return;
        pending = null;
        try { await api.DecisionActionAsync(scope, key, "rendered", state, token); }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException) { if (!token.IsCancellationRequested) Clear(); }
    }

    private async Task ActAsync(string action)
    {
        var token = lifetime.Token;
        if (app.Api is not { } api || !Ready(api, token) || idea is not { } card || state is null || busy) return;
        if (action == "why") { Why = Why == "" ? card.Why ?? "" : ""; return; }
        busy = true;
        try
        {
            var reply = await api.IdeaAsync(state, request, action, card.OfferId, Guid.NewGuid(), token);
            if (!Ready(api, token)) return;
            if (action == "another")
            {
                if (reply.Text != null) Show(reply);
                else Why = "I have no different idea to add.";
                return;
            }
            Clear();
            if (reply.Kept) app.Notice = "Idea kept for this space.";
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException e)
        {
            if (!token.IsCancellationRequested)
            {
                Clear();
                if (e.Failure == Failure.SignedOut) app.Failed(e);
                else app.Notice = "Couldn’t confirm your choice. Check Mind before trying again.";
            }
        }
        finally { if (!token.IsCancellationRequested) busy = false; }
    }

    internal async Task RecheckAsync(AdaApi api)
    {
        if (state?.ScopeId is not Guid scope || !Offered) return;
        var token = lifetime.Token;
        try
        {
            var latest = await api.FeaturesAsync(scope, token);
            if (!token.IsCancellationRequested && (!Ready(api, token) || latest.Revision != state.Revision ||
                idea?.ExpiresAt <= DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() ||
                !latest.Features.Any(f => f.Feature == "ideas" && f.Effective))) Clear();
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException) { if (!token.IsCancellationRequested) Clear(); }
    }
}
