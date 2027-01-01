using System.Text;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class VocabularyModel : Observable
{
    private readonly AppModel app;
    private CancellationTokenSource lifetime = new();
    private string baseline = "";
    private int prefix;
    private WordList? shown;
    private Correction? pending, reviewed;
    private string approvedText = "";
    private Guid operation;
    private bool saving;
    public VocabularyModel(AppModel app)
    {
        this.app = app;
        Revert = new Command(p => { if (p is SpellingMark mark) Undo(mark); return Task.CompletedTask; });
        Decide = new Command(p => ChangeAsync((string)p!, null), p => !saving && pending != null && p is "accept" or "reject");
        Dismiss = new Command(Clear);
        Load = new Command(LoadAsync);
        Remove = new Command(p => p is Spelling row && Rows.Contains(row) ? ChangeAsync("remove", row.Id) : Task.CompletedTask, _ => !saving);
        app.Mind.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName != nameof(MindModel.Options)) return;
            if (shown != null && (!Enabled(shown.ScopeId) || shown.Revision != app.Mind.State?.Revision)) Clear();
            Raise(nameof(Available));
        };
    }
    public Command Revert { get; }
    public Command Decide { get; }
    public Command Dismiss { get; }
    public Command Remove { get; }
    public Command Load { get; }
    public bool Available => app.Mind.Options.Any(o => o.Option.Feature == "word_fixes");
    public string Offer => pending == null ? "" : $"Use “{pending.Intended}” when I hear “{pending.Heard}”" +
        (pending.Context.Length > 0 ? $" next to “{pending.Context}”" : "") + " in this space?";
    public bool Offered => pending != null;
    public Spelling[] Rows { get; private set; } = [];
    public SpellingMark[] Marks { get; private set; } = [];
    public bool Marked => Marks.Length != 0;
    public bool Listed => shown != null && app.Page == Page.Memory;
    private bool Enabled(Guid? sid) => app.Mind.Enabled("word_fixes", sid) && app.Mind.Enabled("said_by", sid);
    private void Refresh()
    {
        Raise(nameof(Offer));
        Raise(nameof(Offered));
        Raise(nameof(Marks));
        Raise(nameof(Marked));
        Raise(nameof(Rows));
        Raise(nameof(Listed));
    }

    internal void Clear()
    {
        var old = lifetime;
        lifetime = new();
        old.Cancel();
        old.Dispose();
        saving = false;
        shown = null;
        baseline = approvedText = "";
        reviewed = pending = null;
        Rows = [];
        Marks = [];
        Refresh();
    }

    internal void Edited()
    {
        reviewed = null;
        approvedText = "";
        if (Marked) { Marks = []; Refresh(); }
        if (Offered) Clear();
    }

    private async Task LoadAsync()
    {
        app.Meanings.Clear();
        app.Lexicon.Clear();
        app.Panel.Clear();
        Clear();
        if (app.Memory.Space?.Id is not Guid sid || !Enabled(sid))
        {
            app.Notice = "Select a single memory space and enable its word repairs in Mind.";
            return;
        }
        var ct = lifetime.Token;
        await app.TryAsync(async api =>
        {
            var list = await api.WordsAsync(sid, ct);
            if (ct.IsCancellationRequested || !Enabled(sid) || app.Memory.Space?.Id != sid || app.Page != Page.Memory) return;
            shown = list;
            Rows = list.Items;
            Refresh();
        });
    }

    internal async Task FinalAsync(string before, string words, CancellationToken stop)
    {
        Clear();
        if (app.Api is not { } api || (app.Chat.ScopeId ?? app.Chat.NewSpace?.Id) is not Guid sid ||
            !Enabled(sid) || string.IsNullOrWhiteSpace(words)) return;
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token, stop);
        timeout.CancelAfter(TimeSpan.FromSeconds(2));
        try
        {
            var list = await api.WordsAsync(sid, timeout.Token);
            var spoken = list.Items.AsEnumerable();
            if (app.Mind.Enabled("dictionary",sid))
            {
                var book = await api.TermsAsync(sid,timeout.Token);
                if (list.Revision!=book.Revision || timeout.IsCancellationRequested) return;
                var entries = book.Items.Where(x=>x.Manual && x.Active && x.Heard.Length>0).ToArray();
                var local = entries.Where(x=>!x.Shared).Select(x=>WordRepair.Key(x.Heard)).ToHashSet();
                spoken = spoken.Concat(entries.Where(x=>!x.Shared || !local.Contains(WordRepair.Key(x.Heard)))
                    .Select(x=>new Spelling(x.Id,x.Heard,x.Term,x.Context,true,x.Id)));
            }
            if (timeout.IsCancellationRequested || !Enabled(sid) || list.Revision != app.Mind.State?.Revision ||
                (app.Chat.ScopeId ?? app.Chat.NewSpace?.Id) != sid || app.Chat.Draft != before + words) return;
            var adjusted = new Spellings(spoken).Apply(words);
            if (before.Length + adjusted.Text.Length > AdaApi.MaxMessage) return;
            shown = list;
            prefix = before.Length;
            baseline = before + adjusted.Text;
            Marks = adjusted.Marks.Select(m => m with { Start = prefix + m.Start, End = prefix + m.End,
                RawStart = prefix + m.RawStart, RawEnd = prefix + m.RawEnd }).ToArray();
            app.Chat.Hear(baseline,before.TrimEnd().Length, Marks);
            Refresh();
        }
        catch (OperationCanceledException) { }
        catch (AdaException e) { if (!timeout.IsCancellationRequested && e.Failure == Failure.SignedOut) app.Failed(e); }
    }

    private void Undo(SpellingMark mark)
    {
        if (app.Listener.On || !Marks.Contains(mark) || app.Chat.Draft != baseline || app.Locked) return;
        if (mark.Unsure) { app.Notice = "Check this name before using it as evidence. Type the correct spelling."; return; }
        var text = baseline[..mark.Start] + mark.Heard + baseline[mark.End..];
        int shift = mark.Heard.Length - (mark.End-mark.Start);
        Marks = Marks.Where(m => m != mark).Select(m => m.Start > mark.Start ?
            m with { Start = m.Start + shift, End = m.End + shift } : m).ToArray();
        baseline = text;
        app.Chat.Hear(text, prefix, Marks);
        Refresh();
    }

    internal DraftOrigins Review(DraftOrigins draft)
    {
        string codes = draft.Codes.Replace('D','V');
        if (shown != null && Enabled(shown.ScopeId) && baseline.Length > prefix &&
            draft.Text.Length > prefix && baseline[..prefix] == draft.Text[..prefix] &&
            draft.Codes[prefix..].All(c => c is 'D' or 'T') &&
            WordRepair.Align(baseline[prefix..],draft.Text[prefix..]) is { } proposal)
        {
            int pos = prefix + proposal.Start;
            int end = pos + proposal.Intended.Length;
            if (!draft.Codes[prefix..pos].Contains('T') && !draft.Codes[end..].Contains('T'))
            {
                // An edited dictated name remains part of reviewed voice. No pasted material is upgraded.
                codes = codes[..pos] + new string('V',end-pos) + codes[end..];
                var start = draft.Text[..pos].TrimStart().EnumerateRunes().Count();
                reviewed = proposal with { Start = start };
                approvedText = draft.Text.Trim();
            }
        }
        return draft with { Codes = codes };
    }

    internal Correction? Take(string text)
    {
        var result = text == approvedText ? reviewed : null;
        Clear();
        return result;
    }

    internal async Task OfferAsync(AdaApi api, Guid scope, Correction fix, Origins origin, CancellationToken turn)
    {
        if (!Enabled(scope) || app.Page != Page.Chat || !app.Chat.ExtrasVisible()) return;
        using var link = CancellationTokenSource.CreateLinkedTokenSource(lifetime.Token, turn);
        var list = await api.WordsAsync(scope, link.Token);
        if (link.IsCancellationRequested || !Enabled(scope) || list.Revision != app.Mind.State?.Revision ||
            app.Chat.ScopeId != scope || !app.Chat.ExtrasVisible() || app.Chat.Draft.Length != 0 ||
            list.Items.Any(r => WordRepair.Key(r.Heard) == WordRepair.Key(fix.Heard) &&
                WordRepair.Key(r.Context) == WordRepair.Key(fix.Context) &&
                (r.Active || r.Intended == fix.Intended))) return;
        pending = fix with { SourceId = origin.SourceVersionId };
        shown = list;
        operation = Guid.NewGuid();
        Refresh();
    }

    internal async Task RecheckAsync(AdaApi api)
    {
        if (shown is not { } list || saving) return;
        var token = lifetime.Token;
        try
        {
            var latest = await api.WordsAsync(list.ScopeId,token);
            if (!token.IsCancellationRequested && !saving && shown == list &&
                (latest.Collection != list.Collection || latest.Revision != list.Revision)) Clear();
        }
        catch (OperationCanceledException) { }
        catch (AdaException) { if (!token.IsCancellationRequested) Clear(); }
    }

    private async Task ChangeAsync(string action, Guid? id)
    {
        if (shown is not { } list || !Enabled(list.ScopeId) || saving) return;
        var ct = lifetime.Token;
        saving = true;
        try
        {
            bool ok = await app.TryAsync(api => api.ChangeWordAsync(list, action, id == null ? operation : Guid.NewGuid(), pending, id, ct));
            if (ct.IsCancellationRequested || !ok) return;
            Clear();
            app.Notice = action switch
            {
                "accept" => "Saved for new speech in this space.",
                "reject" => "I’ll skip that correction.",
                _ => "Removed the word rule."
            };
            if (id != null) await LoadAsync();
        }
        finally { if (!ct.IsCancellationRequested) saving = false; }
    }
}
