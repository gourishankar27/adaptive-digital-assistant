using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Globalization;
using System.Windows.Data;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record MemoryRow(string Subject, string Predicate, string Value, string Kind, string Detail, string Quote, Evidence? Source = null, Guid? Id=null, Guid? ScopeId=null)
{
    // Keep short statements intact even when the stored value is a single word.
    public string Sentence=>Quote.Length is >0 and <=320 && Quote.Contains(Value,StringComparison.OrdinalIgnoreCase) ? Quote : Value;
}
public sealed record SuggestionRow(Proposal Item, string Subject, string Predicate, string Value, string Kind, string Conflict)
{
    public bool CanAccept => Conflict.Length == 0;
    public bool HasConflict => !CanAccept;
}

/// <summary>What ADA remembers, and what it would like to remember. Nothing is saved without approval.</summary>
public sealed class MemoryModel : SpacePage
{
    private string search = "";
    private Guid? focusSuggestion;
    internal void FocusSuggestion(Guid target, Guid scope)
    {
        focusSuggestion = target;
        Space = Spaces.FirstOrDefault(s => s.Id == scope) ?? new Space(scope, "");
    }

    public MemoryModel(AppModel app) : base(app)
    {
        Visible = CollectionViewSource.GetDefaultView(Facts);
        Visible.Filter = item => search.Length == 0 || item is MemoryRow row &&
            $"{row.Subject} {row.Predicate} {row.Value}".Contains(search, StringComparison.CurrentCultureIgnoreCase);
        Accept = new Command(row => row is SuggestionRow s ? ReviewAsync(s, true) : Task.CompletedTask, row => row is SuggestionRow { CanAccept: true });
        Reject = new Command(row => row is SuggestionRow s ? ReviewAsync(s, false) : Task.CompletedTask);
        Inspect = new Command(InspectAsync, p => p is MemoryRow row && Facts.Contains(row) && !Loading && !App.Locked);
        DismissSource = new Command(ClearOrigin);
    }

    public ObservableCollection<MemoryRow> Facts { get; } = [];
    public ObservableCollection<SuggestionRow> Suggestions { get; } = [];
    public ICollectionView Visible { get; }
    public Command Accept { get; }
    public Command Reject { get; }
    public Command Inspect { get; }
    public Command DismissSource { get; }
    public VocabularyModel Vocabulary => App.Vocabulary;
    public MeaningModel Meanings => App.Meanings;
    public LexiconModel Lexicon => App.Lexicon;
    public ReviewPanel Panel => App.Panel;
    private string origin = "";
    private int inspection;
    public string Origin { get => origin; private set => Set(ref origin, value, also: [nameof(HasOrigin)]); }
    public bool HasOrigin => Origin.Length > 0;
    private async Task InspectAsync(object? target)
    {
        var ticket = ++inspection;
        Origin = "";
        if (target is not MemoryRow row || !Facts.Contains(row) || App.Locked ||
            App.Api is not { } api || App.Link != Link.Online) return;
        var label = "Original wording · origin unknown";
        if (row.Source is { } evidence && App.Mind.State?.Features.Any(x => x.Feature == "said_by") == true)
        {
            try { label = (await api.OriginsAsync(evidence.SourceVersionId, default)).Explain(evidence); }
            catch (AdaException error) when (error.Failure == Failure.Hidden) { }
            catch (AdaException error) { if (App.Api == api) App.Failed(error); return; }
        }
        if (ticket == inspection && App.Api == api && Facts.Contains(row) && App.Page == Page.Memory &&
            !App.Locked && App.Link == Link.Online) Origin = label + Environment.NewLine + row.Quote;
    }
    public string Search { get => search; set { if (Set(ref search, value)) { Visible.Refresh(); Raise(nameof(IsEmpty)); } } }
    public bool HasSuggestions => Suggestions.Count > 0;
    public bool IsEmpty => Visible.IsEmpty && !Loading;
    public string Count => Facts.Count == 1 ? "1 memory" : $"{Facts.Count} memories";

    protected override async Task FillAsync(AdaApi api, Func<bool> current)
    {
        Vocabulary.Clear();
        Meanings.Clear();
        Lexicon.Clear();
        Panel.Clear();
        ClearOrigin();
        var facts = await GatherAsync(id => api.ClaimsAsync(id));
        var waiting = await GatherAsync(id => api.SuggestionsAsync(id));
        if (!current()) return;
        Facts.Clear();
        foreach (var c in facts.Where(c => c.Status == "active").OrderByDescending(c => c.CreatedAt))
            Facts.Add(new MemoryRow(c.Subject, c.Predicate, c.Value, Label(c.Kind),
                (c.SourceCreatedAt is long said ? "You said this · " + Words.Day(said) : "Saved · " + Words.Day(c.CreatedAt)) + (ShowsNames ? "  ·  " + NameOf(c.ScopeId) : ""), c.Evidence.Quote, c.Evidence, c.Id, c.ScopeId));
        Suggestions.Clear();
        foreach (var p in waiting.Where(p => p.Status == "pending").OrderByDescending(p => p.Id == focusSuggestion))
            Suggestions.Add(new SuggestionRow(p, p.Subject, p.Predicate, p.Value, Label(p.Kind),
                p.Conflicts.Count > 0 ? $"ADA already remembers “{p.Conflicts[0].Value}”. Compare them in the phone app." : ""));
        Refresh();
    }

    private static string Label(string kind) => CultureInfo.CurrentCulture.TextInfo.ToTitleCase(kind);

    internal void ClearOrigin() { inspection++; Origin = ""; }

    private async Task ReviewAsync(SuggestionRow row, bool accept)
    {
        if (await App.TryAsync(api => api.ReviewAsync(row.Item, accept))) Suggestions.Remove(row);
        await App.Moves.PollAsync();
        Refresh();
        await LoadAsync();
    }

    private void Refresh()
    {
        Raise(nameof(HasSuggestions));
        Raise(nameof(IsEmpty));
        Raise(nameof(Count));
    }

    public override void Clear()
    {
        ClearOrigin();
        base.Clear();
        focusSuggestion = null;
        Facts.Clear();
        Suggestions.Clear();
        Search = "";
        Refresh();
    }
}
