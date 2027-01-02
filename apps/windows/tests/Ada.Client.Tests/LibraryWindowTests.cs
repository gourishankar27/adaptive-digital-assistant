using System.IO;
using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Windows;
using System.Windows.Automation.Peers;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Threading;
using Ada.Client;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using Ada.Desktop.Views;

namespace Ada.Client.Tests;

/// <summary>A private WPF profile. An opt-in operator test observes a real session switch.</summary>
public sealed class LibraryWindowTests
{
    private static bool LiveLock => Environment.GetEnvironmentVariable("ADA_TEST_SESSION_SWITCH") == "1";
    private sealed class NoStartup : IStartupList
    {
        public string? Get(string name) => null;
        public void Set(string name, string command) => throw new InvalidOperationException();
        public void Remove(string name) => throw new InvalidOperationException();
    }

    private static void CheckTiles()
    {
        var grid = new TileGrid { MinTileWidth = 400 };
        var first = new Border { Height = 80 };
        var hidden = new Border { Height = 140, Visibility = Visibility.Collapsed };
        var last = new Border { Height = 60 };
        grid.Children.Add(first);
        grid.Children.Add(hidden);
        grid.Children.Add(last);
        void Layout(double height)
        {
            grid.Measure(new Size(800, double.PositiveInfinity));
            Assert.Equal(height, grid.DesiredSize.Height);
            grid.Arrange(new Rect(grid.DesiredSize));
        }
        Layout(80);
        Assert.Equal(400, last.TranslatePoint(new Point(),grid).X);
        hidden.Visibility = Visibility.Visible;
        Layout(200);
        Assert.Equal(0, last.TranslatePoint(new Point(),grid).X);
        hidden.Visibility = Visibility.Collapsed;
        Layout(80);
        Assert.Equal(400, last.TranslatePoint(new Point(),grid).X);
    }

    [Fact]
    public async Task Library_lock_clears_temporary_turns_and_rechecks_deletions()
    {
        var result = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var thread = new Thread(() =>
        {
            var ui = Dispatcher.CurrentDispatcher;
            var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
            ui.BeginInvoke(async () =>
            {
                try
                {
                    app.Resources.MergedDictionaries.Add(new ResourceDictionary
                    {
                        Source = new Uri("pack://application:,,,/ADA;component/Theme.xaml")
                    });
                    app.Resources.Add("Shown", new Shown());
                    app.Resources.Add("Same", new Same());
                    CheckTiles();
                    await Exercise();
                    if (Environment.GetEnvironmentVariable("ADA_WPF_FIXTURE_RUN") is { } profile)
                        await FixtureJourney.CheckAsync(profile);
                    result.TrySetResult();
                }
                catch (Exception error) { result.TrySetException(error); }
                finally { app.Shutdown(); }
            });
            Dispatcher.Run();
        }) { IsBackground = true };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        var all=Environment.GetEnvironmentVariable("ADA_WPF_FIXTURE_RUN")!=null &&
            Environment.GetEnvironmentVariable("ADA_WPF_FEATURES")=="all";
        // The full visual run renders hundreds of PNGs per profile. Individual
        // interactions still use the same deadlines as a single-feature run.
        await result.Task.WaitAsync(TimeSpan.FromSeconds(LiveLock ? 390 : all ? 900 : 100));
    }

    private static IEnumerable<T> Find<T>(DependencyObject root) where T : DependencyObject
    {
        foreach (var obj in LogicalTreeHelper.GetChildren(root).OfType<DependencyObject>())
        {
            if (obj is T match) yield return match;
            foreach (var item in Find<T>(obj)) yield return item;
        }
    }

    private static void Press(DependencyObject root, string label)
    {
        var button = Find<Button>(root).Single(b => b.Content is string name && name == label && b.IsVisible);
        Assert.True(button.IsEnabled);
        button.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
    }

    private static async Task Until(Func<bool> condition, string step)
    {
        for (var i = 0; i < 250 && !condition(); i++) await Task.Delay(30);
        Assert.True(condition(), step);
    }

    private sealed class LateStream : MemoryStream
    {
        private int reads;
        public TaskCompletionSource Finish { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public TaskCompletionSource Delivered { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);

        public override async ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken token = default)
        {
            if (++reads > 2) return 0;
            if (reads == 2) await Finish.Task.WaitAsync(TimeSpan.FromSeconds(10));
            // A response already in transit can finish after cancellation.
            var text = reads == 1 ? "{\"delta\":\"partial fixture\"}\n" : "{\"answer\":\"late fixture\"}\n";
            if (reads == 2) Delivered.TrySetResult();
            return Encoding.UTF8.GetBytes(text, buffer.Span);
        }
    }

    private sealed class LatePage(byte[] body) : MemoryStream(body)
    {
        public TaskCompletionSource Waiting { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public TaskCompletionSource Release { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);

        public override async ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken token = default)
        {
            Waiting.TrySetResult();
            await Release.Task.WaitAsync(TimeSpan.FromSeconds(10), token);
            return await base.ReadAsync(buffer, token);
        }
    }

    private static async Task VerifyReconciliation(FakeAda fake, AppModel app, AdaApi api)
    {
        var removed = new ConversationRow(Guid.NewGuid(), "removed", Guid.NewGuid(), 1);
        var other = new ConversationRow(Guid.NewGuid(), "keep", Guid.NewGuid(), 1);
        var change = new ChatChange(Guid.NewGuid(), 1, [removed.Id], []);
        var original = fake.Route;
        int acks = 0;
        fake.Route = call => call.Path switch
        {
            "/v1/chat-library/changes" => FakeAda.Json(JsonSerializer.Serialize(
                new SyncPage(FakeAda.Owner, call.Body.Contains("\"after\":0") ? [change] : []), AdaHttp.Json)),
            "/v1/chat-library/ack" => ++acks == 1 ? FakeAda.Refuse(503, "busy") : FakeAda.Json("""{"sequence":1}"""),
            _ when call.Path.EndsWith("/events") => FakeAda.Json("[]"),
            _ => original(call)
        };
        app.Chat.Selected = removed;
        app.Chat.Draft = "deleted local draft";
        app.Chat.Selected = other;
        app.Chat.Draft = "unrelated local draft";
        api.Session.Track(new PendingReply(Guid.NewGuid(), removed.Id));
        await Assert.ThrowsAsync<AdaException>(() => app.Chat.SyncRemovedAsync(api));
        Assert.Null(api.Session.Pending);
        await Task.WhenAll(app.Chat.SyncRemovedAsync(api), app.Chat.SyncRemovedAsync(api));
        Assert.Equal(2, acks);
        Assert.Equal("unrelated local draft", app.Chat.Draft);
        app.Chat.Selected = removed;
        Assert.Empty(app.Chat.Draft);
        app.Chat.Selected = other;
        Assert.Equal("unrelated local draft", app.Chat.Draft);
        var stale = new Conversation(Guid.NewGuid(), "stale", other.ScopeId, "personal", 1, 1);
        var second = new ChatChange(Guid.NewGuid(), 2, [stale.Id], []);
        using var delayed = new LatePage(JsonSerializer.SerializeToUtf8Bytes(new[] { stale }, AdaHttp.Json));
        var changed = false;
        fake.Route = call => call.Path switch
        {
            "/v1/chat-library/changes" => FakeAda.Json(JsonSerializer.Serialize(
                new SyncPage(FakeAda.Owner, changed ? [second] : []), AdaHttp.Json)),
            "/v1/chat-library/ack" => FakeAda.Json("""{"sequence":2}"""),
            "/v1/conversations" => new HttpResponseMessage { Content = new StreamContent(delayed)
                { Headers = { ContentType = new("application/json") } } },
            _ when call.Path.EndsWith("/events") => FakeAda.Json("[]"),
            _ => original(call)
        };
        var refresh = app.Chat.LoadAsync();
        await delayed.Waiting.Task.WaitAsync(TimeSpan.FromSeconds(5));
        changed = true;
        await app.Chat.SyncRemovedAsync(api);
        delayed.Release.TrySetResult();
        await refresh;
        Assert.DoesNotContain(app.Chat.Conversations, row => row.Id == stale.Id);
        Assert.Equal(other.Id, app.Chat.Selected?.Id);
        Assert.Equal("unrelated local draft", app.Chat.Draft);
        fake.Route = original;
    }

    private static async Task ObserveWindowsLock(AppModel model, AdaApi api)
    {
        var ui = Application.Current;
        using var session = new DesktopSession(model);
        using var owner = new HwndSource(new HwndSourceParameters("ADA isolated session check")
            { Width = 0, Height = 0, WindowStyle = 0 });
        using var tray = new Tray(model, owner, new WindowsNotices(Path.GetTempPath()));
        tray.Open += session.ShowMain;
        tray.Quick += session.ToggleQuick;
        tray.RequestQuick();
        var quick = ui.Windows.OfType<QuickWindow>().Single();
        Assert.True(quick.IsVisible);
        tray.RequestQuick();
        Assert.False(quick.IsVisible);
        var window = new LibraryWindow(model.Chat, api) { Title = "ADA · Temporary lock test" };
        window.Show();
        await Until(() => window.Count.Text.Contains("results"), "Profile verification");
        Press(window, "Incognito");
        window.Input.Text = "Synthetic draft for the Windows lock test";
        window.WindowState = WindowState.Minimized;
        await Dispatcher.Yield(DispatcherPriority.Background);
        tray.RequestQuick();
        tray.RequestOpen();
        await Until(() => window.WindowState == WindowState.Normal && window.Mask.Visibility != Visibility.Visible,
            "Tray should return to the same protected chat");
        Assert.False(quick.IsVisible);
        Assert.NotEmpty(window.Input.Text);
        Assert.Empty(ui.Windows.OfType<MainWindow>());
        var locked = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var unlocked = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        model.PropertyChanged += (_, change) =>
        {
            if (change.PropertyName != nameof(AppModel.Locked)) return;
            if (model.Locked) locked.TrySetResult();
            else if (locked.Task.IsCompleted) unlocked.TrySetResult();
        };
        var ready = Path.Combine(AppContext.BaseDirectory, "waiting-for-session-switch.flag");
        try
        {
            File.WriteAllText(ready, "ready");
            await locked.Task.WaitAsync(TimeSpan.FromMinutes(3));
            Assert.False(window.IsVisible);
            Assert.Empty(window.Input.Text);
            Assert.Empty(window.Transcript.Text);
            Assert.Null(api.Session.Pending);
            await unlocked.Task.WaitAsync(TimeSpan.FromMinutes(3));
            Assert.False(window.IsVisible);
            Assert.False(quick.IsVisible);
            await Task.Delay(350);
            tray.RequestQuick();
            Assert.True(quick.IsVisible);
            Assert.Empty(model.Chat.Draft);
            quick.Hide();
        }
        finally { File.Delete(ready); }
    }

    private static void CheckAccessibleLayout(LibraryWindow window)
    {
        var original = (window.Width, window.Height, window.FontSize);
        (window.Width, window.Height, window.FontSize) = (740, 520, 28);
        window.UpdateLayout();
        Assert.True(window.Browse.ScrollableHeight > 0);
        var controls = Find<Control>(window.Browse).Where(c => c is Button or CheckBox or TextBox or ComboBox or DatePicker);
        Assert.Contains(window.Query, controls);
        foreach (var control in controls.Where(c => c.IsEnabled && c.IsVisible))
        {
            var peer = UIElementAutomationPeer.CreatePeerForElement(control);
            Assert.False(string.IsNullOrWhiteSpace(peer?.GetName()), $"Missing accessible name on {control.GetType().Name}");
            // DatePicker delegates keyboard navigation to its template's editable field.
            var target = control is DatePicker picker
                ? Assert.IsAssignableFrom<TextBox>(picker.Template.FindName("PART_TextBox", picker)) : control;
            Assert.True(target.Focusable && KeyboardNavigation.GetIsTabStop(target), $"Keyboard: {peer?.GetName()}");
        }
        Assert.Equal("Protected message", UIElementAutomationPeer.CreatePeerForElement(window.Input)?.GetName());
        window.Browse.ScrollToEnd();
        window.UpdateLayout();
        Assert.True(window.Browse.VerticalOffset > 0);
        window.Browse.ScrollToTop();
        (window.Width, window.Height, window.FontSize) = original;
        window.UpdateLayout();
    }

    private sealed class TestConnection
    {
        public volatile bool Offline;
        public bool HoldPrivate { get; set; }
        public TaskCompletionSource Received { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public TaskCompletionSource Release { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public TaskCompletionSource Returned { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public HttpMessageHandler Create() => new TestHandler(this)
        {
            InnerHandler = new SocketsHttpHandler { UseCookies = false, UseProxy = false, AllowAutoRedirect = false }
        };
    }

    private sealed class TestHandler(TestConnection connection) : DelegatingHandler
    {
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancel)
        {
            if (connection.Offline) throw FakeAda.NoConnection();
            var response = await base.SendAsync(request, cancel);
            if (connection.HoldPrivate && request.RequestUri?.AbsolutePath == "/v1/chat-library/private")
            {
                // The provider has returned and the host committed. Delay delivery to WPF only.
                await response.Content.LoadIntoBufferAsync();
                connection.Received.TrySetResult();
                await connection.Release.Task.WaitAsync(TimeSpan.FromSeconds(80));
                connection.Returned.TrySetResult();
            }
            return response;
        }
    }

    private static async Task OfflineExchange(LibraryWindow window, AppModel app, AdaApi api,
        TestConnection connection, string directory)
    {
        var rows = app.Chat.Conversations;
        var a = rows.Single(r => r.Title == "Offline A");
        var b = rows.Single(r => r.Title == "Offline B");
        var c = rows.Single(r => r.Title == "Offline C");
        window.Query.Text = a.Title;
        Press(window, "Search");
        await Until(() => window.Browse.IsEnabled && window.Count.Text.Contains("1 results"), "Filter A");
        Press(window, "Select all matches");
        Press(window, "Review deletion");
        await Until(() => window.Review.IsVisible && window.Review.IsEnabled && window.Delete.IsEnabled, "Review A");
        Assert.Contains(Find<TextBlock>(window.Impact), x => x.Text.Contains(a.Title));
        Press(window, "Confirm deletion");
        await Until(() => window.Browse.IsVisible && window.Browse.IsEnabled && !rows.Contains(a), "Remove A");
        await api.LibraryAsync<ChatCreated>("new",
            new { operation_id = Guid.NewGuid(), mode = "private", title = "Offline D" });
        window.Query.Text = "Offline D";
        Press(window, "Search");
        await Until(() => window.Browse.IsEnabled && window.Count.Text.Contains("1 results"), "Filter D");
        var open = Find<Button>(window.Rows).Single(b => b.Content is TextBlock text && text.Text.Contains("Offline D"));
        open.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        await Until(() => window.Protected.IsVisible && window.Input.IsEnabled, "Open Private D");
        connection.HoldPrivate = true;
        window.Input.Text = "Late synthetic reply";
        Press(window, "Send");
        await connection.Received.Task.WaitAsync(TimeSpan.FromSeconds(10));
        app.Chat.Selected = c;
        await Until(() => !app.Chat.Loading, "Open C");
        app.Chat.Draft = "remove this synthetic draft";
        app.Chat.Selected = b;
        await Until(() => !app.Chat.Loading, "Open B");
        app.Chat.Draft = "keep this synthetic draft";
        api.Session.Track(new PendingReply(Guid.NewGuid(), c.Id));
        connection.Offline = true;
        await app.BeatAsync();
        Assert.True(app.IsOffline);
        File.WriteAllText(Path.Combine(directory, "waiting"), "ready");
        for (var i = 0; i < 650 && !File.Exists(Path.Combine(directory, "reconnect")); i++) await Task.Delay(100);
        Assert.True(File.Exists(Path.Combine(directory, "reconnect")), "Android completion");
        Assert.NotNull(api.Session.Pending);
        connection.Offline = false;
        await app.BeatAsync();
        await Until(() => window.Browse.IsVisible && window.Browse.IsEnabled, "Close removed Private thread");
        connection.Release.TrySetResult();
        await connection.Returned.Task.WaitAsync(TimeSpan.FromSeconds(5));
        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
        Assert.Empty(window.Transcript.Text);
        Assert.Empty(window.Mode.Text);
        Assert.Empty(window.Input.Text);
        Assert.False(window.Protected.IsVisible);
        window.Close();
        Assert.False(app.IsOffline);
        Assert.Null(api.Session.Pending);
        Assert.DoesNotContain(rows, r => r.Id == c.Id || r.Id == a.Id);
        Assert.Equal(b.Id, app.Chat.Selected?.Id);
        Assert.Equal("keep this synthetic draft", app.Chat.Draft);
        app.Chat.Selected = c;
        Assert.Empty(app.Chat.Draft);
        await Until(() => !app.Chat.Loading, "Check stale C");
    }

    private static async Task Exercise()
    {
        var profile = Directory.CreateTempSubdirectory("ada-window-");
        var pass = Environment.GetEnvironmentVariable("ADA_JOINT_FIXTURE_PASSWORD");
        var joint = !string.IsNullOrEmpty(pass);
        var app = new AppModel(new PreferenceFile(profile.FullName), "fixture", new Startup(new NoStartup(), "test"));
        var fake = new FakeAda();
        fake.Route = call => call.Path switch
        {
            "/v1/capabilities" => FakeAda.Json("""{"api_version":"v1","authority":"server","chat":true,"streaming":true,"conversation_library":"ada-conversations-v1"}"""),
            "/v1/chat-library/changes" => FakeAda.Json(JsonSerializer.Serialize(new { owner = FakeAda.Owner, changes = Array.Empty<object>() })),
            "/v1/chat-library/search" => FakeAda.Json("""{"protocol":1,"provider":"fake","groups":[],"items":[],"total":0,"cursor":null,"capabilities":{"confirm":true,"private":true,"incognito":true,"preview":true,"sync":true}}"""),
            "/v1/conversations" or "/v1/scopes" => FakeAda.Json("[]"),
            _ => null
        };
        Assert.True(ServerAddress.TryParse("http://127.0.0.1:18423", out var address, out _));
        var connection = new TestConnection();
        using var transport = new AdaHttp(address, connection.Create);
        var api = joint ? new AdaApi(transport, new Session(transport, new MemoryVault())) : fake.Open().Api;
        app.Attach(address, api);
        try
        {
            await app.SignInAsync(address, "synthetic-owner", pass ?? "testing-only");
            Assert.True(api.HasLibrary);
            if (LiveLock && !joint)
            {
                await ObserveWindowsLock(app, api);
                return;
            }
            if (!joint) await VerifyReconciliation(fake, app, api);
            var window = new LibraryWindow(app.Chat, api) { ShowActivated = false, ShowInTaskbar = false, Opacity = 0 };
            window.Show();
            await Until(() => window.Count.Text.Contains("results"), "Library did not load");
            CheckAccessibleLayout(window);
            if (joint)
            {
                if (Environment.GetEnvironmentVariable("ADA_JOINT_SYNC_DIRECTORY") is { } directory)
                {
                    await OfflineExchange(window, app, api, connection, directory);
                    return;
                }
                var group = window.Folders.Items.OfType<Folder>().Single(g => g.Name == "Testing group");
                Assert.True(group.Shared);
                window.Folders.SelectedItem = group;
                await Until(() => window.Browse.IsEnabled && window.GroupName.Text == group.Name, "Android group");
                window.GroupName.Text = "Desktop group";
                Press(window, "Update");
                await Until(() => window.Browse.IsEnabled && window.Folders.SelectedItem is Folder { Name: "Desktop group" }, "Rename");
                window.Folders.SelectedIndex = 0;
                await Until(() => window.Browse.IsEnabled && window.Folders.SelectedIndex == 0, "Unfilter");
                var open = Find<Button>(window.Rows).Single(b => b.Content is TextBlock text && text.Text.Contains("·  private"));
                open.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
                await Until(() => window.Input.IsEnabled && window.Transcript.Text.Contains("synthetic private"), "Read Android turn");
                window.Input.Text = "synthetic desktop";
                Press(window, "Send");
                await Until(() => window.Input.IsEnabled && window.Input.Text == "" && window.Transcript.Text.Contains("synthetic desktop"), "Append desktop turn");
                Press(window, "End conversation");
                await Until(() => window.Browse.IsEnabled, "Exit Private");
                foreach (var title in new[] { "Offline A", "Offline B", "Offline C" })
                    await api.LibraryAsync<ChatCreated>("new", new { operation_id = Guid.NewGuid(), mode = "normal", title });
            }
            Press(window, "Incognito");
            Assert.Contains("Incognito", window.Mode.Text);
            Assert.Empty(window.Transcript.Text);
            window.Input.Text = "temporary unsent";
            using var delayed = new LateStream();
            if (!joint)
            {
                var original = fake.Route;
                fake.Route = call => call.Path == "/v1/chat-library/incognito"
                    ? new HttpResponseMessage { Content = new StreamContent(delayed)
                        { Headers = { ContentType = new("application/x-ndjson") } } }
                    : original(call);
                Press(window, "Send");
                await Until(() => window.Transcript.Text.Contains("partial fixture"), "Partial answer");
            }
            await app.LockAsync(true);
            if (!joint)
            {
                delayed.Finish.TrySetResult();
                await delayed.Delivered.Task.WaitAsync(TimeSpan.FromSeconds(5));
                await Dispatcher.Yield(DispatcherPriority.Background);
            }
            Assert.False(window.IsVisible);
            Assert.Empty(window.Input.Text);
            Assert.Empty(window.Transcript.Text);
            Assert.Empty(window.Mode.Text);
            await app.LockAsync(false);
            Assert.False(window.IsVisible);
            Assert.Null(api.Session.Pending);
        }
        finally
        {
            await app.SignOutAsync();
            File.Delete(Path.Combine(profile.FullName, "settings.json"));
            profile.Delete();
        }
    }
}
