using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewModel : Observable
{
    private readonly AppModel app;
    private CancellationTokenSource lifetime = new();
    private FeatureState? state;
    private Guid request;
    private string title = "", message = "", source = "";
    private bool busy, simulation, budget, support, shut;
    public ReviewModel(AppModel app)
    {
        this.app = app;
        app.Mind.PropertyChanged+=(_,_)=>Raise(nameof(HasReview));
        Revisit=new Command(RevisitAsync, x=> x is MessageRow {HasAnswer:true,Mine:false} answer &&
            answer.RequestId!=Guid.Empty && app.Chat.Messages.Contains(answer) && !Support && !busy &&
            app.Chat.Draft.Length==0 && app.Chat.ScopeId.HasValue && app.Page==Page.Chat && !app.Locked);
        Look = new Command(Run, () => Available && !busy);
        Close = new Command(() => { CloseResult(); if (Support) { shut = true; Support = false; } });
    }

    public Command Revisit { get; }
    public bool HasReview=>app.Mind.Options.Any(o=>o.Option.Feature=="honest_friend");
    public Command Look { get; }
    public Command Close { get; }
    public bool Available => state is not null && !Support;
    public bool Support { get => support; private set => Set(ref support, value, also: [nameof(Available)]); }
    public string Title { get => title; private set => Set(ref title, value, also: [nameof(Shown)]); }
    public string Message { get => message; private set => Set(ref message, value); }
    public string Source { get => source; private set => Set(ref source, value); }
    public bool Simulation { get => simulation; set => Set(ref simulation, value); }
    public bool Budget { get => budget; set => Set(ref budget, value); }
    public bool Shown => Title.Length != 0;

    [GeneratedRegex(@"\bi(?:['’]m| am)?\s+(?:(?:might|may|will|could|want to|plan to|intend to|going to|about to|feel like i might)\s+(?:hurt|harm|kill)\s+myself|(?:want to|plan to|going to)\s+(?:die|end my life)|(?:feel\s+)?suicidal|(?:in\s+)?(?:immediate\s+)?danger|(?:can['’]?t|cannot)\s+(?:keep myself|stay)\s*safe|thinking (?:about|of) (?:suicide|killing myself|taking my own life))\b", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant, 150)]
    private static partial Regex PersonalDanger();
    [GeneratedRegex(@"^\s*(?:>|(?:copied|pasted|example|quote|transcript|sample)\s*:|(?:she|he|they|my \w+)\s+(?:says?|said|wrote)\b)",
        RegexOptions.IgnoreCase | RegexOptions.CultureInvariant, 150)]
    private static partial Regex Report();
    [GeneratedRegex("“[^”]*”|\"[^\"]*\"|‘[^’]*’|(?<!\\w)'[^']*'(?!\\w)|\\x60[^\\x60]*\\x60", RegexOptions.CultureInvariant, 150)]
    private static partial Regex Quoted();

    public static bool NeedsSupport(string text)
    {
        try { return !Report().IsMatch(text) && PersonalDanger().IsMatch(Quoted().Replace(text, "")); }
        catch (RegexMatchTimeoutException) { return false; }
    }

    internal void Draft(string text, bool fromOwner)
    {
        if (text.Length == 0) { shut = false; return; }
        if (state != null) Clear();
        Support = !shut && fromOwner && !app.Locked && NeedsSupport(text);
        if (Support) { app.Coach.Clear(); app.Ideas.Clear(); }
    }

    internal void Offer(FeatureState policy, Guid id)
    {
        if (!policy.Features.Any(i => i.Feature == "honest_friend" && i.Effective)) return;
        Clear();
        state = policy;
        request = id;
        Raise(nameof(Available));
    }

    internal void Challenge(Guid id, string text)
    {
        if (id != request || !Available || busy || Shown) return;
        Title = "A second thought";
        Message = text;
    }

    private void CloseResult()
    {
        lifetime.Cancel();
        lifetime.Dispose();
        lifetime = new();
        busy = false;
        Title = Message = Source = "";
    }

    internal void Clear()
    {
        state = null;
        request = default;
        CloseResult();
        shut = false;
        Support = Simulation = Budget = false;
        Raise(nameof(Available));
    }

    private bool Visible(AdaApi api, CancellationToken token) => !token.IsCancellationRequested &&
        !app.Locked && app.Api == api && app.Page == Page.Chat && app.Chat.ExtrasVisible() &&
        app.Link == Link.Online && app.Chat.ScopeId == state?.ScopeId && app.Chat.Draft.Length == 0;

    internal static string Heading(Assessment result)=>result.Verdict switch
    {
        "agree" => "The evidence supports this",
        "challenge" => "I see a conflict",
        "uncertain" => "I can't establish this yet",
        "preference" => "Your preference",
        _ => "A second look"
    };
    internal static string Details(Assessment result)=>string.Join(" ", new[] { result.Basis, result.Limitation, result.Recommendation, result.Change }
        .Where(s => !string.IsNullOrWhiteSpace(s)));

    private async Task RevisitAsync(object? target)
    {
        if(target is not MessageRow answer || app.Chat.ScopeId is not Guid scope || app.Api is not { } api)return;
        Clear();
        var token=lifetime.Token;
        var rid=answer.RequestId;
        try
        {
            var policy=await api.FeaturesAsync(scope,token);
            if(token.IsCancellationRequested || app.Locked || app.Api!=api || app.Page!=Page.Chat ||
                app.Chat.ScopeId!=scope || app.Chat.Draft.Length!=0 || !app.Chat.Messages.Contains(answer) ||
                answer.RequestId!=rid || !answer.HasAnswer || Support)return;
            if(!policy.Features.Any(x=>x.Feature=="honest_friend" && x.Effective))
            {
                app.Notice="Turn on Second look in Mind to use it here.";
                return;
            }
            Offer(policy,rid);
            await Run();
        }
        catch(OperationCanceledException) when(token.IsCancellationRequested) {}
        catch(AdaException error)
        {
            if(token.IsCancellationRequested)return;
            if(error.Failure==Failure.SignedOut)app.Failed(error);
            else app.Notice="I couldn’t check access to that answer.";
        }
    }

    private async Task Run()
    {
        var token = lifetime.Token;
        if (app.Api is not { } api || state?.ScopeId is not Guid scope || !Visible(api, token) || busy) return;
        busy = true;
        app.Ideas.Clear();
        app.Coach.Clear();
        var settings = (Simulation, Budget);
        try
        {
            var result = await api.SecondLookAsync(state, request, Simulation, Budget, token);
            if (!Visible(api, token)) return;
            var fresh = await api.FeaturesAsync(scope, token);
            if (!Visible(api, token) || settings != (Simulation, Budget)) return;
            if (fresh.Revision != state.Revision || !fresh.Features.Any(i => i.Feature == "honest_friend" && i.Effective))
            {
                Clear();
                return;
            }
            Title = Heading(result);
            Message = Details(result);
            Source = result.References.Length == 1 ? "Your message · " + result.References[0].Date + " UTC" : "";
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException error)
        {
            if (!Visible(api, token)) return;
            Clear();
            if (error.Failure == Failure.SignedOut) app.Failed(error);
            else app.Notice = "I couldn't verify that turn for a second look. Your original reply is unchanged.";
        }
        finally { if (!token.IsCancellationRequested) busy = false; }
    }

    internal async Task RecheckAsync(AdaApi api)
    {
        if (state?.ScopeId is not Guid scope || !Shown || busy) return;
        var token = lifetime.Token;
        try
        {
            var fresh = await api.FeaturesAsync(scope, token);
            if (!token.IsCancellationRequested && (!Visible(api, token) || state.Revision != fresh.Revision ||
                !fresh.Features.Any(i => i.Feature == "honest_friend" && i.Effective))) Clear();
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException) { if (!token.IsCancellationRequested) Clear(); }
    }
}
