using System.Collections.ObjectModel;
using System.Globalization;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record EntryRow(Guid Id, string Day, string Name);

/// <summary>Journal files kept on the ADA laptop. Saving always shows the exact file first.</summary>
public sealed class JournalModel : SpacePage
{
    private JournalAccess? access;
    private JournalChange? change;
    private JournalReview? review;
    private EntryRow? entry;
    private string text = "", reading = "", saved = "";

    public JournalModel(AppModel app) : base(app)
    {
        TurnOn = new Command(TurnOnAsync, () => access is { Enabled: false });
        PropertyChanged+=(_,e)=>{if(e.PropertyName==nameof(Space) && App.Page==Page.Journal)Panel.Clear();};
        Preview = new Command(PreviewAsync, () => IsOn && !string.IsNullOrWhiteSpace(text));
        Confirm = new Command(ConfirmAsync, () => review is not null);
        Edit = new Command(() => Show(null, null));
        Write = new Command(() => { Entry = null; });
    }

    protected override bool OffersAll => false;
    public ReviewPanel Panel=>App.Panel;
    public Command TurnOn { get; }
    public Command Preview { get; }
    public Command Confirm { get; }
    public Command Edit { get; }
    public Command Write { get; }
    public ObservableCollection<EntryRow> Entries { get; } = [];
    public bool IsOffered => App.Api?.Session.Capabilities.HasJournal == true;
    public bool IsNotOffered => !IsOffered;
    public bool IsOn => IsOffered && access is { Enabled: true };
    public bool AsksFirst => IsOffered && access is { Enabled: false };
    public string Warning => access?.Warning ?? "";
    public string Text { get => text; set { if (Set(ref text, value)) { Show(null, null); Saved = ""; } } }
    public string Saved { get => saved; private set => Set(ref saved, value); }
    public string Reading { get => reading; private set => Set(ref reading, value); }
    public bool IsReading => entry is not null;
    public bool IsWriting => IsOn && entry is null;
    public bool IsReviewing => review is not null;
    public string ReviewText => review?.Content ?? "";
    public string ReviewName => review is null ? "" : "This will be saved on your ADA laptop as " + System.IO.Path.GetFileName(review.Destination);
    public bool NoEntries => IsOn && Entries.Count == 0;

    public EntryRow? Entry
    {
        get => entry;
        set
        {
            if (!Set(ref entry, value, also: [nameof(IsReading), nameof(IsWriting)])) return;
            Reading = "";
            if (value is not null) _ = ReadAsync(value);
        }
    }

    protected override async Task FillAsync(AdaApi api, Func<bool> current)
    {
        Raise(nameof(IsOffered));
        Raise(nameof(IsNotOffered));
        if (!IsOffered || Space?.Id is not { } scope) return;
        var next = await api.JournalAccessAsync(scope);
        if (!current()) return;
        // Shown before the entries, so a folder problem is not mistaken for a journal that is off.
        access = next;
        Entries.Clear();
        Refresh();
        var page = next.Enabled ? await api.JournalAsync(scope) : null;
        if (!current()) return;
        foreach (var item in page?.Items ?? [])
            Entries.Add(new EntryRow(item.EntryId, DateOnly.TryParse(item.Day, CultureInfo.InvariantCulture, out var day)
                ? day.ToString("dddd, d MMMM", CultureInfo.CurrentCulture) : item.Day, item.Label switch {"typed"=>"Typed","edited"=>"Edited",_=>"Dictated and checked"}));
        Entry = null;
        Show(null, null);
        Refresh();
    }

    private async Task TurnOnAsync()
    {
        if (access is not { } now) return;
        await App.TryAsync(api => api.SetJournalAsync(now, true));
        await LoadAsync();
    }

    private Task PreviewAsync() => App.TryAsync(async api =>
    {
        if (access is not { } now) return;
        var (next, shown) = await api.PreviewJournalAsync(now, DateOnly.FromDateTime(DateTime.Now), Text.Trim());
        Show(next, shown);
    });

    private async Task ConfirmAsync()
    {
        if (change is not { } next || review is not { } shown || access is not { } now) return;
        if (!await App.TryAsync(api => api.ConfirmJournalAsync(now.ScopeId, next, shown)))
        {
            Show(null, null);
            return;
        }
        Text = "";
        await LoadAsync();
        Saved = "Saved to your journal.";
    }

    private Task ReadAsync(EntryRow row) => App.TryAsync(async api =>
    {
        if (access is not { } now) return;
        var found = await api.JournalEntryAsync(now.ScopeId, row.Id);
        if (entry == row) Reading = found.Text;
    });

    private void Show(JournalChange? next, JournalReview? shown)
    {
        change = next;
        review = shown;
        Raise(nameof(IsReviewing));
        Raise(nameof(ReviewText));
        Raise(nameof(ReviewName));
    }

    private void Refresh()
    {
        foreach (var name in new[] { nameof(IsOn), nameof(AsksFirst), nameof(Warning), nameof(IsWriting), nameof(NoEntries) }) Raise(name);
    }

    public override void Clear()
    {
        base.Clear();
        access = null;
        Entries.Clear();
        Entry = null;
        Text = "";
        Saved = "";
        Show(null, null);
        Refresh();
    }
}
