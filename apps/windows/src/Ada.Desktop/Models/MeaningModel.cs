using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed class MeaningModel : Observable
{
    private readonly AppModel app;
    private MeaningList? list;
    private bool busy;
    private string note = "";
    private Meaning? item;
    private Preference? current;
    private ExpressionValues? desired;
    private CancellationTokenSource life = new();

    public MeaningModel(AppModel app)
    {
        this.app = app;
        Close = new Command(Clear);
        Choose = new Command(p => { if (p is Meaning value) Selected = value; return Task.CompletedTask; }, p => !Busy && p is Meaning);
        Load = new Command(LoadAsync);
        Act = new Command(p => Apply((string)p!), p => p is string && !Busy);
        RetryAnswer = new Command(Draft, () => item != null && app.Page == Page.Chat && app.Chat.Draft.Length == 0 && !app.Busy);
        app.Mind.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName != nameof(MindModel.Options)) return;
            Raise(nameof(Available));
            if (list != null && !Eligible(list)) Clear();
        };
    }

    public Command Close { get; }
    public Command Load { get; }
    public Command Act { get; }
    public Command RetryAnswer { get; }
    public bool Busy { get => busy; private set => Set(ref busy,value); }
    public bool Available => app.Mind.Options.Any(o => o.Option.Feature == "corrections");
    public bool Visible => list != null;
    public bool Library => Visible && app.Page == Page.Memory;
    public bool ReviewingStyle => current != null;
    public bool HasRule => item != null;
    public bool InChat => item != null && app.Page == Page.Chat;
    public bool CanDecline => item?.Proposed == true;
    public string Note { get => note; private set => Set(ref note,value); }
    public Meaning[] Items => list?.Items ?? [];
    public Command Choose { get; }
    public Meaning? Selected
    {
        get => item;
        set { if (value != null && Items.Contains(value) && Set(ref item,value)) Update(); }
    }
    private void Update()
    {
        foreach (string name in new[] { nameof(Items), nameof(Selected), nameof(Visible), nameof(Library),
            nameof(HasRule), nameof(InChat), nameof(CanDecline), nameof(ReviewingStyle) }) Raise(name);
    }
    private bool Eligible(MeaningList book) => app.Mind.Enabled("corrections",book.ScopeId) &&
        app.Mind.State?.Revision == book.Revision;
    public void Clear()
    {
        var old = life;
        life = new();
        old.Cancel();
        old.Dispose();
        list = null;
        item = null;
        current = null;
        desired = null;
        Busy = false;
        Note = "";
        Update();
    }

    public static string? StyleChoice(string words)
    {
        var match = Regex.Match(words.Trim(),
            @"^(?:please,? )?(?:(?:can|could|would) you )?(?:be |keep (?:it|your (?:answers|replies)) |make (?:your )?(?:answers|replies) )(?:a (?:bit|little) |more )?(brief|concise|shorter|detailed|formal|casual)(?: in this chat)?[.!?]?$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        return !match.Success ? null : match.Groups[1].Value.ToLowerInvariant() switch
        {
            "brief" or "shorter" => "concise",
            var value => value
        };
    }

    internal async Task<bool> AfterAsync(AdaApi api, FeatureState state, Guid request, string words, Func<bool> visible, CancellationToken turn)
    {
        if (state.ScopeId is not Guid sid || !state.Features.Any(f => f.Feature == "corrections" && f.Effective) ||
            !visible() || app.Chat.Selected?.Id is not Guid chat) return false;
        var style = StyleChoice(words);
        if (style == null && !Regex.IsMatch(words, @"\b(when I say|by|means|stands for|to mean|refers to|I meant)\b",
            RegexOptions.CultureInvariant | RegexOptions.IgnoreCase)) return false;
        using var budget = CancellationTokenSource.CreateLinkedTokenSource(life.Token,turn);
        budget.CancelAfter(TimeSpan.FromSeconds(10));
        var ct = budget.Token;
        try
        {
            var before = await api.MeaningsAsync(sid,ct);
            if (ct.IsCancellationRequested || !Eligible(before) || !visible()) return true;
            if (style != null)
            {
                var pref = await api.StyleAsync(chat,ct);
                if (ct.IsCancellationRequested || !visible()) return true;
                current = pref;
                list = before;
                desired = style is "formal" or "casual" ? pref.Values with { Formality = style } : pref.Values with { Verbosity = style };
                Note = $"Set {style} replies for this conversation? All other preferences stay unchanged.";
                Update();
                return true;
            }
            var op = Guid.NewGuid();
            var after = await api.MeaningsAsync(sid,ct,before,op,"extract",request);
            if (after.CandidateId == null) return false;
            if (ct.IsCancellationRequested || !visible() || !Eligible(after)) return true;
            var decision = await api.DeliveryAsync(sid,request,op,ct);
            if (ct.IsCancellationRequested || !visible() || decision != after.DecisionId) return true;
            list = after;
            item = list.Items.Single(r => r.Id == list.CandidateId);
            Note = item.Proposed ? "Keep this meaning in this space?" : "Saved under your automatic definitions preference.";
            Update();
            await System.Windows.Threading.Dispatcher.Yield(System.Windows.Threading.DispatcherPriority.ContextIdle);
            if (ct.IsCancellationRequested || !visible()) { if (!ct.IsCancellationRequested) Clear(); return true; }
            await api.DecisionActionAsync(sid,decision,"rendered",state,ct);
            return true;
        }
        catch (OperationCanceledException) { return true; }
        catch (AdaException error)
        {
            if (!ct.IsCancellationRequested && visible())
            {
                Clear();
                if (error.Failure == Failure.SignedOut) app.Failed(error);
                else app.Notice = "Couldn’t verify the correction. Check meanings in Memory.";
            }
            return true;
        }
    }

    private void Draft()
    {
        if (list == null || !Eligible(list) || item == null || app.Chat.ScopeId != list.ScopeId ||
            app.Chat.Draft.Length != 0 || app.Locked) return;
        app.Chat.InsertSuggestion($"Please revisit that answer using “{item.Term}” to mean “{item.MeaningText}”.");
        Clear();
    }

    private async Task LoadAsync()
    {
        Clear();
        app.Vocabulary.Clear();
        app.Lexicon.Clear();
        app.Panel.Clear();
        if (app.Memory.Space?.Id is not Guid sid || !app.Mind.Enabled("corrections",sid))
        {
            app.Notice = "Choose one space and enable corrections there in Mind.";
            return;
        }
        var ct = life.Token;
        await app.TryAsync(async api =>
        {
            var data = await api.MeaningsAsync(sid,ct);
            if (ct.IsCancellationRequested || app.Page != Page.Memory || !Eligible(data) || app.Memory.Space?.Id != sid) return;
            list = data;
            item = data.Items.FirstOrDefault();
            Note = item == null ? "No definitions in this space." : "Only active meanings can guide new answers.";
            Update();
        });
    }

    private async Task Apply(string action)
    {
        if (Busy || list is not { } before || !Eligible(before)) return;
        var ct = life.Token;
        var chosen = item;
        Busy = true;
        try
        {
            await app.TryAsync(async api =>
            {
                if (current != null && desired != null && action == "style" && current.TargetId == app.Chat.Selected?.Id)
                {
                    var fresh = await api.FeaturesAsync(before.ScopeId,ct);
                    if (fresh.Revision != before.Revision || !fresh.Features.Any(x => x.Feature == "corrections" && x.Effective))
                        throw new AdaException(Failure.Changed);
                    await api.StyleAsync(current.TargetId,ct,current,desired);
                    if (!ct.IsCancellationRequested) { Clear(); app.Notice = "Reply preference saved for this chat."; }
                    return;
                }
                if (chosen == null) return;
                var after = await api.MeaningsAsync(before.ScopeId,ct,before,Guid.NewGuid(),action,id:chosen.Id,
                    feedback:action == "retract" ? chosen.Latest : null);
                if (ct.IsCancellationRequested || !Eligible(after)) return;
                if (app.Page == Page.Chat && action is "remove" or "decline") { Clear(); return; }
                list = after;
                item = after.Items.FirstOrDefault(x => x.Id == chosen.Id) ?? after.Items.FirstOrDefault();
                Note = action switch
                {
                    "approve" => "Approved for future replies in this space. Check optional context in Mind.",
                    "remove" => "Removed from future answers. Original messages stay unchanged.",
                    "pause" => "Paused in this space.",
                    "retract" => "Feedback removed and totals checked again.",
                    _ => "Review saved."
                };
                Update();
            }, error =>
            {
                if (ct.IsCancellationRequested) return;
                if (error.Code == "term_conflict")
                    Note = "Conflicting definitions. Review the existing term in Memory before enabling this one.";
                else { Clear(); app.Notice = error.Friendly; }
            });
        }
        finally { if (!ct.IsCancellationRequested) Busy = false; }
    }

    internal async Task RecheckAsync(AdaApi api)
    {
        if (list == null || Busy) return;
        var visible = list;
        var ct = life.Token;
        try
        {
            var after = await api.MeaningsAsync(visible.ScopeId,ct);
            if (!ct.IsCancellationRequested && !Busy && list == visible &&
                (!Eligible(after) || after.Collection != visible.Collection)) Clear();
        }
        catch (OperationCanceledException) { }
        catch (AdaException) { if (!ct.IsCancellationRequested) Clear(); }
    }
}
