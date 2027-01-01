using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record MoveLink(string Source, int Cursor, string Label);

public sealed class DecisionLine
{
    public MoveItem Item { get; }
    public string Title => Item.Text;
    public string Detail => $"{MoveModel.Label(Item.Source)}" +
        (Item.Due is long at ? " · " + Words.Time(at) : "") +
        (Item.Deferrals > 0 ? $" · deferred {Item.Deferrals}×" : "");
    public bool MayDismiss => Item.Suggestion;
    public string Retire => Item.Deferrals >= 3 ? "Retire suggestion" : "Hide suggestion";
    public Command Open { get; }
    public Command Tomorrow { get; }
    public Command Week { get; }
    public Command Hide { get; }
    public DecisionLine(MoveModel model, MoveItem item)
    {
        Item = item;
        Command Choose(string action) => new(() => model.ActAsync(this, action), () => !model.Busy);
        Open = Choose("open");
        Tomorrow = Choose("tomorrow");
        Week = Choose("week");
        Hide = Choose("dismiss");
    }
}

public sealed record DecisionGroup(string Name, DecisionLine[] Lines, bool Expanded);

/// <summary>Space-local projections with a fresh read before opening, no direct authority over a target.</summary>
public sealed partial class MoveModel : Observable
{
    private readonly AppModel app;
    private MoveList? page;
    private bool busy, dot, visible;
    private string summary = "", detail = "", action = "";
    private string? filter;
    private int cursor;
    private CancellationTokenSource pending = new();
    private DecisionLine? selected;
    private WorkItem? work;
    public MoveModel(AppModel app)
    {
        this.app = app;
        More = new Command(p => p is MoveLink link ? RefreshAsync(link.Source, link.Cursor) : RefreshAsync(), _ => !Busy);
        Confirm = new Command(() => selected == null ? Task.CompletedTask : ActAsync(selected, "confirm"), () => !Busy && Action.Length > 0);
        Close = new Command(Collapse);
    }

    public DecisionLine[] Rows { get; private set; } = [];
    public DecisionGroup[] Groups { get; private set; } = [];
    public MoveLink[] Overflow { get; private set; } = [];
    public bool Busy { get => busy; private set => Set(ref busy, value); }
    public bool Dot { get => dot; private set => Set(ref dot, value); }
    public bool Visible { get => visible; private set => Set(ref visible, value); }
    public string Summary { get => summary; private set => Set(ref summary, value); }
    public string Detail { get => detail; private set => Set(ref detail, value); }
    public string Action { get => action; private set => Set(ref action, value); }
    public Command More { get; }
    public Command Confirm { get; }
    public Command Close { get; }

    internal static string Label(string kind) => kind switch
    {
        "work" => "Tasks", "goals" => "Goals", "review" => "Memory reviews", "conflict" => "Conflicts",
        "health" => "Check-up", "question" => "Questions", "reminder" => "Reminders",
        "connection" => "Connections", "practice" => "Practice", "failed" => "Interrupted chats",
        "now" => "Now", "today" => "Today", "later" => "Later", "week" => "This week",
        "promises" => "ADA’s open promises", "possibilities" => "Possibilities", _ => kind.Replace('_', ' ')
    };

    private Guid? Scope => (app.Page == Page.Today ? app.Today.Space?.Id : null) ?? app.Mind.State?.ScopeId;

    internal static MoveLink[] Links(MoveList p, string? selected)
    {
        if (selected != null)
            return [new("", 0, "All decisions"), .. p.Cursor is int c
                ? new MoveLink[] { new(selected, c, $"{p.Counts[selected] - c} more {Label(selected)}") } : []];
        return p.Counts.Select(pair => (Kind: pair.Key, Total: pair.Value, Shown: p.Items.Count(i => i.Source == pair.Key)))
            .Where(row => row.Total > row.Shown).OrderBy(row => row.Kind, StringComparer.Ordinal)
            .Select(row => new MoveLink(row.Kind, row.Shown, $"{row.Total - row.Shown} more {Label(row.Kind)}")).ToArray();
    }

    internal Task PollAsync() => Busy ? Task.CompletedTask : RefreshAsync(filter, cursor);

    internal async Task RefreshAsync(string? source = null, int offset = 0)
    {
        if (app.Locked || app.Link != Link.Online || app.Api is not { } api || Scope is not Guid scope ||
            app.Mind.State?.Features.Any(f => f.Feature == "moves") != true)
        { Clear(); return; }
        if (source == "") source = null;
        filter = source;
        cursor = offset;
        var token = Renew();
        var onPage = app.Page == Page.Today;
        if (page?.ScopeId != scope || !onPage) ResetRows();
        try
        {
            var permissions = await api.FeaturesAsync(scope, token);
            if (token.IsCancellationRequested) return;
            if (!permissions.Features.Any(f => f.Feature == "moves" && f.Effective)) { Clear(); return; }
            var result = await api.MovesAsync(scope, source, offset, token);
            if (!token.IsCancellationRequested && app.Api == api && !app.Locked && Scope == scope)
            {
                Dot = result.Total > 0;
                if (!onPage || app.Page != Page.Today) return;
                if (offset > 0 && result.Items.Length == 0) { await RefreshAsync(); return; }
                if (selected != null && (!result.Items.Contains(selected.Item) || page?.Revision != result.Revision)) Collapse();
                if (page == null || !page.Items.SequenceEqual(result.Items))
                {
                    Rows = result.Items.Select(i => new DecisionLine(this, i)).ToArray();
                    selected = Rows.FirstOrDefault(r => r.Item == selected?.Item);
                    Groups = new[] { "now", "today", "week", "later", "promises", "possibilities" }
                        .Select(key => new DecisionGroup(Label(key), Rows.Where(r => r.Item.Bucket == key).ToArray(),
                            key is not ("promises" or "possibilities")))
                        .Where(g => g.Lines.Length > 0).ToArray();
                    Raise(nameof(Rows));
                    Raise(nameof(Groups));
                }
                page = result;
                Overflow = Links(result, source);
                Raise(nameof(Overflow));
                string name = app.Today.Spaces.FirstOrDefault(s => s.Id == scope)?.Name ?? "Selected space";
                Summary = $"{name} · {result.Total} waiting · {result.Timezone}" +
                    (result.Partial.Length > 0 ? "\nIncomplete · retry " + string.Join(", ", result.Partial.Select(Label)) : "") +
                    (result.Disabled.Length > 0 ? "\nOff · " + string.Join(", ", result.Disabled.Select(Label)) : "");
                Visible = true;
            }
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException)
        {
            if (!token.IsCancellationRequested)
            {
                Clear();
                if (onPage && app.Page == Page.Today && !app.Locked && app.Link == Link.Online)
                {
                    Visible = true;
                    Summary = "Decisions unavailable. Refresh to try again.";
                }
            }
        }
    }

    internal async Task ActAsync(DecisionLine line, string choice)
    {
        if (Busy || !Rows.Contains(line) || app.Page != Page.Today || app.Locked || page is not { } state ||
            app.Api is not { } api || Scope != state.ScopeId) return;
        var item = line.Item;
        var token = Renew();
        Busy = true;
        bool refresh = false;
        try
        {
            if (choice == "open" || choice == "confirm")
            {
                await api.RecheckMoveAsync(state, item, token);
                if (token.IsCancellationRequested || app.Page != Page.Today || Scope != state.ScopeId) return;
                if (choice == "open")
                {
                    Collapse();
                    selected = line;
                    Detail = item.Text;
                    switch (item.Source)
                    {
                        case "work":
                        case "goals":
                            var fresh = await api.WorkDetailAsync(state.ScopeId, item.Target, token);
                            await api.RecheckMoveAsync(state, item, token);
                            if (token.IsCancellationRequested) return;
                            work = fresh;
                            Action = item.Source == "goals" ? "Mark this goal done" : "Mark this task done";
                            break;
                        case "reminder": Action = "Acknowledge reminder"; break;
                        case "review":
                        case "conflict":
                            app.Memory.FocusSuggestion(item.Target, state.ScopeId);
                            app.Page = Page.Memory;
                            break;
                        case "practice": Action = "Read source passage"; break;
                        case "question": Action = "Skip this question"; break;
                        case "connection":
                            Detail += "\nUse the connected account controls to renew access. To check the local installation, open Settings.";
                            Action = "Open Settings";
                            break;
                        case "health": app.Page = Page.Settings; break;
                        case "failed":
                            if (app.Chat.Conversations.FirstOrDefault(c => c.Id == item.Target) is not { } row || app.Busy)
                                throw new AdaException(Failure.Changed);
                            app.Chat.Search = "";
                            app.Chat.Selected = row;
                            app.Page = Page.Chat;
                            break;
                        default: await OpenAdditionalAsync(state, item, token); break;
                    }
                    return;
                }
                if (selected != line) return;
                switch (item.Source)
                {
                    case "work":
                    case "goals":
                        if (work?.Id != item.Target) throw new AdaException(Failure.Changed);
                        await api.SetWorkStatusAsync(work, "done", token);
                        break;
                    case "reminder": await api.ReviewedReminderAsync(state, item, token); break;
                    case "question": await api.SkipQuestionAsync(state, item, token); break;
                    case "connection": app.Page = Page.Settings; return;
                    case "practice":
                        string passage = await api.StudyPassageAsync(state, item, token);
                        if (!token.IsCancellationRequested) { Detail = passage; Action = ""; }
                        return;
                    default: return;
                }
            }
            else await api.MoveAsync(state, item, choice, token);
            if (token.IsCancellationRequested) return;
            app.Notices.Resolve(item.Target);
            Collapse();
            refresh = true;
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (AdaException)
        {
            if (!token.IsCancellationRequested)
            {
                Collapse();
                app.Notice = "That item may have changed. Check the refreshed list before trying again.";
                refresh = true;
            }
        }
        finally { if (!token.IsCancellationRequested) Busy = false; }
        if (refresh && !token.IsCancellationRequested) await app.Today.LoadAsync();
    }

    private readonly Dictionary<string, Func<MoveList, MoveItem, CancellationToken, Task>> destinations = [];
    internal void Register(string kind, Func<MoveList, MoveItem, CancellationToken, Task> open) => destinations.Add(kind, open);
    private Task OpenAdditionalAsync(MoveList list, MoveItem item, CancellationToken token) =>
        destinations.TryGetValue(item.Source, out var open) ? open(list, item, token) : throw new AdaException(Failure.Changed);

    private CancellationToken Renew()
    {
        pending.Cancel();
        pending.Dispose();
        pending = new();
        Busy = false;
        return pending.Token;
    }

    private void Collapse()
    {
        selected = null;
        work = null;
        Detail = Action = "";
    }

    private void ResetRows()
    {
        page = null;
        Collapse();
        Summary = "";
        Visible = false;
        Rows = [];
        Groups = [];
        Overflow = [];
        Raise(nameof(Rows));
        Raise(nameof(Groups));
        Raise(nameof(Overflow));
    }

    internal void Clear(bool keepDot = false)
    {
        Renew();
        ResetRows();
        cursor = 0;
        filter = null;
        if (!keepDot) Dot = false;
    }
}
