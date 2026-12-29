using System.Collections.ObjectModel;
using Ada.Client;

namespace Ada.Desktop.Models;

/// <summary>A private area that keeps its own memories, tasks and journal. Null means every space.</summary>
public sealed record Space(Guid? Id, string Name)
{
    public override string ToString() => Name;
}

/// <summary>The space picker shared by Today, Memory and Journal.</summary>
public abstract class SpacePage(AppModel app) : Observable
{
    /// <summary>"Every space" reads this many of the newest ones, a few at a time.</summary>
    private const int Most = 40;
    private Space? space;
    private bool loading, settling;
    private int version;

    protected AppModel App => app;
    public ObservableCollection<Space> Spaces { get; } = [];
    public bool Loading { get => loading; protected set => Set(ref loading, value); }
    protected virtual bool OffersAll => true;

    public Space? Space
    {
        get => space;
        set { if (Set(ref space, value) && value is not null && !settling) _ = LoadAsync(); }
    }

    public async Task LoadAsync()
    {
        var mine = ++version;
        Loading = true;
        await app.TryAsync(async api =>
        {
            var scopes = await api.ScopesAsync();
            if (mine != version) return;
            Offer(scopes);
            await FillAsync(api, () => mine == version);
        });
        if (mine == version) Loading = false;
    }

    protected abstract Task FillAsync(AdaApi api, Func<bool> current);

    private void Offer(List<Scope> scopes)
    {
        var chosen = Space;
        var rows = scopes.OrderByDescending(s => s.CreatedAt).Select(s => new Space(s.Id, s.Name)).ToList();
        if (OffersAll) rows.Insert(0, new Space(null, "Every space"));
        settling = true;
        if (!rows.SequenceEqual(Spaces))
        {
            Spaces.Clear();
            foreach (var row in rows) Spaces.Add(row);
        }
        Space = rows.FirstOrDefault(r => chosen is not null && r.Id == chosen.Id)
            ?? (OffersAll ? null : rows.FirstOrDefault(r => r.Id == app.Chat.ScopeId)) ?? rows.FirstOrDefault();
        settling = false;
    }

    protected async Task<List<T>> GatherAsync<T>(Func<Guid, Task<List<T>>> read)
    {
        var ids = Space?.Id is { } one ? [one] : Spaces.Where(s => s.Id is not null).Select(s => s.Id!.Value).Take(Most).ToList();
        var rows = new List<T>();
        foreach (var few in ids.Chunk(4)) rows.AddRange((await Task.WhenAll(few.Select(read))).SelectMany(r => r));
        return rows;
    }

    protected string NameOf(Guid scope) => Spaces.FirstOrDefault(s => s.Id == scope)?.Name ?? "";
    protected bool ShowsNames => Space?.Id is null;

    public virtual void Clear()
    {
        version++;
        settling = true;
        Loading = false;
        Spaces.Clear();
        Space = null;
        settling = false;
    }
}
