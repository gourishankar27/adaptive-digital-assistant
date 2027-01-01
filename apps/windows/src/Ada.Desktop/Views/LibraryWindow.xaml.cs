using System.ComponentModel;
using System.Text.Json;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Media;
using Ada.Client;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

public partial class LibraryWindow : Window
{
    private readonly ChatModel chat;
    private readonly AdaApi api;
    private readonly Me? owner;
    private CancellationTokenSource lifetime = new();
    private readonly List<ChatPair> history = [];
    private readonly HashSet<Guid> chosen = [], kept = [], affected = [];
    private ChatPage? page;
    private ChatFilter filter = new(null, "", null, null);
    private RemovalPreview? reviewed;
    private Guid? active;
    private Guid? forget;
    private int revision, offset;
    private bool busy, binding, all, closed, confirming;
    private int activation;
    private Guid? pendingPrivate;
    private string? pendingText;
    private Folder? Current => Folders.SelectedItem as Folder;
    private bool Valid => !closed && !chat.Host.Locked && chat.Host.Api == api && api.Session.Owner == owner
        && chat.Host.IsSignedIn && api.Session.State == SessionState.SignedIn;

    internal LibraryWindow(ChatModel chat, AdaApi api)
    {
        this.chat = chat;
        this.api = api;
        owner = api.Session.Owner;
        InitializeComponent();
        SourceInitialized += (_, _) => Shell.WindowEffects.Apply(this, true);
        HelpWindow.Attach(this, chat.Host, "library");
        chat.Host.PropertyChanged += Changed;
        chat.Removed += Removed;
        Loaded += (_, _) => Run(LoadPage);
        Deactivated += (_, _) =>
        {
            activation++;
            Mask.Visibility = Visibility.Visible;
            ContentPanel.Visibility = Visibility.Hidden;
        };
        Activated += Resume;
        Closed += (_, _) =>
        {
            closed = true;
            chat.Host.PropertyChanged -= Changed;
            chat.Removed -= Removed;
            Wipe();
            Rows.Children.Clear();
            Impact.Children.Clear();
            page = null;
            ResetSelection();
        };
    }

    private void Dismiss(object sender, RoutedEventArgs e) => Close();

    private async void Resume(object? sender, EventArgs e)
    {
        if (!Valid || Mask.Visibility != Visibility.Visible) return;
        var ticket = ++activation;
        try
        {
            await chat.SyncRemovedAsync(api);
            if (!Valid || ticket != activation) return;
            ContentPanel.Visibility = Visibility.Visible;
            Mask.Visibility = Visibility.Collapsed;
        }
        catch (AdaException error) { if (!closed) chat.Host.Failed(error); }
        catch (OperationCanceledException) { }
    }

    private void Removed(ChatChange change)
    {
        if (closed || confirming) return;
        if (active is Guid id && change.Ids.Contains(id))
        {
            End(this, new RoutedEventArgs());
            return;
        }
        if (Protected.Visibility == Visibility.Visible) { page = null; Rows.Children.Clear(); return; }
        if (busy || reviewed != null || Rows.Children.OfType<Button>().Any() ||
            page?.Items.Any(row => change.Ids.Contains(row.Id)) == true)
        {
            // A stale response or review can contain a removed title or quote.
            Close();
        }
    }

    private void Changed(object? sender, PropertyChangedEventArgs e)
    {
        if (!Valid && !closed) Close();
    }

    private void Wipe()
    {
        lifetime.Cancel();
        lifetime.Dispose();
        if (!closed) lifetime = new();
        history.Clear();
        pendingText = null;
        pendingPrivate = null;
        Transcript.Text = Input.Text = Disclosure.Text = Mode.Text = "";
        active = null;
        revision = 0;
    }

    private async void Run(Func<Task> task)
    {
        if (busy || !Valid) return;
        busy = true;
        Status.Text = "Working…";
        var life = lifetime;
        Browse.IsEnabled = Review.IsEnabled = Input.IsEnabled = false;
        try
        {
            await task();
            if (Status.Text == "Working…") Status.Text = "";
        }
        catch (Exception ex) when (ex is AdaException or OperationCanceledException or System.IO.IOException or JsonException)
        {
            if (!closed && ex is AdaException expired && expired.Failure == Failure.SignedOut)
            {
                chat.Host.Failed(expired);
                if (!closed) Close();
            }
            else if (Valid && life == lifetime)
                Status.Text = ex is AdaException error ? error.Friendly + " Check the latest state before retrying." : "Interrupted. No message will be sent automatically.";
        }
        finally
        {
            if (!closed && lifetime == life)
            {
                Browse.IsEnabled = Review.IsEnabled = Input.IsEnabled = true;
                busy = false;
                if (Protected.IsVisible && IsActive) Input.Focus();
            }
        }
    }

    private async Task<T> Call<T>(string route, object data)
    {
        var cancel = lifetime.Token;
        var value = await api.LibraryAsync<T>(route, data, cancel);
        cancel.ThrowIfCancellationRequested();
        if (!Valid) throw new OperationCanceledException();
        return value;
    }
    private static long? Date(DateTime? date) => date.HasValue ? new DateTimeOffset(date.Value).ToUnixTimeMilliseconds() : null;
    private static string Local(long at) => DateTimeOffset.FromUnixTimeMilliseconds(at).LocalDateTime.ToString("g");

    private void ResetSelection()
    {
        forget = null;
        all = false;
        chosen.Clear();
        kept.Clear();
        affected.Clear();
        reviewed = null;
    }

    private void Search(object sender, RoutedEventArgs e)
    {
        filter = new(Current?.Id.ToString() ?? (Folders.SelectedIndex == 1 ? "ungrouped" : null), Query.Text.Trim(), Date(Start.SelectedDate), Date(Through.SelectedDate?.AddDays(1)));
        ResetSelection();
        offset = 0;
        Run(LoadPage);
    }

    private async Task LoadPage()
    {
        var result = await Call<ChatPage>("search", new { filter.GroupId, filter.Query, filter.After, filter.Before, offset });
        if (result.Protocol != 1) throw new AdaException(Failure.Unexpected);
        page = result;
        binding = true;
        Folders.Items.Clear();
        Folders.Items.Add("All groups");
        Folders.Items.Add("Ungrouped");
        Folders.SelectedIndex = filter.GroupId == "ungrouped" ? 1 : 0;
        foreach (var f in result.Groups)
        {
            Folders.Items.Add(f);
            if (f.Id.ToString() == filter.GroupId) Folders.SelectedItem = f;
        }
        GroupName.Text = Current?.Name ?? "";
        Shared.IsChecked = Current?.Shared ?? false;
        binding = false;
        PaintRows();
    }

    private void ChooseGroup(object sender, SelectionChangedEventArgs e)
    {
        if (!binding && IsLoaded && !busy) Search(sender, e);
    }

    private void PaintCount()
    {
        if (page == null) return;
        Count.Text = $"{(all ? page.Total - chosen.Count : chosen.Count)} selected · {page.Total} results";
        All.IsEnabled = filter.GroupId != null || filter.Query.Length > 0 || filter.After != null || filter.Before != null;
    }

    private void PaintRows()
    {
        if (page == null) return;
        Rows.Children.Clear();
        Prev.IsEnabled = offset > 0;
        More.IsEnabled = page.Cursor.HasValue;
        PaintCount();
        foreach (var row in page.Items)
        {
            var box = new DockPanel { Margin = new Thickness(0, 5, 4, 5) };
            var check = new CheckBox { IsChecked = chosen.Contains(row.Id) != all, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8) };
            System.Windows.Automation.AutomationProperties.SetName(check, "Select " + row.Title);
            check.Click += (_, _) => { if (!chosen.Add(row.Id)) chosen.Remove(row.Id); PaintCount(); };
            box.Children.Add(check);
            var menu = new ContextMenu();
            void Destination(Guid? id, string name)
            {
                var item = new MenuItem { Header = name, IsEnabled = id != row.GroupId };
                item.Click += (_, _) => Run(async () =>
                {
                    await Call<JsonElement>("move", new { operation_id = Guid.NewGuid(), row.Id, row.Revision, group_id = id });
                    ResetSelection();
                    await LoadPage();
                });
                menu.Items.Add(item);
            }
            var newPrivate = new MenuItem { Header = "New Private chat in this memory space" };
            newPrivate.Click += (_, _) => CreateChat("private", row.ScopeId);
            menu.Items.Add(newPrivate);
            Destination(null, "Ungroup");
            foreach (var group in page.Groups) Destination(group.Id, group.Name);
            var move = new Button { Content = "Options…", ContextMenu = menu };
            AutomationProperties.SetName(move, "Options for " + row.Title);
            move.Click += (_, _) => { menu.PlacementTarget = move; menu.IsOpen = true; };
            DockPanel.SetDock(move, Dock.Right);
            box.Children.Add(move);
            var groupName = page.Groups.FirstOrDefault(f => f.Id == row.GroupId)?.Name ?? "Ungrouped";
            var open = new Button { Content = new TextBlock { Text = $"{row.Title}  ·  {row.Mode}\n{groupName}   /   {row.Space}   ·   {Local(row.Activity)}", TextTrimming = TextTrimming.CharacterEllipsis }, HorizontalContentAlignment = HorizontalAlignment.Left, Margin = new Thickness(0,0,10,0) };
            AutomationProperties.SetName(open, $"Open {row.Mode} chat {row.Title}, {groupName}, {Local(row.Activity)}");
            open.Click += (_, _) => Run(() => OpenChat(row.Id, row.Mode));
            box.Children.Add(open);
            Rows.Children.Add(box);
        }
        if (page.Items.Length == 0) Rows.Children.Add(Label("No conversations match this filter."));
    }

    private void Previous(object s, RoutedEventArgs e) { offset = Math.Max(0, offset - 50); Run(LoadPage); }
    private void Next(object s, RoutedEventArgs e) { offset = page?.Cursor ?? 0; Run(LoadPage); }
    private void Clear(object s, RoutedEventArgs e) { ResetSelection(); PaintRows(); }
    private void SelectAll(object s, RoutedEventArgs e) { ResetSelection(); all = true; PaintRows(); }
    private void CreateGroup(object s, RoutedEventArgs e) => SaveFolder(null, false);
    private void UpdateGroup(object s, RoutedEventArgs e) { if (Current != null) SaveFolder(Current, false); }
    private void RemoveGroup(object s, RoutedEventArgs e)
    {
        if (Current != null && MessageBox.Show(this, $"Remove {Current.Name}? Its chats will become ungrouped. Memories stay in their current spaces.", "Remove group", MessageBoxButton.OKCancel) == MessageBoxResult.OK)
            SaveFolder(Current, true);
    }
    private void SaveFolder(Folder? old, bool remove) => Run(async () =>
    {
        var name = remove ? old!.Name : GroupName.Text.Trim();
        if (name.Length == 0) { Status.Text = "Enter a group name."; return; }
        var result = await Call<JsonElement>("groups", new { operation_id = Guid.NewGuid(), id = old?.Id, name, revision = old?.Revision ?? 0, shared = Shared.IsChecked == true, remove });
        filter = filter with { GroupId = remove ? null : result.GetProperty("id").GetString() };
        offset = 0;
        ResetSelection();
        await LoadPage();
    });

    private void NewNormal(object s, RoutedEventArgs e) => CreateChat("normal");
    private void NewPrivate(object s, RoutedEventArgs e) => CreateChat("private");
    private void CreateChat(string mode, Guid? existing = null) => Run(async () =>
    {
        var folder = existing == null ? Current : null;
        var row = await Call<ChatCreated>("new", new { operation_id = Guid.NewGuid(), mode, group_id = folder?.Id, group_revision = folder?.Revision, scope_id = existing ?? folder?.ScopeId });
        await OpenChat(row.Id, mode);
    });

    private async Task OpenChat(Guid id, string mode)
    {
        if (mode == "normal")
        {
            await chat.LoadAsync();
            if (!Valid) return;
            chat.Selected = chat.Conversations.FirstOrDefault(c => c.Id == id);
            Close();
            return;
        }
        var thread = await Call<ProtectedChat>("open", new { id });
        active = thread.Id;
        revision = thread.Revision;
        history.AddRange(thread.History);
        ShowChat("Private", "Saved and encrypted on your ADA host. May read approved memories in this space. Never used to learn.");
    }
    private void Incognito(object s, RoutedEventArgs e)
    {
        if (page?.Capabilities.Incognito == true) ShowChat("Incognito", "Only in this window until you end it, close it or lock Windows. No saved memories are used.");
    }
    private void ShowChat(string name, string detail)
    {
        if (page == null) return;
        Mode.Text = name + " · " + page.Provider.ToUpperInvariant();
        Disclosure.Text = detail + " The selected provider receives this conversation. ADA cannot retract it. Text only.";
        Browse.Visibility = Visibility.Collapsed;
        Protected.Visibility = Visibility.Visible;
        Draw();
        if (IsActive && Input.IsEnabled) Input.Focus();
    }
    private void Draw()
    {
        Transcript.Text = string.Join("\n\n", history.Select(t => $"You   {t.User}\n\nADA   {t.Assistant}"));
        Scroll.ScrollToEnd();
    }
    private void Send(object s, RoutedEventArgs e) => Run(async () =>
    {
        var text = Input.Text.Trim();
        if (text.Length == 0) return;
        var cancel = lifetime.Token;
        string response;
        if (active.HasValue)
        {
            if (pendingText != text) { pendingText = text; pendingPrivate = Guid.NewGuid(); }
            var reply = await Call<ProtectedReply>("private", new { id = active, request_id = pendingPrivate, content = text, revision });
            pendingPrivate = null;
            pendingText = null;
            response = reply.Answer;
            revision = reply.Revision;
        }
        else
        {
            Draw();
            Transcript.Text += $"\n\nYou   {text}\n\nADA   ";
            response = await api.IncognitoAsync(history, text, part => { if (!cancel.IsCancellationRequested && Valid) { Transcript.Text += part; Scroll.ScrollToEnd(); } }, cancel);
        }
        if (!Valid || cancel.IsCancellationRequested) return;
        history.Add(new(text, response));
        Input.Clear();
        Draw();
    });

    private void End(object s, RoutedEventArgs e)
    {
        Wipe();
        busy = false;
        Browse.Visibility = Visibility.Visible;
        Protected.Visibility = Visibility.Collapsed;
        Run(LoadPage);
    }
    private static TextBlock Label(string text) => new() { Text = text, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(4,10,4,8) };
    private void Option(Guid id, string text, HashSet<Guid> set)
    {
        var check = new CheckBox { Content = Label(text), Foreground = (Brush)FindResource("Text"), IsChecked = set.Contains(id) };
        AutomationProperties.SetName(check, text);
        check.Click += (_, _) => { if (!set.Add(id)) set.Remove(id); Delete.IsEnabled = false; };
        Impact.Children.Add(check);
    }
    private void Retained(object s, RoutedEventArgs e) => Run(async () =>
    {
        var memories = await api.RetainedAsync(lifetime.Token);
        if (!Valid) return;
        ResetSelection();
        PaintRows();
        if (memories.Length == 0) Status.Text = "No retained memories.";
        foreach (var memory in memories)
        {
            var button = new Button { Content = $"Review removal · {memory.Value} · {memory.Label} · {Local(memory.At)}", Margin = new Thickness(0,4,0,4) };
            button.Click += (_, _) => { ResetSelection(); forget = memory.Id; Preview(s,e); };
            Rows.Children.Insert(0,button);
        }
    });

    private void Preview(object s, RoutedEventArgs e) => Run(async () =>
    {
        if (page == null || (forget == null && (all ? page.Total - chosen.Count : chosen.Count) < 1)) { Status.Text = "Select conversations first."; return; }
        var byFilter = all && reviewed == null;
        var info = await Call<RemovalPreview>("preview", new { operation_id = Guid.NewGuid(), ids = reviewed?.Ids ?? (byFilter ? Array.Empty<Guid>() : chosen.ToArray()), filters = byFilter ? filter : null, exclude = byFilter ? chosen.ToArray() : Array.Empty<Guid>(), keep = kept, affected, forget = forget is Guid key ? new[] { key } : Array.Empty<Guid>() });
        reviewed = info;
        Browse.Visibility = Visibility.Collapsed;
        Review.Visibility = Visibility.Visible;
        Impact.Children.Clear();
        Impact.Children.Add(Label($"Delete {info.Ids.Length} chats and {info.Memories.Count(m => !m.Keep)} memories. Reset {info.RenamedSpaces} generated space names. Independent goals, reminders, exports and provider copies remain."));
        foreach (var row in info.Conversations) Impact.Children.Add(Label($"Delete · {row.Title} · {row.Mode}"));
        foreach (var item in info.Work) Impact.Children.Add(Label($"Keep · {item.Description} · source detached" + (item.Reminder ? " · reminder unchanged" : "")));
        foreach (var memory in info.Memories)
            if (memory.Id == forget) Impact.Children.Add(Label("Remove · " + memory.Value + "\n" + string.Join("\n", memory.Quotes.Select(q => q.Quote))));
            else
            Option(memory.Id, "Keep " + memory.Value + "\n" + string.Join("\n", memory.Quotes.Select(q => $"{Local(q.At)} · {q.Speaker} · {(q.Whole ? "whole message" : "excerpt")}{(q.Overlap ? " · overlaps" : "")}\n{q.Quote}")), kept);
        foreach (var request in info.Affected) Option(request.Id, $"Make reply and retry unavailable in {request.Title} · {Local(request.At)}", affected);
        Delete.IsEnabled = page.Capabilities.Confirm && info.Blockers.Length == 0;
        Status.Text = info.Blockers.Length > 0 ? "Review required · " + string.Join(", ", info.Blockers).Replace('_',' ') : !page.Capabilities.Confirm ? "Deletion has not been enabled on this server." : "Deletion is permanent. Devices reconcile when online.";
    });

    private void CancelReview(object s, RoutedEventArgs e)
    {
        forget = null;
        Impact.Children.Clear();
        Review.Visibility = Visibility.Collapsed;
        Browse.Visibility = Visibility.Visible;
        kept.Clear();
        affected.Clear();
        reviewed = null;
    }
    private void Confirm(object s, RoutedEventArgs e) => Run(async () =>
    {
        if (reviewed is not { } plan) return;
        Delete.IsEnabled = false;
        confirming = true;
        try
        {
            ChatChange receipt;
            try { receipt = await Call<ChatChange>("confirm", new { plan.OperationId, plan.Token }); }
            catch (AdaException ex) when (ex.Failure == Failure.Uncertain)
            { receipt = await Call<ChatChange>("status", new { plan.OperationId }); }
            if (receipt.OperationId != plan.OperationId || !receipt.Ids.SequenceEqual(plan.Ids))
                throw new AdaException(Failure.Changed);
            await chat.SyncRemovedAsync(api);
            if (!Valid) return;
        }
        finally { confirming = false; }
        CancelReview(s, e);
        ResetSelection();
        offset = 0;
        await LoadPage();
        Status.Text = "Removed on the server. Other devices must reconnect.";
    });
}
