using System.Globalization;
using System.Text;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record DeskLink(string Title, Page Page, string? Setting = null, string? Help = null);
public sealed record FindRow(string Label, string Before, string Match, string After, DeskLink? Link, FoundItem? Hit)
{
    public string Name => Label + " · " + Before + Match + After;
    public string Key => Link != null ? Link.Title : $"{Hit?.Kind}/{Hit?.Id}";
    public static FindRow Remote(FoundItem hit)
    {
        var (left, middle, right) = hit.Parts();
        return new($"{hit.Space} · {hit.Kind}", left, middle, right, null, hit);
    }
}

public sealed partial class FinderModel : Observable
{
    internal static readonly string[] Settings =
    [
        "Start with Windows", "Notifications", "Quick ask shortcut", "Answer aloud when I speak",
        "Read answers aloud", "Speak with Breeze", "Hide ADA from screenshots and screen sharing",
        "Enable edge panel", "Dock on left"
    ];

    private readonly AppModel app;
    private CancellationTokenSource request = new();
    private string query = "", note = "";
    private FindRow? selection;
    private bool shown, busy, supported;
    private int? more;
    private int currentPage;
    private Space? space;
    private FindRow[] local = [];
    internal event Action<DeskLink?>? Restore;
    internal event Action? ResultsReady;
    internal event Action? RequestFocus;

    public FinderModel(AppModel host)
    {
        app = host;
        Toggle = new Command(() =>
        {
            if (IsOpen) { Close(); return; }
            if (!Available) { if (app.Mind.Available) app.Page = Page.Mind; return; }
            space = app.Mind.Space;
            Raise(nameof(Spaces));
            Raise(nameof(Space));
            IsOpen = true;
            RequestFocus?.Invoke();
            _ = SearchAsync();
        }, () => !app.Locked && app.IsSignedIn && (Available || app.Mind.Available));
        Dismiss = new Command(() => Close());
        Open = new Command(OpenAsync, () => Selected != null && !Reading);
        Next = new Command(() => SearchAsync(more ?? 0), () => HasNext && !Busy);
        Back = new Command(() => { Cancel(); Show([]); RequestFocus?.Invoke(); });
        app.Mind.PropertyChanged += (_, e) =>
        {
            if (e.PropertyName != nameof(MindModel.Options)) return;
            if (app.Mind.State is { } state) supported = state.Features.Any(f => f.Feature == "search");
            else if (app.Link != Link.Offline) supported = false;
            if (IsOpen && (!Available || !app.Mind.Spaces.Contains(space))) Close();
            Raise(nameof(Available));
        };
        app.Chat.Removed += _ => { if (IsOpen) Close(); };
    }

    public Command Toggle { get; }
    public Command Dismiss { get; }
    public Command Next { get; }
    public Command Back { get; }
    public Command Open { get; }
    public bool Available => supported && app.IsSignedIn && !app.Locked;
    public bool IsOpen { get => shown; private set => Set(ref shown, value); }
    public bool Busy { get => busy; private set => Set(ref busy, value); }
    public bool HasNext => more != null && !Reading;
    public bool Reading => Passage.Length != 0;
    public FindRow[] Rows { get; private set; } = [];
    public PassageRow[] Passage { get; private set; } = [];
    public string Note { get => note; private set => Set(ref note, value); }
    public FindRow? Selected { get => selection; set => Set(ref selection, value); }
    public string Query
    {
        get => query;
        set { if (Set(ref query, value ?? "") && IsOpen) _ = SearchAsync(); }
    }
    public Space[] Spaces => app.Mind.Spaces;
    public Space? Space
    {
        get => space;
        set { if (IsOpen && value != null && Spaces.Contains(value) && Set(ref space, value)) _ = SearchAsync(); }
    }
    private readonly List<DeskLink> extraLinks = [];
    internal void Register(DeskLink link) => extraLinks.Add(link);

    internal static string Fold(string query) => new string(query.Normalize(NormalizationForm.FormD)
        .Where(c => CharUnicodeInfo.GetUnicodeCategory(c) != UnicodeCategory.NonSpacingMark).ToArray()).ToUpperInvariant();
    internal IEnumerable<DeskLink> Links() =>
        Enum.GetValues<Page>().Where(app.CanOpen).Select(page => new DeskLink(page.ToString(), page))
            .Concat(Settings.Select(name => new DeskLink(name, Page.Settings, name)))
            .Concat(app.Mind.Options.Select(o => new DeskLink(o.Option.Label, Page.Mind, o.Option.Label)))
            .Concat(extraLinks.Where(r => app.CanOpen(r.Page)));
    private FindRow[] Commands(string term)
    {
        var filter = Fold(term);
        return Links().Where(row => Fold(row.Title).Contains(filter, StringComparison.Ordinal))
            .OrderByDescending(row => Fold(row.Title) == filter)
            .ThenByDescending(row => Fold(row.Title).StartsWith(filter, StringComparison.Ordinal))
            .Take(term.Length == 0 ? 5 : 8)
            .Select(r => new FindRow(r.Help != null ? "Help" : r.Setting == null ? "Go to" : $"Show in {r.Page}",
                r.Title, "", "", r, null)).ToArray();
    }

    private void List(FindRow[] rows, string? key, int? cursor = null)
    {
        Rows = rows;
        more = cursor;
        Raise(nameof(Rows));
        Raise(nameof(HasNext));
        Selected = rows.FirstOrDefault(r => r.Key == key) ?? rows.FirstOrDefault();
    }

    public void Step(int delta)
    {
        if (Rows.Length > 0) Selected = Rows[Math.Clamp(Array.IndexOf(Rows, Selected) + delta, 0, Rows.Length - 1)];
    }

    private void Show(PassageRow[] rows)
    {
        Passage = rows;
        Raise(nameof(Passage));
        Raise(nameof(Reading));
        Raise(nameof(HasNext));
        if (Reading) ResultsReady?.Invoke();
    }

    private void Cancel()
    {
        request.Cancel();
        request.Dispose();
        request = new();
        Busy = false;
    }

    internal void Close(DeskLink? link = null, bool restore = true)
    {
        Cancel();
        var wasOpen = IsOpen;
        IsOpen = false;
        local = [];
        List([], null);
        Show([]);
        Query = Note = "";
        space = null;
        Raise(nameof(Space));
        if (wasOpen && restore) Restore?.Invoke(link);
    }

    private async Task SearchAsync(int cursor = 0)
    {
        currentPage = cursor;
        Cancel();
        var token = request.Token;
        Show([]);
        var term = Query.Trim();
        string? key = Selected?.Key;
        local = cursor == 0 ? Commands(term) : [];
        List(local, key);
        if (term.Length > 0 && term.EnumerateRunes().Count() < 2)
        { Note = "Type at least two characters for saved items."; return; }
        if (app.Link != Link.Online || app.Api is not { } api || space?.Id is not Guid scope)
        { Note = "Local commands only. Connect to search a space."; return; }
        Busy = true;
        Note = "Searching…";
        try
        {
            if (term.Length > 0) await Task.Delay(150, token);
            var grant = await api.FeaturesAsync(scope, token);
            if (token.IsCancellationRequested) return;
            if (!grant.Features.Any(f => f.Feature == "search" && f.Effective))
            { Note = "Allow search in Mind for this space. Local commands are available."; return; }
            var found = await api.FindAsync(scope, term, [], cursor, null, token);
            if (token.IsCancellationRequested || !IsOpen || app.Locked || api != app.Api) return;
            List([..local, ..found.Items.Select(FindRow.Remote)], Selected?.Key, found.Cursor);
            Note = found.Partial ? "Partial results. Narrow the search." : term.Length == 0 ? "Recent ordinary chats and shortcuts"
                : found.Items.Length == 0 ? "No saved matches in this space." : "Enter to open · Escape to return";
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException)
        {
            if (!token.IsCancellationRequested) Note = "Saved results unavailable. Local commands still work.";
        }
        finally { if (!token.IsCancellationRequested) Busy = false; }
    }

    private readonly Dictionary<string, Func<FoundItem, CancellationToken, Task<PassageRow[]>>> readers = [];
    internal void Register(string kind, Func<FoundItem, CancellationToken, Task<PassageRow[]>> read) => readers.Add(kind, read);

    private async Task OpenAsync()
    {
        if (!IsOpen || Selected == null || !Rows.Contains(Selected) || app.Locked) return;
        if (Selected.Link is DeskLink link)
        {
            Close(link);
            return;
        }
        if (Selected.Hit is not { } hit || hit.ScopeId != Space?.Id || app.Api is not { } api) return;
        Cancel();
        var token = request.Token;
        Busy = true;
        try
        {
            string term = Query.Trim();
            async Task<int?> Current()
            {
                var checkedPage = await api.FindAsync(hit.ScopeId, term, [hit.Kind], 0, hit.Id, token);
                if (checkedPage.Items.Length != 1 || checkedPage.Items[0] != hit) throw new AdaException(Failure.Changed);
                return checkedPage.EventOffset;
            }
            var position = await Current();
            var lines = readers.TryGetValue(hit.Kind, out var read)
                ? await read(hit, token) : await api.ReadResultAsync(hit, position, token);
            await Current();
            if (!token.IsCancellationRequested && IsOpen && !app.Locked && api == app.Api && Selected?.Hit == hit)
            {
                Note = hit.Space + " · " + hit.Kind;
                Show(lines);
            }
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException)
        {
            if (!token.IsCancellationRequested) Expire();
        }
        finally { if (!token.IsCancellationRequested) Busy = false; }
    }

    private void Expire()
    {
        Show([]);
        List(local, null);
        Note = "This source changed or is unavailable. Search again.";
    }

    internal async Task RecheckAsync()
    {
        if (!IsOpen || Busy || app.Api is not { } api || Space?.Id is not Guid sid || Rows.All(x => x.Hit == null)) return;
        var token = request.Token;
        try
        {
            if (Reading && Selected?.Hit is { } hit)
            {
                var check = await api.FindAsync(sid, Query.Trim(), [hit.Kind], 0, hit.Id, token);
                if (!token.IsCancellationRequested && !check.Items.Contains(hit)) Expire();
            }
            else
            {
                var check = await api.FindAsync(sid, Query.Trim(), [], currentPage, null, token);
                if (!token.IsCancellationRequested && Rows.Any(r => r.Hit != null && !check.Items.Contains(r.Hit))) Expire();
            }
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException) { if (!token.IsCancellationRequested) Expire(); }
    }
}
