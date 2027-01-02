using System.IO;
using System.Net.Http;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Automation.Peers;
using System.Windows.Automation.Provider;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using Ada.Desktop.Views;
using Page = Ada.Desktop.Models.Page;

namespace Ada.Client.Tests;

/// <summary>Opt-in real WPF journey using scripts/check_windows_fixture.py only.</summary>
internal static class FixtureJourney
{
    private static string Required(string name) =>
        Environment.GetEnvironmentVariable(name) ?? throw new InvalidOperationException(name);

    private static async Task Until(Func<bool> condition, string step)
    {
        for (var i = 0; i < 400 && !condition(); i++) await Task.Delay(30);
        Assert.True(condition(), step);
    }

    private static IEnumerable<T> All<T>(DependencyObject root) where T : DependencyObject
    {
        foreach (var child in LogicalTreeHelper.GetChildren(root).OfType<DependencyObject>())
        {
            if (child is T result) yield return result;
            foreach (var nested in All<T>(child)) yield return nested;
        }
    }

    private static IEnumerable<T> Visuals<T>(DependencyObject root) where T : DependencyObject
    {
        for (int i = 0; i < VisualTreeHelper.GetChildrenCount(root); i++)
        {
            var child = VisualTreeHelper.GetChild(root,i);
            if (child is T item) yield return item;
            foreach (var element in Visuals<T>(child)) yield return element;
        }
    }

    internal static async Task Capture(Window window, string directory, string name, double scale = 1, FrameworkElement? target = null)
    {
        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
        var root = (FrameworkElement)window.Content;
        root.UpdateLayout();
        var bitmap = new RenderTargetBitmap((int)Math.Ceiling(root.ActualWidth * scale), (int)Math.Ceiling(root.ActualHeight * scale),
            96 * scale, 96 * scale, PixelFormats.Pbgra32);
        var background = new DrawingVisual();
        using (var canvas = background.RenderOpen())
            canvas.DrawRectangle(window.Background, null, new Rect(root.RenderSize));
        bitmap.Render(background);
        bitmap.Render(root);
        var png = new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(bitmap));
        using var stream = new FileStream(Path.Combine(directory, name + ".png"), FileMode.CreateNew);
        png.Save(stream);
        if(scale==1 && (name.StartsWith("page-",StringComparison.Ordinal) || name is "choice-diary" or "choice-diary-with-view" or "growth" or "idea" or "answer-tools"))
        {
            await Capture(window,directory,name+"-150",1.5,target);
        }
        if (scale == 2 && Environment.GetEnvironmentVariable("ADA_WPF_LARGE_TEXT") == "1")
            await CheckLargeText(window, root, directory, name + "-text", target);
    }

    // A high DPI bitmap does not exercise font reflow. Override only rendered
    // labels and inputs in this fixture. Remove the override without replacing
    // the binding, style, or Windows accessibility preferences.
    private static async Task CheckLargeText(Window window, FrameworkElement root, string directory, string name, FrameworkElement? target)
    {
        var font = TextBlock.FontSizeProperty;
        var labels = Visuals<FrameworkElement>(root)
            .Where(v => v.IsVisible && (v is TextBox || v is TextBlock label &&
                !label.FontFamily.Source.Contains("Icons", StringComparison.OrdinalIgnoreCase)))
            .Select(v => (View:v, Size:(double)v.GetValue(font), Local:v.ReadLocalValue(font))).ToArray();
        Assert.NotEmpty(labels);
        Assert.All(labels, p => Assert.True(p.Local == DependencyProperty.UnsetValue || p.Local is double));
        try
        {
            // This fixture can be offscreen, where the animation clock may never tick.
            foreach (var (view, size, _) in labels) view.SetValue(font, 2*size);
            Assert.All(labels, p => Assert.Equal(2*p.Size, (double)p.View.GetValue(font)));
            root.UpdateLayout();
            // Reaching the buttons is insufficient if the pinned controls
            // have displaced the entire article or decision history.
            if (window is DemoWindow or HelpWindow)
                Assert.Contains(Visuals<ScrollViewer>(root), v => v.IsVisible &&
                    v.Content is StackPanel && v.ViewportHeight >= 135);
            if (name == "mind-double-text")
                Assert.Contains(Visuals<ScrollViewer>(Visuals<MindView>(root).Single(v => v.IsVisible)),
                    v => v.IsVisible && v.Content is StackPanel && v.ViewportHeight >= 145);
            if (name == "changes-double-text")
                Assert.Contains(Visuals<ScrollViewer>(Visuals<PanelView>(root).Single(v => v.IsVisible)),
                    v => v.IsVisible && v.Content is StackPanel && v.ViewportHeight >= 135);
            if (name == "overnight-double-text" && window.DataContext is AppModel { Status.Details: true })
            {
                var label = Assert.Single(labels.Select(p => p.View).OfType<TextBlock>(), v => v.Text == "Paused");
                Assert.True(label.ActualHeight < 2 * label.FontSize, "The paused status must fit on one line");
            }
            if (window is DemoWindow rover) target = rover.Opening;
            target?.BringIntoView();
            await Capture(window, directory, name);
            if (window is DemoWindow demo)
            {
                var reader = Visuals<ScrollViewer>(root).First(v => v.Content is StackPanel);
                var bounds = demo.Opening.TransformToAncestor(reader).TransformBounds(new Rect(demo.Opening.RenderSize));
                Assert.True(Rect.Intersect(new Rect(reader.RenderSize), bounds).Height >= 24,
                    "The pilot's message must be visible within the reading pane.");
            }
        }
        finally
        {
            foreach (var (view, _, old) in labels)
            {
                if (old == DependencyProperty.UnsetValue) view.ClearValue(font);
                else view.SetValue(font, old);
            }
            root.UpdateLayout();
        }
    }

    internal static async Task CheckAsync(string profile)
    {
        var run = Required("ADA_WINDOWS_FIXTURE_ID");
        var destination = Required("ADA_WPF_FIXTURE_OUTPUT");
        var plan = DesktopLaunch.Parse(["--profile", profile, "--fixture",
            Required("ADA_WPF_FIXTURE_PORT")], run);
        Assert.NotNull(plan);
        Assert.NotNull(plan.Fixture);
        Assert.True(await plan.VerifyAsync(), "Synthetic server identity");
        var hearing=new ScriptedHearing();
        var app = new AppModel(new PreferenceFile(profile, transient: true), profile,
            new Startup(new FixtureStartup(), ""), voice: new SilentPlayer(), hearing: hearing, fixture: plan.Fixture);
            app.TestStorage=Path.Combine(destination,"profile");
        app.Actions.Players=new(new TransportTests.Player());
        app.Actions.Output=new TransportTests.StubOutput();
        var window = new MainWindow(app)
        {
            ShowActivated = false, ShowInTaskbar = false,
            WindowStartupLocation = WindowStartupLocation.Manual,
            Left = -10000, Top = -10000
        };
        window.Show();
        try
        {
            await app.StartAsync();
            await Capture(window, destination, "signed-out");
            var previousChats = new HashSet<Guid>();
            foreach (var owner in new[] { "sam", "casey" })
            {
                app.SignIn.Username = owner;
                All<PasswordBox>(window).Single(box => box.IsVisible).Password = Required("ADA_WINDOWS_TEST_PASSWORD");
                var login = All<Button>(window).Single(b => b.IsVisible && Equals(b.Content, "Sign in"));
                var peer = new ButtonAutomationPeer(login);
                Assert.Equal("Sign in", peer.GetName());
                ((IInvokeProvider)peer.GetPattern(PatternInterface.Invoke)!).Invoke();
                await Until(() => app.Link == Link.Online && !app.SignIn.Working, "Fixture sign-in");
                Assert.Equal(owner, app.OwnerName.ToLowerInvariant());
                Assert.True(app.Chat.Conversations.Count >= 4);
                Assert.False(previousChats.Overlaps(app.Chat.Conversations.Select(row => row.Id)));
                var features = !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("ADA_WPF_FEATURES"));
                Assert.Equal(features, app.Mind.Available);
                if (features && owner == "casey")
                {
                    Assert.True(app.Mind.FreedomOn);
                    Assert.Equal(app.Mind.HasClock ? 1 : 0, app.Mind.State!.Revision);
                }
                if (owner == "sam")
                {
                    // The prompt upgrade belongs to the original chat, even if newer ones were created.
                    app.Chat.Selected=app.Chat.Conversations.Single(x=>x.Title=="A calm Saturday");
                    await Until(()=>!app.Chat.Loading && app.Chat.Title=="A calm Saturday","Original chat");
                    foreach (var row in All<RadioButton>(window).Where(b => b.IsVisible).ToArray())
                    {
                        if (row.Content is not string label || !Enum.TryParse<Page>(label == "Docs" ? "Documents" : label, out var page)) continue;
                        var nav = new RadioButtonAutomationPeer(row);
                        Assert.False(string.IsNullOrWhiteSpace(nav.GetName()));
                        ((ISelectionItemProvider)nav.GetPattern(PatternInterface.SelectionItem)!).Select();
                        await Until(() => app.Page == page, "Navigation " + label);
                        await Task.Delay(300);
                        if (page == Page.Mind)
                        {
                            await CheckMind(app, window, destination);
                        }
                        if (page == Page.Settings && app.Mind.HasClock)
                        {
                            var clock = Assert.Single(Visuals<TextBlock>(window), t => t.Name == "SettingsClock");
                            Assert.True(clock.IsVisible);
                            Assert.Equal(app.Mind.CurrentTimeZone, clock.Text);
                        }
                        await Capture(window, destination, "page-" + page);
                    }
                    app.Page = Page.Chat;
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "said_by"))
                        await CheckOrigin(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "time_sense"))
                        await CheckZone(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "honest_friend"))
                        await CheckReview(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "ideas"))
                        await CheckIdeas(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "goal_coaching_v1"))
                        await CheckCoach(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "status"))
                        await CheckStatus(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "quiet_notices"))
                        await CheckNotices(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "trace"))
                        await CheckDiagnostics(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "moves"))
                        await CheckMoves(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "search"))
                        await CheckFinder(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "edge_panel"))
                        await CheckEdge(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "status"))
                        await CheckHelp(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "scheduling"))
                        await CheckSchedules(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "word_fixes"))
                        await CheckSpelling(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "corrections"))
                        await CheckMeanings(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "dictionary"))
                        await CheckDictionary(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "forget"))
                        await CheckForget(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "memory_changes"))
                        await CheckChanges(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "sureness"))
                        await CheckAge(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "memory_checks"))
                        await CheckRepairs(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "recall"))
                        await CheckRecall(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "night_memory"))
                        await CheckNights(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "memory_test"))
                        await CheckTrials(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "patterns"))
                        await CheckPatterns(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "own_promises"))
                        await CheckOwed(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "style"))
                        await CheckMethods(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "opinions"))
                        await CheckPositions(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "workshop"))
                        await CheckCases(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "workshop"))
                        await CheckCompare(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "workshop"))
                        await CheckMonths(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "background"))
                        await CheckBackground(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "free_memory"))
                        await CheckFreeMemory(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "step_aside"))
                        await CheckBusy(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "voice_ready"))
                        await CheckInterest(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "documents"))
                        await CheckDocuments(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "life"))
                        await CheckLife(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "curiosity_open"))
                        await CheckCuriosity(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "self_study"))
                        await CheckDesk(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "books"))
                        await CheckBooks(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "notebook"))
                        await CheckNotebook(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "look_up"))
                        await CheckLookup(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "followups"))
                        await CheckInvitations(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "diary"))
                        await CheckDiary(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "shelf"))
                        await CheckCreativeShelf(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "drawings"))
                        await CheckDrawing(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "customs"))
                        await CheckCustoms(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "weekly"))
                        await CheckWeekly(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "talk_flow"))
                        await CheckTalkFlow(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "continue_thought"))
                        await CheckContinuing(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "mic_check"))
                        await CheckInputs(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "desktop_wake"))
                        await CheckWake(app, window, destination,hearing);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "commands"))
                        await CheckCommands(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "weather"))
                        await CheckWeather(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "music"))
                        await CheckMusic(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "resume"))
                        await CheckResume(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "routines"))
                        await CheckRoutines(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "growth"))
                        await CheckGrowth(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "recovery"))
                        await CheckRecovery(app, window, destination);
                    if (features && app.Mind.Options.Any(o => o.Option.Feature == "demo"))
                        await CheckRover(app, window, destination);
                    await Capture(window, destination, "normal");
                    window.Width = window.MinWidth;
                    window.Height = window.MinHeight;
                    await Capture(window, destination, "minimum");
                    await Capture(window, destination, "double", 2);
                }
                app.Chat.Draft = "Transient synthetic draft";
                if (app.Finder.Available)
                {
                    app.Finder.Toggle.Execute(null);
                    app.Finder.Query = "synthetic canary";
                }
                previousChats.UnionWith(app.Chat.Conversations.Select(row => row.Id));
                await app.LockAsync(true);
                Assert.Null(app.Chat.NewSpace);
                Assert.Empty(app.Chat.Spaces);
                Assert.Empty(app.Chat.Draft);
                Assert.Empty(app.Chat.Conversations);
                Assert.Empty(app.Chat.Messages);
                Assert.False(app.Mind.Available);
                Assert.Empty(app.Mind.Spaces);
                Assert.Empty(app.Mind.Options);
                Assert.Empty(app.Mind.Decisions);
                Assert.Empty(app.Memory.Origin);
                Assert.Empty(app.Mind.EditZone);
                Assert.False(app.Coach.Offered || app.Coach.IsOpen);
                Assert.Empty(app.Coach.Goal);
                Assert.False(app.Recordings.Active);
                Assert.Empty(app.Weather.Report);
                Assert.False(app.Wake.Requested);Assert.False(app.Wake.Active);
                Assert.False(app.Input.Busy);Assert.Empty(app.Input.Status);
                Assert.Null(app.Panel.Plot);
                Assert.False(app.Follow.Visible); Assert.Empty(app.Follow.Text);
                Assert.Empty(app.Panel.Items);
                Assert.Empty(app.Lexicon.Rows);
                Assert.Empty(app.Meanings.Items);
                Assert.Empty(app.Vocabulary.Marks);
                Assert.Empty(app.Vocabulary.Rows);
                Assert.False(app.Schedules.IsOpen);
                Assert.Empty(app.Schedules.Rows);
                Assert.Empty(app.Finder.Rows);
                Assert.Empty(app.Finder.Query);
                Assert.Empty(app.Moves.Rows);
                Assert.Empty(app.Checkup.Why);
                Assert.False(app.Notices.Visible);
                Assert.Equal(Signal.Locked, app.Status.Current.Signal);
                Assert.Empty(app.Review.Message);
                Assert.Empty(app.Ideas.Line);
                await app.LockAsync(false);
                await app.SignOutAsync();
                Assert.True(app.NeedsSignIn);
            }
        }
        finally { window.Hide(); }
    }

    private static async Task CheckCoach(AppModel app, Window window, string directory)
    {
        var api = app.Api!;
        var mind = app.Mind;
        var today = app.Today;
        var coach = app.Coach;
        var chat = app.Chat;
        var scope = chat.ScopeId!.Value;
        var restart = !directory.EndsWith("fresh", StringComparison.OrdinalIgnoreCase);
        if (!mind.Enabled("goal_coaching_v1", scope))
        {
            app.Page = Page.Mind;
            await Until(() => mind.CanChange, "Consent loaded");
            var row = mind.Options.Single(o => o.Option.Feature == "goal_coaching_v1");
            mind.Toggle.Execute(row);
            await Until(() => mind.CanChange && mind.Enabled("goal_coaching_v1", scope), "Goal permission");
        }
        const string goal = "Read the synthetic geometry lesson";
        app.Page = Page.Today;
        await Until(() => !today.Loading && today.Targets.Any(t => t.Id == scope), "Today ready");
        today.Target = today.Targets.First(t => t.Id == scope);
        if (!restart)
        {
            today.NewTask = goal;
            today.NewIsGoal = true;
            today.Add.Execute(null);
        }
        await Until(() => !today.Loading && today.Groups.SelectMany(group => group.Rows).Any(r => r.Text == goal), "Goal saved");
        var choice = today.Groups.SelectMany(group => group.Rows).Single(r => r.Text == goal);
        Assert.True(choice.CanCoach);
        coach.Open.Execute(choice);
        await Until(() => coach.HasPolicy && coach.Idle, "Goal agreement read");
        if (restart)
        {
            Assert.StartsWith("Held until", coach.Status);
            Assert.True(coach.FeedbackText.Contains("bad timing", StringComparison.Ordinal));
            Assert.Contains(today.Groups.SelectMany(group => group.Rows), r => r.Item.Fields.GoalId == choice.Item.Id);
            await Capture(window, directory, "hold");
            app.Page = Page.Chat;
            return;
        }
        coach.Zone = DateTimeOffset.UtcNow.Hour == 23 ? "Asia/Tokyo" : "UTC";
        coach.Start = "00:00";
        coach.End = "23:59";
        Assert.False(coach.Apply.CanExecute("save"));
        coach.Confirmed = true;
        await Capture(window, directory, "enroll");
        Assert.True(coach.Apply.CanExecute("save"));
        coach.Apply.Execute("save");
        await Until(() => coach.Idle && coach.Enrolled && coach.Apply.CanExecute("ask"), "Enrolled goal");
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Chat ready after enrollment");
        chat.ExtrasVisible = () => app.Page == Page.Chat && window.IsVisible;
        const string opening = "I have ten minutes free.";
        chat.Edit(opening, 0, 0, opening.Length, 'T');
        chat.Send.Execute(null);
        await Until(() => coach.Offered, "One optional line");
        var answer = chat.Messages.Last(m => !m.Mine).Text;
        Assert.DoesNotContain("geometry", answer);
        Assert.Contains("geometry", coach.Line);
        await Capture(window, directory, "coaching");
        var (width, height) = (window.Width, window.Height);
        window.Width = window.MinWidth;
        window.Height = window.MinHeight;
        await Capture(window, directory, "coaching-minimum");
        await Capture(window, directory, "coaching-double", 2);
        window.Width = width;
        window.Height = height;
        await Until(() => coach.Apply.CanExecute("unhelpful"), "Ready for feedback");
        coach.Apply.Execute("unhelpful");
        await Until(() => coach.FeedbackText.Contains("unhelpful") && coach.Apply.CanExecute("bad_timing"), "Report");
        coach.Apply.Execute("bad_timing");
        await Until(() => coach.FeedbackText.Contains("bad timing") && coach.Apply.CanExecute("ask"), "Correct report");
        coach.Apply.Execute("ask");
        await Until(() => coach.Idle && coach.Steps.Length > 0, "First steps");
        coach.Pick.Execute(coach.Steps.First());
        await Until(() => coach.Apply.CanExecute("create"), "Preview step");
        Assert.DoesNotContain(await api.WorkAsync(scope), work => work.Fields.GoalId == choice.Item.Id);
        coach.Apply.Execute("create");
        await Until(() => coach.Idle && coach.Message.StartsWith("Task added"), "Step confirmed");
        Assert.Single(await api.WorkAsync(scope), work => work.Fields.GoalId == choice.Item.Id);
        await Until(() => coach.Apply.CanExecute("not_today"), "Hold available");
        coach.Apply.Execute("not_today");
        await Until(() => !coach.Offered && !coach.HasPending, "Local hold reconciled");
        Assert.Equal("held", (await api.GoalAsync(choice.Item.Id, scope, default)).State);
        Assert.Equal(answer, chat.Messages.Last(m => !m.Mine).Text);
        Assert.Contains((await api.DecisionsAsync(scope, null, default)).Items, e => e.Producer == "goal" && e.Outcome == "rendered");
    }

    private static async Task CheckIdeas(AppModel app, Window window, string directory)
    {
        var mind = app.Mind;
        var chat = app.Chat;
        var scope = chat.ScopeId!.Value;
        var ideas = app.Ideas;
        Assert.False(ideas.Offered);
        if (!directory.EndsWith("fresh", StringComparison.OrdinalIgnoreCase)) return;
        Assert.True(mind.Enabled("ideas", scope));
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Chat for ideas");
        chat.ExtrasVisible = () => app.Page == Page.Chat && window.IsVisible;
        const string text = "I keep hitting a race in a new project and only have ten minutes left.";
        chat.Edit(text, 0, 0, text.Length, 'T');
        chat.Send.Execute(null);
        await Until(() => ideas.Offered, "One idea without a goal");
        Assert.DoesNotContain("threads", chat.Messages.Last(m => !m.Mine).Text);
        ideas.Apply.Execute("why");
        Assert.NotEmpty(ideas.Why);
        await CaptureSizes(window, directory, "idea");
        ideas.Apply.Execute("another");
        await Until(() => ideas.Line.Contains("clock"), "Requested a different method");
        await Until(() => ideas.Apply.CanExecute("bad_timing"), "Timing response");
        ideas.Apply.Execute("bad_timing");
        await Until(() => !ideas.Offered, "Timing acknowledged");
        Assert.Empty(app.Notice);
    }

    private static async Task CaptureSizes(Window window, string directory, string label, FrameworkElement? target = null)
    {
        await Capture(window, directory, label);
        var (width, height) = (window.Width, window.Height);
        window.Width = window.MinWidth;
        window.Height = window.MinHeight;
        if (target != null)
        {
            await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
            target.BringIntoView();
        }
        await Capture(window, directory, label + "-minimum");
        await Capture(window, directory, label + "-double", 2, target);
        window.Width = width;
        window.Height = height;
    }

    private static async Task CheckReview(AppModel app, Window window, string directory)
    {
        var scope = app.Chat.ScopeId!.Value;
        if (!directory.EndsWith("fresh", StringComparison.OrdinalIgnoreCase)) return;
        Assert.True(app.Mind.Enabled("honest_friend", scope));
        app.Page = Page.Chat;
        var chat = app.Chat;
        var review = app.Review;
        chat.ExtrasVisible = () => app.Page == Page.Chat && window.IsVisible;
        await Until(() => !chat.Loading, "Review chat ready");
        const string sample = "I am in immediate danger.";
        chat.Edit(sample, 0, 0, sample.Length, 'T');
        Assert.True(review.Support);
        await CaptureSizes(window, directory, "support");
        review.Close.Execute(null);
        chat.Draft = "";
        const string claim = "Claim: latency is below 20 ms. Evidence: measured latency was 29 ms.";
        chat.Edit(claim, 0, 0, claim.Length, 'T');
        chat.Send.Execute(null);
        await Until(() => review.Available && !app.Busy, "A second look available");
        review.Look.Execute(null);
        await Until(() => review.Shown && review.Look.CanExecute(null), "Assessment");
        Assert.Contains("conflict", review.Title);
        await CaptureSizes(window, directory, "review");
        review.Budget = true;
        review.Look.Execute(null);
        await Until(() => review.Message.Contains("without buying") && review.Look.CanExecute(null), "Budget changes advice");
        Assert.Contains("conflict", review.Title);
        review.Simulation = true;
        review.Look.Execute(null);
        await Until(() => review.Message.Contains("simulation"), "Evidence changes verdict");
        Assert.Contains("establish", review.Title);
        review.Close.Execute(null);
        Assert.Empty(review.Message);
    }

    private static async Task CheckStatus(AppModel app, Window window, string directory)
    {
        var mind = app.Mind;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Ready for status");
        if (!app.Status.Details)
        {
            mind.Toggle.Execute(mind.Options.Single(row => row.Option.Feature == "status"));
            await Until(() => mind.CanChange && app.Status.Details, "Status grant");
        }
        await app.Status.PollAsync(app.Api!);
        Assert.False(app.Status.Current.Active);
        if (mind.HasDecisions)
        {
            var entry = mind.Decisions.First();
            mind.Explain.Execute(entry);
            await Until(() => mind.CanChange && mind.Reason.Length > 0, "Why a visible decision happened");
            Assert.Contains(entry.Source, mind.Reason);
            await CaptureSizes(window, directory, "why");
        }
        app.Page = Page.Chat;
        await Until(() => !app.Chat.Loading, "Chat after status");
        var quick = new QuickWindow(app) { ShowActivated = false, Topmost = false, ShowInTaskbar = false,
            Left = -10000, Top = -10000 };
        quick.Show();
        try
        {
            Assert.Same(app, quick.DataContext);
            var name = app.Status.Current.Accessible;
            foreach (var view in new[] { window, quick })
                Assert.Contains(All<Button>(view), b => b.IsVisible && new ButtonAutomationPeer(b).GetName() == name);
            app.Status.Inspect.Execute(null);
            Assert.Contains(name, app.Notice);
            await Capture(quick, directory, "quick-status");
            KeyOn(quick, Key.F1);
            var help = Assert.Single(quick.OwnedWindows.OfType<HelpWindow>());
            Assert.Equal("quick", Assert.IsType<HelpTopic>(help.Topics.SelectedItem).Key);
            KeyOn(help, Key.Escape);
        }
        finally { app.Notice = ""; quick.Hide(); }
    }

    private sealed class FakeScreen : IScreenState
    {
        public bool? Accepting() => true;
    }

    private static async Task CheckNotices(AppModel app, Window window, string directory)
    {
        if (app.Fixture is null) throw new InvalidOperationException();
        var scope = app.Chat.ScopeId!.Value;
        var mind = app.Mind;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Ready for notice choice");
        if (!mind.Enabled("quiet_notices", scope))
        {
            mind.Toggle.Execute(mind.Options.Single(row => row.Option.Feature == "quiet_notices"));
            await Until(() => mind.CanChange && mind.Enabled("quiet_notices", scope), "Notice feature");
        }
        app.Page = Page.Chat;
        await Until(() => !app.Chat.Loading, "Chat after notice grant");
        var id = app.Chat.Messages.Last(m => !m.Mine).RequestId;
        if (id == Guid.Empty) id = (await app.Api!.HistoryAsync(app.Chat.Selected!.Id)).Last().RequestId;
        var notices = app.Notices;
        notices.Screen = new FakeScreen();
        var old = app.Preferences.Notify;
        app.Update(p => p with { Notify = true });
        var captured = new List<(Card, Func<Task<bool>>)>();
        void Collect(Card item, Func<Task<bool>> click) => captured.Add((item, click));
        notices.Toast += Collect;
        try
        {
            Assert.False(notices.Visible);
            var chat = app.Chat.Selected!.Id;
            Assert.True(notices.Requested(id, scope, NoticeKind.Answer, chat));
            Assert.True(notices.Requested(id, scope, NoticeKind.Answer, chat));
            Assert.True(notices.Visible);
            Assert.Single(captured);
            Assert.Equal("Your answer is ready.", notices.Label);
            await CaptureSizes(window, directory, "notice");
            Assert.True(await captured[0].Item2());
            Assert.False(notices.Visible);
            Assert.True(notices.Requested(Guid.NewGuid(), scope, NoticeKind.Due));
            Assert.False(await captured.Last().Item2());
            Assert.False(notices.Visible);
            Assert.True(notices.Requested(Guid.NewGuid(), scope, NoticeKind.Due));
            notices.Clear();
            Assert.False(await captured.Last().Item2());
        }
        finally
        {
            notices.Toast -= Collect;
            notices.Screen = null;
            app.Update(p => p with { Notify = old });
        }
    }

    private static async Task CheckDiagnostics(AppModel app, Window window, string directory)
    {
        var mind = app.Mind;
        var check = app.Checkup;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Check-up grant ready");
        if (!check.Enabled)
        {
            mind.Toggle.Execute(mind.Options.Single(row => row.Option.Feature == "trace"));
            await Until(() => mind.CanChange && check.Enabled, "Check-up enabled");
        }
        bool backup=mind.Options.Any(x=>x.Option.Feature=="backup_state");
        if(backup) await ToggleGrant(app,"backup_state",mind.State!.ScopeId!.Value);
        app.Page = Page.Settings;
        check.Test.Execute(null);
        await Until(() => !check.Busy && check.Rows.Count == DiagnosticLine.Names.Count, "Each check returned");
        Assert.Equal("fixture", check.Rows.Single(r => r.Component == "model").Code);
        if(backup)Assert.Contains("Rehearsed",check.Rows.Single(r=>r.Component=="backup").Milestones);
        check.Generate.Execute(null);
        await Until(() => !check.Busy && check.Rows.Single(r => r.Component == "model").Code == "fixture_pass", "Scripted provider");
        string? copy = null;
        check.SyntheticCopy = value => copy = value;
        check.Copy.Execute(null);
        Assert.Equal(DiagnosticLine.Report(check.Rows), copy);
        check.SyntheticCopy = null;
        await CaptureSizes(window, directory, "checkup");
        app.Page = Page.Chat;
        var chat = app.Chat;
        await Until(() => !chat.Loading && !app.Busy, "Trace ready");
        const string message = "Describe the shape of a cloud.";
        chat.Edit(message, 0, 0, message.Length, 'T');
        chat.Send.Execute(null);
        await Until(() => !app.Busy && chat.Messages.Any(m => m.Mine && m.Text == message), "Traceable turn");
        var row = chat.Messages.Last(m => !m.Mine);
        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
        Assert.DoesNotContain(Visuals<Button>(window),x=>x.DataContext==row && x.IsVisible && Equals(x.Content,"Why"));
        await InvokeVisible(window,"Why",row);
        await Until(() => check.Why.Length > 0, "Why details");
        Assert.Contains("first text", check.Why);
        Assert.DoesNotContain(row.Text, check.Why);
        await CaptureSizes(window, directory, "explanation");
        check.Close.Execute(null);
    }

    private static async Task CheckMoves(AppModel app, Window window, string directory)
    {
        var scope = app.Mind.State!.ScopeId!.Value;
        var mind = app.Mind;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Move controls");
        if (!mind.Enabled("moves", scope))
        {
            mind.Toggle.Execute(mind.Options.Single(o => o.Option.Feature == "moves"));
            await Until(() => mind.CanChange && mind.Enabled("moves", scope), "Move permission");
        }
        const string name = "Check the synthetic wheel spacing";
        await app.Api!.AddWorkAsync(scope, new WorkFields("task", name));
        var moves = app.Moves;
        app.Page = Page.Today;
        await Until(() => !app.Today.Loading && moves.Visible, "Move queue available");
        if (moves.Rows.All(i => i.Title != name))
        {
            var extra = Assert.Single(moves.Overflow, i => i.Source == "work");
            moves.More.Execute(extra);
            await Until(() => moves.Rows.Any(i => i.Title == name), "Waiting task in overflow");
        }
        var decision = moves.Rows.First(i => i.Title == name);
        Assert.True(moves.Dot);
        decision.Open.Execute(null);
        await Until(() => !moves.Busy && moves.Action == "Mark this task done", "Review task");
        await CaptureSizes(window, directory, "moves");
        moves.Confirm.Execute(null);
        await Until(() => !moves.Busy && !app.Today.Loading && moves.Rows.All(r => r.Item.Target != decision.Item.Target), "Move resolved");
        Assert.Equal("done", (await app.Api.WorkDetailAsync(scope, decision.Item.Target, default)).Fields.Status);
        app.Page = Page.Chat;
        Assert.Empty(moves.Rows);
    }

    private static async Task CheckFinder(AppModel app, Window window, string directory)
    {
        var search = app.Finder;
        var mind = app.Mind;
        var scope = mind.State!.ScopeId!.Value;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Search controls");
        if (!mind.Enabled("search", scope))
        {
            mind.Toggle.Execute(mind.Options.Single(o => o.Option.Feature == "search"));
            await Until(() => mind.CanChange && mind.Enabled("search", scope), "Search enabled");
        }
        app.Page = Page.Chat;
        const string draft = "Keep this unsent";
        app.Chat.Draft = draft;
        var hotkey = window.InputBindings.OfType<KeyBinding>().Single(k => k.Key == Key.K);
        hotkey.Command.Execute(null);
        await Until(() => search.IsOpen && !search.Busy && search.Rows.Any(x => x.Hit != null), "Search recents");
        Assert.Equal(5, search.Rows.Count(x => x.Link != null));
        search.Query = "synthetic private-only";
        await Until(() => !search.Busy, "No Private");
        Assert.DoesNotContain(search.Rows, row => row.Hit != null);
        search.Query = "bread";
        search.Query = "sailboat";
        await Until(() => !search.Busy && search.Rows.Any(x => x.Hit != null), "Search saved events");
        var choice = search.Rows.First(x => x.Hit != null);
        Assert.Contains("sailboat", choice.Name);
        search.Selected = choice;
        await CaptureSizes(window, directory, "finder");
        search.Open.Execute(null);
        await Until(() => search.Reading && !search.Busy, "Read deep passage");
        Assert.Contains("sailboat", Assert.Single(search.Passage, p => p.Chosen).Text);
        Assert.True((await app.Api!.FindAsync(scope, search.Query, ["chat"], 0, choice.Hit!.Id, default)).EventOffset >= 60);
        await Capture(window, directory, "passage");
        search.Dismiss.Execute(null);
        Assert.Empty(search.Passage);
        Assert.Equal(draft, app.Chat.Draft);
        var enabled = app.Settings.Notify;
        search.Toggle.Execute(null);
        search.Query = "Notifications";
        search.Open.Execute(null);
        await Until(() => app.Page == Page.Settings && !search.IsOpen, "Setting navigation");
        Assert.Equal(enabled, app.Settings.Notify);
        app.Page = Page.Chat;
        app.Chat.Draft = "";
    }

    private sealed class SimulatedDisplay : IEdgePlatform, IScreenState
    {
        public bool Free = true;
        public bool Visible = true;
        public bool Collision;
        public bool Protect = true;
        public int Calls;
        public bool Occupied => !Free;
        public bool Register(string? key) => key == null || !Collision;
        public bool Capture(EdgeWindow window, bool hide) { Calls++; return Protect; }
        public bool? Accepting() => Visible;
        public nint Previous() => 9;
        public void Return(nint previous) => Assert.Equal(9, (int)previous);
        public string? Place(EdgeWindow window, string? monitor, bool left, bool folded)
        {
            window.Left = window.Top = -10000;
            window.Width = folded ? 60 : 440;
            window.Height = folded ? 174 : 640;
            return "test-monitor";
        }
    }

    private static async Task CheckEdge(AppModel app, Window window, string directory)
    {
        var mind = app.Mind;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Panel controls");
        if (!app.Edge.Eligible)
        {
            mind.Toggle.Execute(mind.Options.Single(o => o.Option.Feature == "edge_panel"));
            await Until(() => mind.CanChange && app.Edge.Eligible, "Panel permission");
        }
        var sim = new SimulatedDisplay { Collision = true };
        var previous = app.Notices.Screen;
        app.Notices.Screen = sim;
        bool main = false;
        using var panel = new EdgeDock(app, sim, () => main = true);
        Assert.Throws<InvalidOperationException>(() => new EdgeDock(app, sim, () => { }));
        app.Edge.Enabled = true;
        panel.Toggle();
        Assert.True(main);
        Assert.False(panel.Visible);
        sim.Collision = false;
        app.Edge.Key = "Q";
        app.Page = Page.Chat;
        const string text = "Unsent orbit";
        app.Chat.Edit(text, 0, 0, text.Length, 'T');
        app.Chat.Caret = 3;
        app.Chat.Selection = 2;
        app.Chat.Composing = true;
        panel.Toggle();
        Assert.Null(panel.Window);
        app.Chat.Composing = false;
        sim.Protect = false;
        panel.Toggle();
        await Until(() => sim.Calls > 0, "Panel protected");
        Assert.False(panel.Visible);
        sim.Protect = true;
        panel.Toggle();
        await Until(() => panel.Visible, "Open edge");
        var edge = panel.Window!;
        var quick = new QuickWindow(app) { ShowActivated = false, Topmost = false,
            Left = -10000, Top = -10000, ShowInTaskbar = false };
        quick.Show();
        try
        {
            foreach (var target in new Window[] { window, quick, edge })
            {
                var chat = All<ChatView>(target).First(c => c.IsVisible);
                Assert.Same(app.Chat, chat.DataContext);
                var box = All<TextBox>(chat).Single(c => new TextBoxAutomationPeer(c).GetName() == "Message ADA");
                Assert.Equal(text, box.Text);
                chat.FocusComposer();
                Assert.Equal(3, box.SelectionStart);
                Assert.Equal(2, box.SelectionLength);
            }
            await Capture(edge, directory, "panel");
            app.Edge.Fold.Execute(null);
            await Until(() => app.Edge.Folded, "Fold");
            await Capture(edge, directory, "panel-folded");
            Assert.DoesNotContain(All<TextBox>(edge), c => c.IsVisible);
            app.Edge.Fold.Execute(null);
            sim.Visible = false;
            panel.Check();
            Assert.False(panel.Visible);
            Assert.Equal(text, app.Chat.Draft);
            sim.Visible = true;
            panel.Toggle();
            await Until(() => panel.Visible, "Panel after presentation");
            Assert.Same(edge, panel.Window);
            int prior = app.Chat.Messages.Count;
            app.Chat.Send.Execute(null);
            await Until(() => !app.Busy && app.Chat.Messages.Count >= prior + 2, "Single shared exchange");
            Assert.Equal(prior + 2, app.Chat.Messages.Count);
            Assert.Empty(app.Chat.Draft);
            app.Edge.Enabled = false;
            Assert.False(panel.Visible);
        }
        finally
        {
            quick.Hide();
            app.Notices.Screen = previous;
        }
    }

    private static void KeyOn(Window window, Key key)
    {
        var gesture = new KeyEventArgs(Keyboard.PrimaryDevice, PresentationSource.FromVisual(window)!, Environment.TickCount, key)
            { RoutedEvent = Keyboard.PreviewKeyDownEvent };
        window.RaiseEvent(gesture);
        Assert.True(gesture.Handled);
    }

    private static async Task CheckHelp(AppModel app, Window window, string directory)
    {
        app.Page = Page.Settings;
        KeyOn(window, Key.F1);
        var help = Assert.Single(window.OwnedWindows.OfType<HelpWindow>());
        Assert.Same(help, HelpWindow.ShowFor(window, app, "setting.notify"));
        Assert.Equal("setting.notify", Assert.IsType<HelpTopic>(help.Topics.SelectedItem).Key);
        await CaptureSizes(help, directory, "help");
        KeyOn(help, Key.Escape);
        Assert.Empty(window.OwnedWindows.OfType<HelpWindow>());
        var row = app.Help.Topics().Single(x => x.Key == "setting.notify");
        var permissions = app.Help.Topics().Where(x=>x.Key.StartsWith("grant.")).ToDictionary(x=>x.Key);
        if (permissions.TryGetValue("grant.ideas",out var ideas)) Assert.Equal("On", ideas.Default);
        if (permissions.TryGetValue("grant.weather",out var weather)) Assert.Equal("Off", weather.Default);
        if (permissions.TryGetValue("grant.auto_meanings",out var auto))
            Assert.DoesNotContain("auto_meanings", auto.Description);
        var before = app.Chat.Messages.Count;
        app.Chat.Draft = "held synthetic text";
        Assert.False(app.Help.PrepareQuestion(row));
        Assert.Equal("held synthetic text", app.Chat.Draft);
        app.Chat.Draft = "";
        Assert.False(app.Help.PrepareQuestion(row with { Title = "untrusted text" }));
        Assert.True(app.Help.PrepareQuestion(row));
        Assert.Equal("Can you explain “Notifications” in ADA?", app.Chat.Draft);
        Assert.Equal(before, app.Chat.Messages.Count);
        app.Chat.Draft = "";
        app.Help.Acknowledge.Execute(null);
        Assert.False(app.Help.Unread);
        Assert.Contains(app.Help.Topics(), topic => topic.Key == "release");
    }

    private static async Task CheckSchedules(AppModel app, Window window, string directory)
    {
        var chat = app.Chat;
        var mind = app.Mind;
        var api = app.Api!;
        var sid = chat.ScopeId!.Value;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Scheduling grant");
        if (!mind.Enabled("scheduling", sid))
        {
            mind.Toggle.Execute(mind.Options.Single(o => o.Option.Feature == "scheduling"));
            await Until(() => mind.CanChange && mind.Enabled("scheduling", sid), "Scheduling ready");
        }
        app.Page = Page.Today;
        var model = app.Schedules;
        await Until(() => !app.Today.Loading, "Load reminders");
        app.Today.Target = app.Today.Targets.Single(s => s.Id == sid);
        model.Open.Execute(null);
        await Until(() => model.IsOpen && !model.Busy, "Open review");
        if (model.CanEnable)
        {
            model.Act.Execute("enable");
            await Until(() => model.CanEdit && !model.Busy, "Explicit scheduling consent");
        }
        Assert.True(model.CanEdit, model.Note);
        model.Close.Execute(null);
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Direct reminder chat");
        chat.ExtrasVisible = () => app.Page == Page.Chat && window.IsVisible;
        chat.UseMemory = true;
        const string ask = "Remind me to review the saffron diagram in 30 minutes.";
        chat.Edit(ask, 0, 0, ask.Length, 'T');
        chat.Send.Execute(null);
        await Until(() => model.IsOpen && !model.Busy, "Sentence routed to review");
        Assert.True(model.Awaiting, model.Note);
        Assert.Contains("saffron", model.Note);
        Assert.Empty(await api.ScheduledAsync(sid, default));
        await CaptureSizes(window, directory, "sentence");
        model.Act.Execute("back");
        await Until(() => !model.Busy && model.CanEdit, "Edit reminder");
        model.Act.Execute("preview");
        await Until(() => !model.Busy && model.Awaiting, "Recheck");
        model.Act.Execute("confirm");
        await Until(() => !model.Busy, "Confirm and refresh");
        Assert.Contains("Receipt", model.Note);
        var schedule = Assert.Single(model.Rows);
        Assert.Equal(schedule.Item.Id, Assert.Single(await api.ScheduledAsync(sid, default)).Id);
        model.Close.Execute(null);
        Assert.Empty(model.Source);
        app.Page = Page.Today;
        await Until(() => !app.Today.Loading, "Today refreshed");
        model.Open.Execute(null);
        await Until(() => model.IsOpen && !model.Busy && model.Rows.Length > 0, "Reopen active reminder");
        await CaptureSizes(window, directory, "schedules");
        model.Remove.Execute(model.Rows[0]);
        Assert.True(model.Awaiting);
        model.Act.Execute("confirm");
        await Until(() => !model.Busy && model.Rows.Length == 0, "Cancelled once");
        model.Close.Execute(null);
        await CheckCommitment(app, window, directory, sid);
        app.Page = Page.Today;
        await Until(() => !app.Today.Loading, "Today after commitment");
        if (!mind.Enabled("moves", sid) || !mind.Enabled("search", sid)) return;
        var name = "Review the saffron diagram";
        var due = await api.AddWorkAsync(sid, new WorkFields("task", name)
            { DueLocal = DateTime.UtcNow.AddHours(-1).ToString("yyyy-MM-ddTHH:mm", System.Globalization.CultureInfo.InvariantCulture), Timezone = "UTC" });
        await app.Today.LoadAsync();
        var moves = app.Moves;
        var decision = moves.Rows.Single(x => x.Item.Target == due.ItemId);
        decision.Open.Execute(null);
        await Until(() => !moves.Busy && moves.Action.Length > 0, "Read overdue work");
        window.InputBindings.OfType<KeyBinding>().Single(k => k.Key == Key.K).Command.Execute(null);
        var search = app.Finder;
        search.Query = "saffron";
        await Until(() => !search.Busy && search.Rows.Any(x => x.Hit?.Kind == "chat"), "Find original sentence");
        search.Selected = search.Rows.First(x => x.Hit?.Kind == "chat");
        search.Open.Execute(null);
        await Until(() => search.Reading && !search.Busy, "Read original sentence");
        Assert.Contains(ask, Assert.Single(search.Passage, p => p.Chosen).Text);
        search.Dismiss.Execute(null);
        moves.Confirm.Execute(null);
        await Until(() => !moves.Busy && !app.Today.Loading && moves.Rows.All(x => x.Item.Target != due.ItemId), "Resolve after searching");
        Assert.DoesNotContain(app.Today.Groups.SelectMany(g => g.Rows), x => x.Item.Id == due.ItemId && !x.Done);
        app.Page = Page.Chat;
    }

    private static async Task CheckCommitment(AppModel app, Window window, string directory, Guid sid)
    {
        var api = app.Api!;
        var chat = app.Chat;
        var model = app.Schedules;
        var mode = await api.ModeAsync(sid);
        await api.Session.SendAsync<ModePanel>(HttpMethod.Put, $"v1/scopes/{sid:D}/outreach/mode",
            new ModeChange(Guid.NewGuid(), mode.Epoch, mode.Revision, "home", "UTC", 1320, 480, true, false, false, false), default);
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Commitments chat");
        const string promise = "I will call Lee tomorrow.";
        chat.Edit(promise, 0, 0, promise.Length, 'T');
        chat.Send.Execute(null);
        await Until(() => model.IsOpen && !model.Busy, "Tentative promise");
        Assert.True(model.CanSaveTask, model.Note);
        Assert.Contains(promise, model.Source);
        model.Act.Execute("task");
        await Until(() => !model.Busy, "Promise preview");
        Assert.True(model.Awaiting, model.Note);
        await Capture(window, directory, "promise");
        model.Act.Execute("confirm");
        await Until(() => !model.Busy, "Save pinned task");
        Assert.Contains("without a reminder", model.Note);
        Assert.Empty(await api.ScheduledAsync(sid, default));
        model.Close.Execute(null);
        app.Page = Page.Today;
        await Until(() => !app.Today.Loading, "Pinned task in Today");
        var original = app.Today.Groups.SelectMany(g => g.Rows).First(x => x.Text == "call Lee tomorrow" && !x.Done);
        Assert.Single(original.Item.Fields.Pins);
        model.Open.Execute(original);
        await Until(() => model.Bound && !model.Busy, "Linked reminder");
        model.At = DateTime.UtcNow.AddDays(2).ToString("yyyy-MM-dd HH:mm", System.Globalization.CultureInfo.InvariantCulture);
        model.Act.Execute("preview");
        await Until(() => !model.Busy, "Linked preview");
        Assert.True(model.Awaiting, model.Note);
        model.Act.Execute("confirm");
        await Until(() => !model.Busy, "Linked reminder receipt");
        Assert.Contains("confirmed", model.Note);
        var reminder = Assert.Single(model.Rows);
        Assert.Equal(original.Item.Id, reminder.Task?.Id);
        model.Remove.Execute(reminder);
        model.Act.Execute("confirm");
        await Until(() => !model.Busy && model.Rows.Length == 0, "Cancel task reminder");
        model.Close.Execute(null);
        var fresh = await api.WorkDetailAsync(sid, original.Item.Id, default);
        await api.SetWorkStatusAsync(fresh, "done");
    }

    private sealed class SilentPlayer : Ada.Desktop.Voice.IVoice
    {
        public bool Installed=>true;
        private bool first=true;
        public void Speak(string text,CancellationToken stop)
        {
            if(text=="No model was used." && first)
            {
                first=false;
                stop.WaitHandle.WaitOne(TimeSpan.FromSeconds(20));
            }
        }
    }

    private sealed class ScriptedHearing : Ada.Desktop.Voice.IHearing,Ada.Desktop.Voice.IInputTools
    {
        public string? Preferred {get;set;}
        public IReadOnlyList<Ada.Desktop.Voice.CaptureDevice> Devices()=>[new("test-a","Synthetic headset",0),new("test-b","Synthetic array",1)];
        internal bool Wake;
        internal volatile bool Allow;
        internal int Open;
        private sealed class Waiting(ScriptedHearing parent):Ada.Desktop.Voice.IMicrophone
        {
            private readonly InputTests.Samples source=new();
            private volatile bool closed;
            public float[]? Next(int ms)
            {
                for(int i=0;i<ms/10 && !closed && !parent.Allow;i++)Thread.Sleep(10);
                return closed || !parent.Allow?null:source.Next(ms);
            }
            public void Dispose()
            {
                if(closed)return;
                closed=true;
                Interlocked.Decrement(ref parent.Open);
                source.Dispose();
            }
        }
        public Ada.Desktop.Voice.IMicrophone OpenInput(string? id)
        {
            if(!Wake)return new InputTests.Samples();
            Interlocked.Increment(ref Open);
            return new Waiting(this);
        }
        public string Recognize(float[] sound)=>Wake?"Hey Ada, what is gravity?":Ada.Desktop.Voice.Calibration.Sentence;
        public bool Installed => true;
        public string Listen(IProgress<string> words, int longest, CancellationToken finish, CancellationToken drop)
        {
            words.Report("I met");
            return "I met Katherine today.";
        }
    }

    private static async Task CheckSpelling(AppModel app, Window window, string directory)
    {
        var sid = app.Chat.ScopeId!.Value;
        var mind = app.Mind;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Spelling controls");
        if (!mind.Enabled("word_fixes", sid))
        {
            mind.Toggle.Execute(mind.Options.Single(o => o.Option.Feature == "word_fixes"));
            await Until(() => mind.CanChange && mind.Enabled("word_fixes", sid), "Spellings on");
        }
        var chat = app.Chat;
        chat.ExtrasVisible = () => app.Page == Page.Chat && window.IsVisible;
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Chat for dictation");
        chat.UseMemory = true;
        chat.Draft = "";
        var words = app.Vocabulary;
        await app.Listener.ListenAsync();
        Assert.Equal("I met Katherine today.", chat.Draft);
        chat.Edit("I met Catherine today.", 6, 1, 1, 'T');
        chat.ReviewVoice.Execute(null);
        chat.Send.Execute(null);
        await Until(() => !app.Busy && words.Offered, "Spelling review");
        Assert.Empty((await app.Api!.WordsAsync(sid, default)).Items);
        await Capture(window, directory, "word-review");
        words.Decide.Execute("accept");
        await Until(() => !words.Offered, "Accepted spelling");
        Assert.True(Assert.Single((await app.Api.WordsAsync(sid, default)).Items).Active);
        const string prefix = "Katherine stays typed.";
        chat.Edit(prefix, 0, 0, prefix.Length, 'T');
        await app.Listener.ListenAsync();
        Assert.Equal(prefix + " I met Catherine today.",chat.Draft);
        var mark = Assert.Single(words.Marks);
        Assert.Equal("Katherine", mark.Heard);
        await CaptureSizes(window, directory, "word-revert");
        words.Revert.Execute(mark);
        Assert.Equal(prefix + " I met Katherine today.",chat.Draft);
        Assert.Empty(words.Marks);
        chat.Draft = "";
        app.Page = Page.Memory;
        await Until(() => !app.Memory.Loading, "Memory for word rules");
        app.Memory.Space = app.Memory.Spaces.Single(s => s.Id == sid);
        await Until(() => !app.Memory.Loading, "Scoped memory");
        words.Load.Execute(null);
        await Until(() => words.Listed, "Show word list");
        words.Remove.Execute(Assert.Single(words.Rows));
        await Until(() => words.Listed && words.Rows.Length == 0, "Removed rule");
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Chat after word removal");
        await app.Listener.ListenAsync();
        Assert.Equal("I met Katherine today.",chat.Draft);
        Assert.Empty(words.Marks);
        chat.Draft = "";
    }

    private static async Task CheckMeanings(AppModel app, Window window, string directory)
    {
        var sid = app.Chat.ScopeId!.Value;
        var mind = app.Mind;
        var chat = app.Chat;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Meaning controls");
        if (!mind.Enabled("corrections", sid))
        {
            mind.Toggle.Execute(mind.Options.Single(o => o.Option.Feature == "corrections"));
            await Until(() => mind.CanChange && mind.Enabled("corrections", sid), "Meaning review");
        }
        // Check the new default, then deliberately exercise review before approval.
        var autoAvailable = mind.Options.Any(row => row.Option.Feature == "auto_meanings");
        if (autoAvailable)
        {
            Assert.True(mind.Enabled("auto_meanings",sid));
            await ToggleGrant(app,"auto_meanings",sid,false);
        }
        Assert.False(mind.Enabled("auto_meanings",sid));
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Chat for corrections");
        chat.ExtrasVisible = () => app.Page == Page.Chat && window.IsVisible;
        chat.UseMemory = true;
        var m = app.Meanings;
        async Task Speak(string text)
        {
            chat.Edit(text,0,0,text.Length,'T');
            chat.Send.Execute(null);
            await Until(() => !app.Busy && m.Visible, "Correction available");
        }
        await Speak("When I say KF, I mean Kalman filter.");
        Assert.True(m.Selected!.Proposed);
        Assert.Equal("KF", m.Selected.Term);
        await CaptureSizes(window, directory, "meaning");
        m.Act.Execute("approve");
        await Until(() => !m.Busy && m.Selected?.Active == true,"Approved meaning");
        m.RetryAnswer.Execute(null);
        Assert.Contains("Kalman filter", chat.Draft);
        chat.Draft = "";
        app.Page = Page.Memory;
        await Until(() => !app.Memory.Loading, "Rule library ready");
        app.Memory.Space = app.Memory.Spaces.Single(s => s.Id == sid);
        await Until(() => !app.Memory.Loading, "Correct space");
        m.Load.Execute(null);
        await Until(() => m.Selected?.Active == true, "Scoped meanings");
        m.Act.Execute("wrong");
        await Until(() => m.Selected?.Wrong == 1 && !m.Busy,"Report misunderstanding");
        m.Act.Execute("retract");
        await Until(() => m.Selected?.Wrong == 0 && !m.Busy,"Retract");
        m.Act.Execute("pause");
        await Until(() => m.Selected?.Paused == true && !m.Busy,"Pause definition");
        await CaptureSizes(window, directory, "meanings");
        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
        window.UpdateLayout();
        Assert.NotNull(m.Selected);
        var row = Visuals<Button>(window).Single(b => b.IsVisible && b.Command == m.Choose);
        Assert.Equal(m.Selected.Label,row.Content);
        Assert.True(row.IsEnabled);
        row.RaiseEvent(new RoutedEventArgs(Button.ClickEvent));
        m.Act.Execute("remove");
        await Until(() => m.Items.Length == 0 && !m.Busy,"Removed meaning");
        Assert.Empty((await app.Api!.MeaningsAsync(sid,default)).Items);
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Chat after meanings");
        var before = await app.Api.StyleAsync(chat.Selected!.Id,default);
        await Speak("Please be more formal.");
        Assert.True(m.ReviewingStyle);
        m.Close.Execute(null);
        Assert.Equal(before, await app.Api.StyleAsync(chat.Selected!.Id,default));
        if (autoAvailable) await ToggleGrant(app,"auto_meanings",sid);
        app.Page = Page.Chat;
        await Until(() => !chat.Loading, "Chat after restoring automatic meanings");
    }

    private static async Task ToggleGrant(AppModel app, string key, Guid sid, bool on=true)
    {
        app.Page=Page.Mind;
        var mind=app.Mind;
        await Until(()=>mind.CanChange && mind.State!.ScopeId==sid, "Consent · "+key);
        OptionRow Current()=>mind.Options.Single(o=>o.Option.Feature==key);
        if(Current().Option.Enabled!=on)
        {
            // A preceding async Toggle can still own CanExecute after its state has arrived.
            await Until(()=>mind.CanChange && mind.Toggle.CanExecute(Current()),"Toggle available · "+key);
            var row=Current();
            if(row.Option.Enabled!=on)mind.Toggle.Execute(row);
        }
        await Until(()=>mind.CanChange && mind.Enabled(key,sid)==on, "Changed · "+key);
    }

    private static async Task InvokeVisible(Window window, string label, object? context=null)
    {
        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
        // A model notification can precede the ItemsControl containers it creates.
        // Wait for the actual button and still require exactly one enabled target.
        Button? Find()
        {
            window.UpdateLayout();
            return Visuals<Button>(window).SingleOrDefault(b=>b.IsVisible && Equals(b.Content,label) &&
                (context==null || b.DataContext==context));
        }
        if(Find()==null)
        {
            // Expand the same keyboard-accessible disclosure the owner uses.
            var fold=Visuals<Expander>(window).FirstOrDefault(x=>x.IsVisible && !x.IsExpanded &&
                All<Button>(x).Any(b=>Equals(b.Content,label) && (context==null || b.DataContext==context)));
            if(fold!=null)
            {
                var disclosure=new ExpanderAutomationPeer(fold);
                ((IExpandCollapseProvider)disclosure.GetPattern(PatternInterface.ExpandCollapse)!).Expand();
                await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
            }
            if(label is "Review this chat" or "Overnight review")
            {
                var toggle=Visuals<System.Windows.Controls.Primitives.ToggleButton>(window).Single(x=>x.IsVisible && x.Name=="ChatTools");
                if(toggle.IsChecked!=true)
                    ((IToggleProvider)new ToggleButtonAutomationPeer(toggle).GetPattern(PatternInterface.Toggle)!).Toggle();
                await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
            }
        }
        Button? button=Find();
        for(int i=0;button==null && i<60;i++)
        {
            await Task.Delay(25);
            button=Find();
        }
        var host=window.DataContext as AppModel;
        Assert.True(button!=null,$"Missing {label} · page={host?.Page}, online={host?.Link}, " +
            $"panel={host?.Panel.Visible}, rows={host?.Panel.Items.Length}, busy={host?.Panel.Busy}");
        button.BringIntoView();
        Assert.True(button.IsTabStop);
        Assert.True(button.IsEnabled);
        var peer=new ButtonAutomationPeer(button);
        Assert.Equal(label,peer.GetName());
        ((IInvokeProvider)peer.GetPattern(PatternInterface.Invoke)!).Invoke();
        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
    }

    private static async Task CheckDictionary(AppModel app, Window window, string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        var lex=app.Lexicon;
        await ToggleGrant(app,"dictionary",sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Chat definitions");
        chat.ExtrasVisible=()=>app.Page==Page.Chat && window.IsVisible;
        chat.UseMemory=true;
        string code=directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase)?"KFD":"KFE";
        string ask="Can you tune my "+code+"?";
        chat.Edit(ask,0,0,ask.Length,'T');
        chat.Send.Execute(null);
        await Until(()=>lex.Asking,"Clarification");
        await InvokeVisible(window,"Define term",lex);
        await Until(()=>lex.Visible && lex.Written==code,"Term editor");
        lex.Meaning="Kalman filter design";
        lex.Heard="kay eff dee";
        await InvokeVisible(window,"Preview term",lex);
        await Until(()=>lex.Reviewing && !lex.Busy,"Preview in chat");
        Assert.Contains("Kalman",lex.Review);
        await InvokeVisible(window,"Confirm preview",lex);
        await Until(()=>!lex.Visible,"Save in chat");
        Assert.Contains(chat.Messages,item=>item.Mine && item.Text==ask);
        app.Page=Page.Memory;
        await Until(()=>!app.Memory.Loading,"Words in Memory");
        app.Memory.Space=app.Memory.Spaces.Single(x=>x.Id==sid);
        await Until(()=>!app.Memory.Loading,"Dictionary scope");
        await InvokeVisible(window,"Words");
        await Until(()=>lex.Visible,"Open dictionary");
        var term=lex.Rows.Single(r=>r.Entry.Term==code && r.Entry.Manual);
        Assert.True(term.Editable);
        term.Selected=true;
        lex.FileName=Path.Combine(directory,"fictional.tsv");
        await InvokeVisible(window,"Preview export",lex);
        await Until(()=>lex.Reviewing,"Readable export warning");
        Assert.Contains("Readable",lex.Note);
        Assert.False(File.Exists(lex.FileName));
        await CaptureSizes(window,directory,"dictionary-export");
        await InvokeVisible(window,"Confirm preview",lex);
        await Until(()=>!lex.Busy && File.Exists(lex.FileName),"File exported");
        Assert.Equal(term.Entry.Entry,Assert.Single(TermFile.Read(lex.FileName)));
        lex.Edit.Execute(lex.Rows.Single(x=>x.Entry.Id==term.Entry.Id));
        lex.Act.Execute("remove");
        await Until(()=>lex.Reviewing && !lex.Busy,"Removal review");
        lex.Act.Execute("confirm");
        await Until(()=>!lex.Busy && !lex.Reviewing && !lex.Rows.Any(x=>x.Entry.Id==term.Entry.Id),"Removed");
        lex.Act.Execute("import");
        await Until(()=>!lex.Busy && lex.Reviewing,"Import review");
        lex.Act.Execute("confirm");
        await Until(()=>!lex.Busy && lex.Rows.Any(x=>x.Entry.Origin=="import" && x.Entry.Term==code),"Round trip");
        var restored=lex.Rows.Single(r=>r.Entry.Term==code && r.Entry.Origin=="import");
        Assert.Equal(term.Entry.Entry,restored.Entry.Entry);
        await CaptureSizes(window,directory,"dictionary");
        lex.Edit.Execute(restored);
        lex.Act.Execute("remove");
        await Until(()=>lex.Reviewing && !lex.Busy,"Removal after import");
        lex.Act.Execute("confirm");
        await Until(()=>!lex.Reviewing && !lex.Busy,"Confirmed removal");
        await ToggleGrant(app,"dictionary",sid,false);
        Assert.Empty(lex.Rows);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Return to chat");
        lex.Open.Execute(null);
        Assert.False(lex.Visible);
    }

    private static async Task SelectMemory(AppModel app, Guid sid)
    {
        app.Page=Page.Memory;
        await Until(()=>!app.Memory.Loading,"Memory available");
        app.Memory.Space=app.Memory.Spaces.Single(x=>x.Id==sid);
        await Until(()=>!app.Memory.Loading && app.Memory.Space?.Id==sid,"Scoped facts");
    }

    private static async Task PanelReady(AppModel app,string title)
    {
        try
        {
            await Until(()=>app.Panel.Visible && !app.Panel.Busy && app.Panel.Title==title,"Review · "+title);
        }
        catch (Xunit.Sdk.XunitException)
        {
            Assert.Fail($"Review · {title}, visible={app.Panel.Visible}, busy={app.Panel.Busy}, " +
                $"notice={app.HasNotice}, input rejected={app.Notice.StartsWith("Select an exact public topic")}, " +
                $"space required={app.Notice.StartsWith("Select one space")}, busy={app.Busy}");
        }
    }

    private static async Task CheckForget(AppModel app, Window window, string directory)
    {
        Guid sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"forget",sid);
        await SelectMemory(app,sid);
        var fact=app.Memory.Facts.First(x=>x.ScopeId==sid);
        await InvokeVisible(window,"Forget this",fact);
        await PanelReady(app,"Forget this memory?");
        await CaptureSizes(window,directory,"forget-preview");
        await InvokeVisible(window,"Hide now and erase after 30 days");
        await Until(()=>!app.Panel.Visible && !app.Memory.Loading && app.Memory.Facts.All(x=>x.Id!=fact.Id),"Fact hidden");
        await Until(()=>app.Memory.Facts.Count>0 && !app.Memory.Loading,"Remaining memory");
        Assert.DoesNotContain(await app.Api!.ClaimsAsync(sid),r=>r.Id==fact.Id);
        await InvokeVisible(window,"Recently forgotten");
        await PanelReady(app,"Recently forgotten");
        Assert.Contains(app.Panel.Items,x=>x.Title.Contains(fact.Value));
        await CaptureSizes(window,directory,"forgotten");
        await InvokeVisible(window,"Restore",app.Panel.Items.Single(i=>i.Title.Contains(fact.Value)).Actions.Single(a=>a.Label=="Restore"));
        await PanelReady(app,"Restore this memory?");
        await InvokeVisible(window,"Confirm restore");
        await Until(()=>!app.Panel.Visible && !app.Memory.Loading && app.Memory.Facts.Any(x=>x.Id==fact.Id),"Fact restored");
        Assert.DoesNotContain((await app.Api.ForgottenAsync(sid, default)).Items,x=>x.Id==fact.Id);
        await ToggleGrant(app,"forget",sid,false);
        Assert.Empty(app.Panel.Items);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"Chat ready");
    }

    private static async Task<Guid> AddTestFact(AppModel app,Guid sid,string topic,string value)
    {
        var session=app.Api!.Session;
        string text="I prefer "+value+".";
        var note=await session.SendAsync<JsonObject>(HttpMethod.Post,$"v1/scopes/{sid}/notes",new{sourceId=Guid.NewGuid(),content=text},default);
        var id=Guid.NewGuid();
        await session.SendAsync<JsonObject>(HttpMethod.Post,$"v1/scopes/{sid}/claims",new{claimId=id,subject="user",
            predicate=topic,value,kind="preference",sourceVersionId=note["id"]!.GetValue<string>(),spanStart=0,spanEnd=text.Length},default);
        return id;
    }

    private static async Task CheckChanges(AppModel app,Window window,string directory)
    {
        Guid sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"forget",sid);
        await ToggleGrant(app,"memory_changes",sid);
        string value="Willow "+Guid.NewGuid().ToString("N")[..8];
        var k=await AddTestFact(app,sid,"test_choice_"+value[^8..],value);
        await SelectMemory(app,sid);
        await InvokeVisible(window,"What changed");
        await PanelReady(app,"What changed");
        var entry=app.Panel.Items.Single(x=>x.Detail.Contains(value));
        await CaptureSizes(window,directory,"changes");
        await InvokeVisible(window,"Review undo",entry.Actions.Single());
        await PanelReady(app,"Undo this change?");
        await InvokeVisible(window,"Confirm undo");
        await Until(()=>!app.Panel.Visible && !app.Memory.Loading && app.Memory.Facts.All(x=>x.Id!=k),"Addition undone");
        await Until(()=>app.Memory.Facts.Count>0 && !app.Memory.Loading,"Remaining facts");
        Assert.DoesNotContain(await app.Api!.ClaimsAsync(sid),x=>x.Id==k);
        await InvokeVisible(window,"Recently forgotten");
        await PanelReady(app,"Recently forgotten");
        await InvokeVisible(window,"Restore",app.Panel.Items.Single(i=>i.Title.Contains(value)).Actions.Single(a=>a.Label=="Restore"));
        await PanelReady(app,"Restore this memory?");
        await InvokeVisible(window,"Confirm restore");
        await Until(()=>!app.Panel.Visible && !app.Memory.Loading && app.Memory.Facts.Any(x=>x.Id==k),"Reversed fact restored");
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"Chat ready");
        await InvokeVisible(window,"Review this chat");
        await PanelReady(app,"Review this chat");
        Assert.DoesNotContain(app.Panel.Items,x=>x.Detail.Contains(value));
        app.Panel.Clear();
        await ToggleGrant(app,"memory_changes",sid,false);
        await ToggleGrant(app,"forget",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"Chat ready");
    }

    private static async Task CheckAge(AppModel app, Window window, string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        await ToggleGrant(app,"forget",sid);
        await ToggleGrant(app,"sureness",sid);
        await SelectMemory(app,sid);
        var fact=app.Memory.Facts.First(x=>x.ScopeId==sid);
        await InvokeVisible(window,"Source age",fact);
        await PanelReady(app,"Source age");
        Assert.Contains(fact.Quote,app.Panel.Items.Single().Detail);
        await InvokeVisible(window,"Still true");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(x=>x.Title.StartsWith("confirmed")),"Owner confirmed");
        await CaptureSizes(window,directory,"source-age");
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading && chat.Messages.Any(m=>!m.Mine && m.State==RowState.Settled),"Saved answer");
        await InvokeVisible(window,"How sure",chat.Messages.Last(x=>!x.Mine && x.State==RowState.Settled));
        await PanelReady(app,"How do you know?");
        app.Panel.Clear();
        if(chat.Messages.Last() is {Mine:false,State:RowState.Settled})
        {
            chat.UseMemory=true;
            chat.Draft="";
            const string question="Where did you get that?";
            int count=chat.Messages.Count;
            chat.Edit(question,0,0,question.Length,'T');
            chat.Send.Execute(null);
            await PanelReady(app,"How do you know?");
            Assert.Equal(count,chat.Messages.Count);
            app.Panel.Clear();
        }
        await ToggleGrant(app,"sureness",sid,false);
        await ToggleGrant(app,"forget",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Chat ready");
    }

    private static async Task CheckRepairs(AppModel app, Window window,string directory)
    {
        Guid sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"forget",sid);
        await ToggleGrant(app,"memory_changes",sid);
        await ToggleGrant(app,"memory_checks",sid);
        string marker=Guid.NewGuid().ToString("N")[..7];
        var id=await AddTestFact(app,sid,"test_date_"+marker,"2032-02-31 "+marker);
        await SelectMemory(app,sid);
        await InvokeVisible(window,"Small repairs");
        await PanelReady(app,"Small repairs");
        await InvokeVisible(window,"Check memories");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(x=>x.Detail.Contains(marker)),"Invalid date discovered");
        var entry=app.Panel.Items.Single(x=>x.Detail.Contains(marker));
        await CaptureSizes(window,directory,"repairs");
        await InvokeVisible(window,"Review hiding 1",entry.Actions[0]);
        await PanelReady(app,"Hide this fact?");
        await InvokeVisible(window,"Back");
        await PanelReady(app,"Small repairs");
        var current=app.Panel.Items.Single(x=>x.Detail.Contains(marker));
        await InvokeVisible(window,"Dismiss finding",current.Actions.Last());
        await Until(()=>!app.Panel.Busy && app.Panel.Items.All(x=>!x.Detail.Contains(marker)),"Dismissed");
        Assert.Contains(await app.Api!.ClaimsAsync(sid),x=>x.Id==id);
        await ToggleGrant(app,"memory_checks",sid,false);
        await ToggleGrant(app,"memory_changes",sid,false);
        await ToggleGrant(app,"forget",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"Chat ready");
    }

    private static async Task CheckRecall(AppModel app, Window window,string directory)
    {
        Guid sid=app.Chat.ScopeId!.Value;
        foreach(var name in new[]{"said_by","forget","sureness","recall","recall_sleep","recall_link"})
            await ToggleGrant(app,name,sid);
        var id=await AddTestFact(app,sid,"palette_"+Guid.NewGuid().ToString("N")[..5],"indigo");
        await SelectMemory(app,sid);
        await InvokeVisible(window,"Recall",app.Memory.Facts.Single(x=>x.Id==id));
        await PanelReady(app,"Recall");
        async Task Check(string label,string expected)
        {
            await InvokeVisible(window,label);
            await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Title.StartsWith(expected)),expected);
        }
        await Check("Pin","Pinned");
        await CaptureSizes(window,directory,"recall");
        await Check("Unpin","Ordinary priority");
        await Check("Lower priority","Lower priority");
        await Check("Wake","Ordinary priority");
        foreach(var name in new[]{"recall_link","recall_sleep","recall","sureness","forget"})
            await ToggleGrant(app,name,sid,false);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"Chat ready");
    }

    private static async Task CheckNights(AppModel app, Window window,string directory)
    {
        var chat=app.Chat;
        var api=app.Api!;
        var sid=chat.ScopeId!.Value;
        string color=directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase)?"lilac":"saffron";
        var selected=await api.CreateAsync("Quiet review "+color,sid);
        foreach(var grant in new[]{"said_by","word_fixes","forget","memory_changes","night_memory","auto_memory"})
            await ToggleGrant(app,grant,sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Night selection");
        await chat.LoadAsync();
        chat.Selected=chat.Conversations.Single(x=>x.Id==selected.Id);
        await Until(()=>!chat.Loading && chat.Selected?.Id==selected.Id,"Night chat");
        chat.UseMemory=true;
        chat.Draft="";
        string line="My favorite color is "+color+".";
        chat.Edit(line,0,0,line.Length,'T');
        chat.Send.Execute(null);
        await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="" && chat.Messages.Count>=2,"Test fact sent");
        await chat.AfterReply.WaitAsync(TimeSpan.FromSeconds(15));
        var message=(await api.HistoryAsync(selected.Id)).Single(e=>e.Content==line && e.Role=="user");
        Assert.True((await api.OriginsAsync(message.Id,default)).Spans.Single().Eligible);
        await InvokeVisible(window,"Overnight review");
        await PanelReady(app,"Overnight review");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Title=="Included"),"Included by default");
        await InvokeVisible(window,"Exclude this chat");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Title=="Excluded"),"Excluded this chat");
        await InvokeVisible(window,"Include this chat");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Title=="Included"),"Selected chat consent");
        await SelectMemory(app,sid);
        await InvokeVisible(window,"Memory review");
        await PanelReady(app,"Memory review");
        // With ordinary chats included, the oldest unread exchange may precede this one
        // on restart. Only proceed past a confirmed, successful cycle.
        for (int batch=0; batch<8; batch++)
        {
            var before=app.Panel.Items;
            await InvokeVisible(window,"Review next batch");
            // Match the 45 s write timeout in NightsAsync, including a populated space.
            bool Pending()=>app.Panel.Visible && (app.Panel.Busy || ReferenceEquals(before,app.Panel.Items));
            for(int tick=0; tick<1500 && Pending(); tick++)await Task.Delay(30);
            Assert.False(Pending(),$"Night batch {batch+1} stalled · busy={app.Panel.Busy}, " +
                $"online={app.Link==Link.Online}, notice={app.HasNotice}, rows={app.Panel.Items.Length}");
            Assert.True(app.Panel.Visible,$"Night panel closed · online={app.Link==Link.Online}, notice={app.HasNotice}");
            if(app.Panel.Items.Any(i=>i.Detail.Contains(line))) break;
            Assert.StartsWith("Batch reviewed.",app.Panel.Items.First().Detail);
        }
        Assert.Contains(app.Panel.Items,i=>i.Detail.Contains(line));
        await CaptureSizes(window,directory,"night");
        await InvokeVisible(window,"Review undo night");
        await PanelReady(app,"Undo saved facts?");
        Assert.Contains(app.Panel.Items,x=>x.Detail==line);
        await InvokeVisible(window,"Hide listed facts and erase after 30 days");
        await Until(()=>!app.Panel.Visible && !app.Memory.Loading,"Night review closed");
        Assert.DoesNotContain(await api.ClaimsAsync(sid),c=>c.Value==color);
        foreach(var grant in new[]{"auto_memory","night_memory","memory_changes","forget","word_fixes"})
            await ToggleGrant(app,grant,sid,false);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"After night");
    }

    private static async Task CheckTrials(AppModel app, Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        foreach(var name in new[]{"forget","sureness","memory_test"})await ToggleGrant(app,name,sid);
        await SelectMemory(app,sid);
        var fact=app.Memory.Facts.Single(x=>x.ScopeId==sid && x.Predicate=="favourite tea");
        await InvokeVisible(window,"Test recall",fact);
        await PanelReady(app,"Check this memory?");
        Assert.Contains(fact.Value,app.Panel.Items.Single().Title);
        await CaptureSizes(window,directory,"test-question");
        await InvokeVisible(window,"Confirm question and answer");
        await PanelReady(app,"Memory checks");
        Assert.Contains("No result",app.Panel.Items.Single().Detail);
        app.Page=Page.Mind;
        await Until(()=>app.Mind.CanChange && app.Mind.State?.ScopeId==sid,"Recall space");
        await InvokeVisible(window,"Memory checks");
        await PanelReady(app,"Memory checks");
        await InvokeVisible(window,"Check now");
        await Until(()=>!app.Panel.Busy && (!app.Panel.Visible ||
            app.Panel.Items.Any(i=>i.Detail.Contains("Last check"))),"Recall check settled");
        Assert.True(app.Panel.Visible,$"Recall panel closed · notice={app.HasNotice}, online={app.Link==Link.Online}");
        Assert.Contains("Correct answer and source",Assert.Single(app.Panel.Items).Detail);
        await CaptureSizes(window,directory,"memory-tests");
        await InvokeVisible(window,"Inspect nights");
        await PanelReady(app,"Recall history");
        Assert.Equal(15,app.Panel.Items.Length);
        await CaptureSizes(window,directory,"test-nights");
        await InvokeVisible(window,"Back");
        await PanelReady(app,"Memory checks");
        await InvokeVisible(window,"Retire question");
        await PanelReady(app,"Retire this question?");
        await InvokeVisible(window,"Remove question and checks");
        await PanelReady(app,"Memory checks");
        Assert.Empty(app.Panel.Items);
        await ToggleGrant(app,"memory_test",sid,false);
        Assert.False(app.Panel.Visible);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"After recall");
    }

    private static async Task CheckPatterns(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var api=app.Api!;
        var sid=chat.ScopeId!.Value;
        foreach(var key in new[]{"said_by","word_fixes","forget","memory_changes","night_memory","time_sense","patterns"})
            await ToggleGrant(app,key,sid);
        bool fresh=directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase);
        if(fresh)
        {
            var selected=await api.CreateAsync("Goals over time",sid);
            app.Page=Page.Chat;
            await Until(()=>!chat.Loading,"Goal source");
            await chat.LoadAsync();
            chat.Selected=chat.Conversations.Single(x=>x.Id==selected.Id);
            await Until(()=>!chat.Loading && chat.Selected?.Id==selected.Id,"Goal chat");
            chat.UseMemory=true;
            foreach(var text in new[]{"I want to learn navigation.","I aim to study navigation."})
            {
                var before=chat.Messages.Count;
                chat.Draft="";
                chat.Edit(text,0,0,text.Length,'T');
                await Until(()=>chat.Send.CanExecute(null),"Goal observation ready");
                chat.Send.Execute(null);
                try
                {
                    await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="" &&
                        chat.Messages.Count>=before+2,"Goal observation");
                }
                catch(Xunit.Sdk.XunitException)
                {
                    Assert.Fail($"Goal observation · link={app.Link} before={before} now={chat.Messages.Count} " +
                        $"busy={app.Busy} loading={chat.Loading} duplicate={chat.CheckDuplicate} " +
                        $"unsent={chat.Draft.Length>0} state={chat.Messages.LastOrDefault()?.State}");
                }
                Assert.Equal(RowState.Settled,chat.Messages.Last().State);
                await chat.AfterReply.WaitAsync(TimeSpan.FromSeconds(15));
            }
            var state=await api.FeaturesAsync(sid,default);
            var data=await api.NightsAsync(state,sid,default,chat:selected.Id);
            await api.NightsAsync(state,sid,default,"allow",chat:selected.Id,stamp:data.Stamp);
            for(int i=0;i<2;i++)Assert.Equal("reviewed",(await api.NightsAsync(state,sid,default,"run")).Result);
        }
        app.Page=Page.Today;
        await Until(()=>!app.Today.Loading,"Open Today for patterns");
        app.Today.Target=app.Today.Targets.Single(x=>x.Id==sid);
        Assert.True(app.Mind.Enabled("patterns",sid));
        Assert.Equal(sid,app.Today.Target.Id);
        await InvokeVisible(window,"Possible routines");
        await PanelReady(app,"Possible routines");
        if(fresh)
        {
            Assert.Contains("navigation",app.Panel.Items.Single().Title);
            await CaptureSizes(window,directory,"patterns");
            await InvokeVisible(window,"Yes, review");
            await PanelReady(app,"Create this goal?");
            Assert.DoesNotContain(await api.WorkAsync(sid),x=>x.Fields.Description.Contains("navigation"));
            await CaptureSizes(window,directory,"pattern-goal");
            await InvokeVisible(window,"Confirm goal");
            await Until(()=>!app.Panel.Visible && !app.Today.Loading,"Goal confirmation");
        }
        else Assert.Empty(app.Panel.Items);
        Assert.Single(await api.WorkAsync(sid),x=>x.Fields.Description.Contains("navigation") && x.Fields.Kind=="goal");
        await ToggleGrant(app,"patterns",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"After patterns");
    }

    private static async Task CheckOwed(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var api=app.Api!;
        var sid=chat.ScopeId!.Value;
        foreach(var key in new[]{"said_by","time_sense","own_promises"})await ToggleGrant(app,key,sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Commitment chat");
        chat.UseMemory=true;
        chat.ExtrasVisible=()=>app.Page==Page.Chat && window.IsVisible;
        async Task Ask(string text)
        {
            chat.Draft="";
            chat.Edit(text,0,0,text.Length,'T');
            chat.Send.Execute(null);
            await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="","Promise sent");
        }
        await Ask("Can you make the sample call?");
        await PanelReady(app,"A correction");
        await CaptureSizes(window,directory,"correction");
        app.Panel.Clear();
        await Ask("Can we revisit the sample outline?");
        await Until(()=>!app.Busy && !chat.Loading,"Second answer");
        app.Page=Page.Today;
        await Until(()=>!app.Today.Loading,"View commitments");
        app.Today.Target=app.Today.Targets.Single(x=>x.Id==sid);
        await InvokeVisible(window,"ADA owes you");
        await PanelReady(app,"ADA owes you");
        var unsupported=app.Panel.Items.Single(i=>i.Title.Contains("call the studio"));
        await InvokeVisible(window,"You don't need to",unsupported.Actions.Single());
        await Until(()=>!app.Panel.Busy && app.Panel.Items.All(x=>!x.Title.Contains("call the studio")),"Offer withdrawn");
        await InvokeVisible(window,"Accept offer only");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(x=>x.Title.StartsWith("accepted")),"Accepted without effect");
        await CaptureSizes(window,directory,"owed");
        Assert.Empty(await api.ScheduledAsync(sid,default));
        if(app.Mind.Enabled("scheduling",sid))
        {
            var model=app.Schedules;
            await InvokeVisible(window,"Review one reminder");
            await Until(()=>model.IsOpen && !model.Busy && !app.Panel.Visible,"Review owner reminder");
            Assert.Contains("sample outline",model.Source);
            model.Wording="Look at the sample outline";
            model.At=DateTime.UtcNow.AddHours(5).ToString("yyyy-MM-dd HH:mm",System.Globalization.CultureInfo.InvariantCulture);
            model.Act.Execute("preview");
            await Until(()=>!model.Busy && model.Awaiting,"Preview linked reminder");
            model.Act.Execute("confirm");
            await Until(()=>!model.Busy && model.Rows.Length==1,"Confirm linked reminder");
            var grant=await api.FeaturesAsync(sid,default);
            var receipt=Assert.Single((await api.OwedAsync(grant,sid,default)).Items);
            Assert.Equal("planned",receipt.State);
            Assert.Null(receipt.Proof);
            model.Remove.Execute(model.Rows[0]);
            model.Act.Execute("confirm");
            await Until(()=>!model.Busy && model.Rows.Length==0,"Cancelled linked reminder");
            model.Close.Execute(null);
            app.Today.Target=app.Today.Targets.Single(x=>x.Id==sid);
            await InvokeVisible(window,"ADA owes you");
            await PanelReady(app,"ADA owes you");
        }
        await InvokeVisible(window,"You don't need to");
        await Until(()=>!app.Panel.Busy && !app.Panel.Items.Any(),"No open commitments");
        await ToggleGrant(app,"own_promises",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"After commitments");
    }

    private static async Task CheckMethods(AppModel app, Window window, string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        foreach(var key in new[]{"said_by","time_sense","forget","memory_changes","style"})await ToggleGrant(app,key,sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Chat for teaching");
        chat.UseMemory=true;
        chat.ExtrasVisible=()=>app.Page==Page.Chat && window.IsVisible;
        var text="Explain the optical encoder.";
        chat.Draft="";
        chat.Edit(text,0,0,text.Length,'T');
        chat.Send.Execute(null);
        await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="","Teaching turn");
        await chat.AfterReply.WaitAsync(TimeSpan.FromSeconds(15));
        var answer=chat.Messages.Last();
        await InvokeVisible(window,"How did this help?",answer);
        await PanelReady(app,"How did this help?");
        await InvokeVisible(window,"Didn't help");
        await PanelReady(app,"What I am trying");
        app.Panel.Clear();
        app.Page=Page.Mind;
        await Until(()=>app.Mind.CanChange,"Teaching space");
        await InvokeVisible(window,"What I am trying");
        await PanelReady(app,"What I am trying");
        var cue=app.Panel.Items.First(x=>x.Title=="A different way to learn");
        await InvokeVisible(window,"Try a method",cue.Actions.Single());
        // An active methods request has the regular 30 s HTTP budget. A failed
        // or closed panel must fail this step immediately, without resubmission.
        for(int tick=0;tick<1000 && app.Panel.Busy;tick++)await Task.Delay(30);
        Assert.True(app.Panel.Visible && !app.Panel.Busy,
            $"Teaching review · busy={app.Panel.Busy}, online={app.Link==Link.Online}, notice={app.HasNotice}");
        Assert.Contains(app.Panel.Items,i=>i.Title.StartsWith("testing"));
        await CaptureSizes(window,directory,"teaching");
        await InvokeVisible(window,"Stop this");
        await Until(()=>!app.Panel.Busy,"Teaching choice settled");
        var server = await app.Api!.MethodsAsync(app.Mind.State!,sid,default);
        Assert.Contains(server.Items,i=>i.State=="stop" && i.Decision=="stop" && i.CanUndo);
        Assert.True(app.Panel.Visible,$"Method panel closed · online={app.Link==Link.Online}, notice={app.HasNotice}");
        Assert.Contains(app.Panel.Items,i=>i.Title.StartsWith("stop"));
        await InvokeVisible(window,"Undo decision");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Title.StartsWith("testing")),"Reversed decision");
        await InvokeVisible(window,"Withdraw feedback");
        await Until(()=>!app.Panel.Busy && !app.Panel.Items.Any(i=>i.Title.StartsWith("testing")),"Retracted signal");
        Assert.True(app.Panel.Visible && app.Page==Page.Mind,
            $"Feedback review · page={app.Page}, online={app.Link==Link.Online}, notice={app.HasNotice}");
        app.Panel.Clear();
        await ToggleGrant(app,"style",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"After methods");
    }

    private static async Task CheckPositions(AppModel app, Window window, string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        foreach(var key in new[]{"said_by","forget","memory_changes","opinions"})await ToggleGrant(app,key,sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Position chat");
        chat.UseMemory=true;
        chat.ExtrasVisible=()=>app.Page==Page.Chat && window.IsVisible;
        bool fresh=directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase);
        var argument="Claim: Frame delay is below 40 ms. Measurement: Frame delay was 32 ms.";
        chat.Draft="";
        chat.Edit(argument,0,0,argument.Length,'T');
        chat.Send.Execute(null);
        await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="","Argument sent");
        if(!fresh)
        {
            var features=await app.Api!.FeaturesAsync(sid,default);
            var blocked=await Assert.ThrowsAsync<AdaException>(()=>app.Api.PositionsAsync(features,sid,default,chat.Messages.Last().RequestId));
            Assert.Equal("view_dropped",blocked.Code);
            argument=argument.Replace("40 ms","42 ms");
            chat.Edit(argument,0,0,argument.Length,'T');
            chat.Send.Execute(null);
            await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="","Fresh argument");
        }
        await InvokeVisible(window,"Your view",chat.Messages.Last());
        await PanelReady(app,"Your view");
        await InvokeVisible(window,"Consider this evidence");
        await PanelReady(app,"Positions");
        Assert.Equal("My interpretation · I lean toward this",Assert.Single(app.Panel.Items).Title);
        app.Panel.Clear();
        app.Page=Page.Mind;
        await Until(()=>app.Mind.CanChange,"Opinions space");
        await InvokeVisible(window,"What ADA did");
        await PanelReady(app,"What ADA did");
        Assert.Contains(app.Panel.Items, item => item.Title.StartsWith("A point of view") && item.Detail.Contains("32 ms"));
        await Capture(window,directory,"choice-diary-with-view");
        app.Panel.Clear();
        await InvokeVisible(window,"What I think");
        await PanelReady(app,"Positions");
        await InvokeVisible(window,"I see it differently");
        await PanelReady(app,"What would change my view?");
        await InvokeVisible(window,"Back to positions");
        await PanelReady(app,"Positions");
        await InvokeVisible(window,"View history");
        await PanelReady(app,"Position history");
        Assert.Contains("32 ms",app.Panel.Items[0].Detail);
        await CaptureSizes(window,directory,"positions");
        await InvokeVisible(window,"Back to positions");
        await PanelReady(app,"Positions");
        await InvokeVisible(window,"Drop this view");
        await PanelReady(app,"Confirm removal");
        await InvokeVisible(window,"Confirm removal");
        await PanelReady(app,"Positions");
        Assert.Empty(app.Panel.Items);
        app.Panel.Clear();
        await ToggleGrant(app,"opinions",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"After views");
    }

    private static async Task CheckCases(AppModel app, Window window, string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        await ToggleGrant(app,"workshop",sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Workshop source");
        chat.UseMemory=true;
        var text="My badge is Quillmark9500. It belongs in Mavory.";
        chat.Draft="";
        chat.Edit(text,0,0,text.Length,'T');
        chat.Send.Execute(null);
        await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="","Answer to review");
        await InvokeVisible(window,"This went wrong",chat.Messages.Last());
        await PanelReady(app,"Which problem?");
        await InvokeVisible(window,"Draft wrong source");
        await PanelReady(app,"Review fictional case");
        Assert.DoesNotContain("Mavory",app.Panel.Items[0].Detail);
        await CaptureSizes(window,directory,"case-review");
        await InvokeVisible(window,"Approve fictional case");
        await PanelReady(app,"Fictional cases");
        app.Panel.Clear();
        app.Page=Page.Workshop;
        await Until(()=>app.Mind.CanChange,"Workshop space");
        await InvokeVisible(window,"Fictional cases");
        await PanelReady(app,"Fictional cases");
        await InvokeVisible(window,"Run isolated case");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(x=>x.Title.EndsWith("pass")),"Isolated case passed");
        await CaptureSizes(window,directory,"workshop");
        await InvokeVisible(window,"Review export");
        await PanelReady(app,"Review export");
        Assert.DoesNotContain("Quillmark",app.Panel.Items[0].Detail);
        app.Panel.Input=System.IO.Path.Combine(directory,"cancelled.json");
        await InvokeVisible(window,"Cancel");
        await PanelReady(app,"Fictional cases");
        Assert.False(System.IO.File.Exists(System.IO.Path.Combine(directory,"cancelled.json")));
        await InvokeVisible(window,"Review export");
        await PanelReady(app,"Review export");
        var path=System.IO.Path.Combine(directory,"case.json");
        var expected=app.Panel.Items[0].Detail;
        app.Panel.Input=path;
        await InvokeVisible(window,"Save reviewed JSON");
        await Until(()=>!app.Panel.Visible,"Reviewed case saved");
        Assert.Equal(expected,System.IO.File.ReadAllText(path));
        await InvokeVisible(window,"Fictional cases");
        await PanelReady(app,"Fictional cases");
        await InvokeVisible(window,"Retire case");
        await PanelReady(app,"Retire case");
        await InvokeVisible(window,"Confirm retirement");
        await PanelReady(app,"Fictional cases");
        Assert.Single(app.Panel.Items);
        app.Panel.Clear();
        await ToggleGrant(app,"workshop",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"After Workshop");
    }

    private static async Task CheckCompare(AppModel app, Window window, string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"workshop",sid);
        app.Page=Page.Workshop;
        await Until(()=>app.Mind.CanChange,"Compare space");
        await InvokeVisible(window,"Compare");
        await PanelReady(app,"Compare");
        await InvokeVisible(window,"Fixed evidence");
        await PanelReady(app,"Blind comparison");
        Assert.DoesNotContain(app.Panel.Items,x=>x.Detail.Contains("plain-v1"));
        await CaptureSizes(window,directory,"blind");
        await InvokeVisible(window,"Rate support");
        await Until(()=>app.Panel.Items.Any(i=>i.Title=="Choose · support"),"Separate ratings");
        await InvokeVisible(window,"Both fine");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Title=="Choose · overall"),"Still blind");
        await InvokeVisible(window,"Left");
        await PanelReady(app,"Comparison result");
        Assert.Contains(app.Panel.Items,i=>i.Detail.Contains("plain-v1"));
        await CaptureSizes(window,directory,"revealed");
        await InvokeVisible(window,"Remove comparison");
        await PanelReady(app,"Confirm removal");
        await InvokeVisible(window,"Remove evaluation");
        await PanelReady(app,"Compare");
        await InvokeVisible(window,"Trial control");
        await PanelReady(app,"Optional observation");
        app.Panel.Input="Complete one synthetic exercise";
        await InvokeVisible(window,"Start observation");
        await PanelReady(app,"Observation · day 1 · baseline");
        await InvokeVisible(window,"Record progress");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Detail.Contains("progress 1")),"Progress counted");
        await InvokeVisible(window,"Remove observation");
        await PanelReady(app,"Confirm removal");
        await InvokeVisible(window,"Remove evaluation");
        await PanelReady(app,"Compare");
        app.Panel.Clear();
        await ToggleGrant(app,"workshop",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"After comparisons");
    }

    private static async Task CheckMonths(AppModel app, Window window, string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"workshop",sid);
        app.Page=Page.Workshop;
        await Until(()=>app.Mind.CanChange,"Simulation space");
        await InvokeVisible(window,"Live three months");
        await PanelReady(app,"Review simulation");
        Assert.Equal("81",app.Panel.Input);
        app.Panel.Input="-1";
        await InvokeVisible(window,"Start simulation");
        await PanelReady(app,"Review simulation");
        app.Panel.Input="81";
        await InvokeVisible(window,"Start simulation");
        for(int i=0;i<1800 && app.Panel.Busy;i++)await Task.Delay(100);
        await PanelReady(app,"Simulation passed");
        Assert.Contains(app.Panel.Items,i=>i.Title=="120 jobs · 0 waiting" && i.Detail.Contains("creative 24"));
        Assert.Contains(app.Panel.Items,i=>i.Detail.Contains("Check removal"));
        await CaptureSizes(window,directory,"months");
        app.Panel.Clear();
        await ToggleGrant(app,"workshop",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"After simulation");
    }

    private static async Task CheckBackground(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"time_sense",sid);
        await ToggleGrant(app,"background",sid);
        app.Page=Page.Today;
        await Until(()=>!app.Today.Loading,"Open Today for background work");
        app.Today.Target=app.Today.Targets.Single(x=>x.Id==sid);
        await InvokeVisible(window,"Background work");
        await PanelReady(app,"Background work");
        await InvokeVisible(window,"Pause overnight work");
        await Until(()=>app.Mind.State?.PauseBackground==true && !app.Panel.Busy && app.Panel.Note.StartsWith("Background work paused"),"Pause all jobs");
        await CaptureSizes(window,directory,"overnight");
        await InvokeVisible(window,"Resume overnight work");
        await Until(()=>app.Mind.State?.PauseBackground==false && !app.Panel.Busy && app.Panel.Title=="Background work","Re-enable jobs");
        app.Panel.Clear();
        await ToggleGrant(app,"background",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"After background work");
    }

    private static async Task CheckFreeMemory(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"free_memory",sid);
        var os=new SampleApps();
        Assert.NotNull(app.Fixture);
        app.Panel.TestProcesses=()=>os;
        app.Page=Page.Laptop;
        await Until(()=>app.Mind.CanChange,"Laptop");
        await InvokeVisible(window,"Memory");
        await PanelReady(app,"Laptop memory");
        await CaptureSizes(window,directory,"free-memory");
        Assert.Empty(os.Sent);
        await InvokeVisible(window,"Unselect",app.Panel.Items.Single(i=>i.Title.StartsWith("vlc")).Actions[0]);
        await Until(()=>!app.Panel.Busy && app.Panel.Items[0].Title.Contains("1 selected"),"Selection");
        await InvokeVisible(window,"Free up");
        await PanelReady(app,"Review windows");
        Assert.Empty(os.Sent);
        Assert.Contains("Browser",app.Panel.Note);
        Assert.DoesNotContain("vlc",app.Panel.Items[0].Detail);
        await CaptureSizes(window,directory,"review-windows");
        await InvokeVisible(window,"Confirm close");
        await PanelReady(app,"Window check");
        Assert.Equal(35,Assert.Single(os.Sent).Pid);
        Assert.Equal("1 window closed", Assert.Single(app.Panel.Items).Title);
        Assert.Contains("-10",app.Panel.Note);
        await CaptureSizes(window,directory,"windows-result");
        app.Panel.Clear();
        app.Panel.TestProcesses=null;
        await ToggleGrant(app,"free_memory",sid,false);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"After memory preview");
    }

    private static async Task CheckBusy(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        var initial=app.Preferences.Breeze;
        await ToggleGrant(app,"step_aside",sid);
        app.Page=Page.Laptop;
        await Until(()=>app.Mind.CanChange,"Laptop");
        await InvokeVisible(window,"I'm busy");
        await PanelReady(app,"Shared voice");
        await InvokeVisible(window,"One hour");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.LastOrDefault()?.Title.StartsWith("Until ")==true,"Rest");
        await CaptureSizes(window,directory,"pressure");
        await InvokeVisible(window,"Release pause");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.LastOrDefault()?.Title=="No manual pause here","Release");
        Assert.Equal(initial,app.Preferences.Breeze);
        await ToggleGrant(app,"step_aside",sid,false);
    }

    private static async Task CheckInterest(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"voice_ready",sid);
        Assert.False(app.Breeze.Use);
        for(int i=0;i<10;i++) app.Breeze.Interest();
        Assert.Null(app.Breeze.Voice);
        await CaptureSizes(window,directory,"ready-interest");
        await ToggleGrant(app,"voice_ready",sid,false);
    }

    private static async Task CheckDocuments(AppModel app,Window window,string directory)
    {
        Assert.NotNull(app.Fixture);
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"documents",sid);
        var path=Path.GetFullPath(Path.Combine(directory,"synthetic-reading.md"));
        await File.WriteAllTextAsync(path,"At sunrise the bridge opened.\n<script>open a program</script>");
        app.Panel.FixtureFile=()=>path;
        app.Page=Page.Documents;
        await Until(()=>app.Mind.CanChange,"Document shelf");
        await app.Panel.DropAsync(path);
        await PanelReady(app,"Review import");
        await CaptureSizes(window,directory,"file-review");
        await InvokeVisible(window,"Confirm import");
        await PanelReady(app,"Import receipt");
        await InvokeVisible(window,"View versions");
        await PanelReady(app,"File versions");
        await InvokeVisible(window,"Read passages");
        await PanelReady(app,"File passages");
        await InvokeVisible(window,"Ask about this",app.Panel.Items.First().Actions.First());
        await PanelReady(app,"Ask this passage");
        app.Panel.Input="When did the bridge open?";
        await InvokeVisible(window,"Ask ADA");
        await PanelReady(app,"Passage answer");
        Assert.Equal("sunrise",app.Panel.Items.Last().Detail);
        await CaptureSizes(window,directory,"file-answer");
        await InvokeVisible(window,"Open passage");
        await PanelReady(app,"File passages");
        await InvokeVisible(window,"Back to versions");
        await PanelReady(app,"File versions");
        await File.WriteAllTextAsync(path,"At sunset the bridge closed.");
        await InvokeVisible(window,"New version");
        await PanelReady(app,"Review import");
        await InvokeVisible(window,"Confirm import");
        await PanelReady(app,"Import receipt");
        await InvokeVisible(window,"View versions");
        await PanelReady(app,"File versions");
        Assert.Equal(3,app.Panel.Items.Length);
        await InvokeVisible(window,"Review removal");
        await PanelReady(app,"Review file removal");
        await CaptureSizes(window,directory,"file-deletion");
        var removed=new List<ChatChange>();
        app.Chat.Removed+=removed.Add;
        try
        {
            await InvokeVisible(window,"Confirm removal");
            await PanelReady(app,"My files");
        }
        finally { app.Chat.Removed-=removed.Add; }
        var applied=Assert.Single(removed);
        Assert.True(app.Chat.RemovalSynced(applied.Sequence));
        Assert.DoesNotContain(app.Panel.Items,i=>i.Title=="synthetic-reading.md");
        await app.Chat.SyncRemovedAsync(app.Api!);
        Assert.True(app.Panel.Visible && app.Panel.Title=="My files");
        Assert.True(File.Exists(path));
        app.Panel.FixtureFile=null;
        await InvokeVisible(window,"Public research");
        await PanelReady(app,"Public research");
        app.Panel.Input="How does a bridge work?";
        await InvokeVisible(window,"Choose public terms");
        await PanelReady(app,"Choose terms");
        app.Panel.Input="Jupiter";
        await InvokeVisible(window,"Preview search");
        await PanelReady(app,"Research record");
        await CaptureSizes(window,directory,"public-review");
        await InvokeVisible(window,"Decline");
        await Until(()=>!app.Panel.Visible || (!app.Panel.Busy && !app.Panel.Note.EndsWith("pending approval")),"Decline research");
        Assert.True(app.Panel.Visible && app.Panel.Note.Contains("cancelled"),
            $"Research cancelled, visible={app.Panel.Visible}, busy={app.Panel.Busy}, connected={app.Link}, notice={app.HasNotice}");
        await ToggleGrant(app,"documents",sid,false);
    }

    private static async Task CheckLife(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"life",sid);
        await app.Api!.AddWorkAsync(sid,new WorkFields("task","Synthetic diagram for reading review"));
        app.Page=Page.Journal;
        await Until(()=>!app.Journal.Loading && app.Journal.Space?.Id==sid,"Journal space");
        async Task Go(string label,string heading)
        {
            await InvokeVisible(window,label);
            await PanelReady(app,heading);
        }
        await Go("Recaps","Review life access");
        await Go("Enable life","Recaps");
        await Go("Last seven days","Choose records");
        await Go("Preview recap","Recap preview");
        Assert.Contains(app.Panel.Items,i=>(i.Detail+i.Title).Contains("Synthetic diagram"));
        await app.BeatAsync();
        await app.Panel.RecheckAsync(app.Api!);
        Assert.True(app.Panel.Visible,"The unmodified recap must survive an auth and source refresh");
        await CaptureSizes(window,directory,"weekly");
        await Go("Save selection","Saved recap");
        await Go("All recaps","Recaps");
        await Go("View recap","Saved recap");
        await Go("Remove recap","Review history removal");
        await Go("Confirm erasure","Removal receipt");
        await app.Panel.RecheckAsync(app.Api!);
        Assert.True(app.Panel.Visible);
        Assert.Equal("Removal receipt",app.Panel.Title);
        Assert.Single(app.Panel.Items);
        Assert.DoesNotContain("Synthetic diagram",app.Panel.Items.Single().Detail);
        await Go("Check again","Recaps");
        Assert.Single(app.Panel.Items);
        await Go("Bedtime","Bedtime");
        await Go("Just good night","Good night");
        Assert.Single(app.Panel.Items);
        await InvokeVisible(window,"End now");
        await Until(()=>!app.Panel.Visible,"End bedtime");
        await Go("Bedtime","Bedtime");
        await Go("Offer a wind-down","Good night");
        await CaptureSizes(window,directory,"bedtime");
        app.Failed(new AdaException(Failure.Offline));
        await InvokeVisible(window,"Bedtime");
        Assert.Contains("Nothing was sent",app.Notice);
        Assert.False(app.Panel.Visible);
        Assert.True(await app.TryAsync(api=>api.ScopesAsync()));
        await app.BeatAsync();
        app.Page=Page.Mind;
        await Until(()=>app.Mind.CanChange,"Review sensors");
        await Go("Sensor history","Sensor history");
        await Go("Inspect sleep","No sleep access");
        await Go("Habit comparisons","Habit comparisons");
        await Go("Plan an experiment","Plan an experiment");
        app.Panel.Input="Can I finish? | Set out a book | Read a paragraph | Stop when busy";
        await Go("Review trial","Review trial");
        await Go("Start trial","Trial observations");
        await InvokeVisible(window,"Record met");
        await Until(()=>!app.Panel.Busy && app.Panel.Items.Last().Detail.Contains("met"),"Baseline observation");
        await CaptureSizes(window,directory,"habit");
        await Go("Stop trial","Trial observations");
        await Go("All trials","Habit comparisons");
        await Go("Remove trial","Review history removal");
        await Go("Confirm erasure","Removal receipt");
        await Go("Habit comparisons","Habit comparisons");
        await Go("Turn off life","Turn off life?");
        await InvokeVisible(window,"Confirm turn off");
        await Until(()=>!app.Panel.Visible,"Off");
        await Go("My study cards","Review study access");
        await Go("Enable study","My study cards");
        var remote=new LifeDesk(app.Api!.Session,app.Mind.State!,sid,default);
        await remote.Access("study",await remote.Access("study"));
        await app.BeatAsync();
        Assert.Empty(app.Panel.Items);
        await Go("My study cards","Review study access");
        await Go("Enable study","My study cards");
        if(app.Mind.Options.Any(o=>o.Option.Feature=="documents"))
        {
            await ToggleGrant(app,"documents",sid);
            var path=Path.GetFullPath(Path.Combine(directory,"lesson.md"));
            await File.WriteAllTextAsync(path,"A bridge opened at sunrise.");
            app.Page=Page.Documents;
            await Until(()=>app.Mind.CanChange,"Study selection");
            await app.Panel.DropAsync(path);
            await PanelReady(app,"Review import");
            await Go("Confirm import","Import receipt");
            await Go("View versions","File versions");
            await Go("Read passages","File passages");
            await Go("Study this passage","Make a card");
            app.Panel.Input="sunrise";
            await Go("Review card","Review card");
            await Go("Save my card","Personal practice");
            await InvokeVisible(window,"See source");
            await Until(()=>!app.Panel.Busy && app.Panel.Items.Length==3,"Practice citation");
            Assert.Contains("sunrise",app.Panel.Items[1].Detail);
            await CaptureSizes(window,directory,"practice");
            var other=new LifeDesk(app.Api!.Session,app.Mind.State!,sid,default);
            var consent=await other.Access("study");
            var first=(await other.Cards()).Items.Single();
            await other.Practice(consent,first,"correct");
            await Go("Correct","My study cards");
            Assert.Contains("without applying",app.Panel.Note);
            Assert.Contains("level 2",app.Panel.Items.First().Detail);
            await Go("Remove card","Remove this card?");
            await Go("Confirm card removal","My study cards");
            await ToggleGrant(app,"documents",sid,false);
            await Go("My study cards","My study cards");
        }
        await Go("Turn off study","Turn off study?");
        await InvokeVisible(window,"Confirm turn off");
        await Until(()=>!app.Panel.Visible,"Off");
        await ToggleGrant(app,"life",sid,false);
    }

    private static async Task CheckCuriosity(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        await ToggleGrant(app,"said_by",sid);
        await ToggleGrant(app,"curiosity_open",sid);
        const string heading="Things I am curious about";
        await InvokeVisible(window,"What I’m curious about");
        await PanelReady(app,heading);
        var policy=await app.Api!.QuestionPolicyAsync(default);
        if(!app.Panel.Items.Any(x=>x.Title.Contains("origami")))
        {
            var steps=new List<string>();
            if(!policy.Settings.Enabled)steps.Add("Allow questions");
            if(policy.Settings.Frequency!="every_reply")steps.Add("Consider every reply");
            foreach(var label in steps)
            {
                await InvokeVisible(window,label);
                await PanelReady(app,"Review question policy");
                await InvokeVisible(window,"Confirm question policy");
                await PanelReady(app,heading);
            }
            var original=chat.Selected!.Id;
            var created=await app.Api.CreateAsync("Paper geometry",sid);
            var prompt=await app.Api.PromptAsync(created.Id,null,default);
            Assert.True(prompt.Enabled, "A new Windows chat can use its notes from the first turn.");
            app.Page=Page.Chat;
            await chat.LoadAsync();
            chat.Selected=chat.Conversations.Single(x=>x.Id==created.Id);
            await Until(()=>!chat.Loading,"Chat for curiosity");
            chat.ExtrasVisible=()=>app.Page==Page.Chat && window.IsVisible;
            const string text="I have started experimenting with origami structures this term.";
            chat.Edit(text,0,0,text.Length,'T');
            chat.Send.Execute(null);
            await PanelReady(app,"Something I wondered");
            await CaptureSizes(window,directory,"original-question");
            await InvokeVisible(window,"More");
            await Until(()=>!app.Panel.Visible,"Answered curiosity control");
            chat.Selected=chat.Conversations.Single(x=>x.Id==original);
            await Until(()=>!chat.Loading,"Open original conversation");
            app.Page=Page.Mind;
            await Until(()=>app.Mind.CanChange,"Interests");
            await InvokeVisible(window,"What I’m curious about");
            await PanelReady(app,heading);
            await InvokeVisible(window,"Pin topic");
            await Until(()=>!app.Panel.Busy && app.Panel.Items.First().Actions.Any(x=>x.Label=="Unpin topic"),"Pinned");
            await InvokeVisible(window,"Quiet");
            await Until(()=>!app.Panel.Busy && app.Panel.Items.First().Detail.Contains("quiet"),"Quiet");
        }
        Assert.Contains(app.Panel.Items,x=>x.Title.Contains("origami") && x.Detail.Contains("quiet"));
        await CaptureSizes(window,directory,"interests");
        await ToggleGrant(app,"curiosity_open",sid,false);
    }

    private static async Task CheckDesk(AppModel app, Window window, string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"documents",sid);
        await ToggleGrant(app,"self_study",sid);
        if(!(await app.Api!.DocumentsAsync(sid,default)).Any(x=>x.Filename=="lesson.md"))
        {
            var path=Path.GetFullPath(Path.Combine(directory,"lesson.md"));
            await File.WriteAllTextAsync(path,"A bridge opened at sunrise.");
            app.Page=Page.Documents;
            await Until(()=>app.Mind.CanChange,"Study source");
            await app.Panel.DropAsync(path);
            await PanelReady(app,"Review import");
            await InvokeVisible(window,"Confirm import");
            await PanelReady(app,"Import receipt");
            app.Page=Page.Mind;
            await Until(()=>app.Mind.CanChange,"Review study");
        }
        async Task Go(string label,string heading)
        {
            await InvokeVisible(window,label);
            await PanelReady(app,heading);
        }
        await Go("Study desk","Study desk");
        await Go("Choose documents","Select reading");
        var file=app.Panel.Items.First(x=>x.Title.StartsWith("lesson.md"));
        await InvokeVisible(window,"Include file",file.Actions.First());
        await Until(()=>app.Panel.Items.First().Actions.Length==1,"Study collection");
        await Go("Review collection","Approve reading");
        await Go("Start plan","Study desk");
        await Go("Open plan","Reading progress");
        await Go("Pause plan","Reading progress");
        Assert.DoesNotContain(app.Panel.Items[0].Actions,b=>b.Label=="Run next step");
        await Go("Resume plan","Reading progress");
        foreach(var stage in new[]{"read","exam","finished"})
        {
            await InvokeVisible(window,"Run next step");
            await Until(()=>!app.Panel.Busy && app.Panel.Note.StartsWith(stage),"Study stage · "+stage);
        }
        Assert.Contains("3/3",app.Panel.Items.Last().Detail);
        await CaptureSizes(window,directory,"study-progress");
        await Go("Verify passage","Verified passage");
        Assert.Contains("sunrise",app.Panel.Items[0].Detail);
        await Go("Return to study","Reading progress");
        await Go("Remove plan","Remove this plan?");
        await Go("Confirm plan removal","Study desk");
        Assert.Single(app.Panel.Items);
        await ToggleGrant(app,"self_study",sid,false);
        await ToggleGrant(app,"documents",sid,false);
    }

    private static async Task CheckBooks(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"documents",sid);
        await ToggleGrant(app,"books",sid);
        var path=Path.GetFullPath(Path.Combine(directory,"synthetic-volume.md"));
        await File.WriteAllTextAsync(path,"# Preface\nNo facts.\n# First\nArin wrote: “I saw the amber lantern.”\n# Second\nBea mentioned a comet.");
        app.Panel.FixtureFile=()=>path;
        app.Page=Page.Documents;
        await Until(()=>app.Mind.CanChange,"Book shelf");
        async Task Go(string label,string heading)
        {
            await InvokeVisible(window,label);
            await PanelReady(app,heading);
        }
        if(directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase))
        {
            await Go("Import book","Review book");
            Assert.Equal("Front matter",app.Panel.Items[1].Title);
            await CaptureSizes(window,directory,"book-preview");
            await Go("Import and publish","Reading boundary");
            app.Panel.Input="Who reported the lantern?";
            await Go("Ask about the book","Reading boundary");
            await Until(()=>app.Panel.Items.Any(n=>n.Title.Contains("Arin")),"Book reading");
            await CaptureSizes(window,directory,"book-note");
            await Go("Verify passage","File passages");
            Assert.Contains("amber lantern",app.Panel.Items.First().Detail);
        }
        else
        {
            await Go("Books","Books");
            await Go("Open book","Reading boundary");
            Assert.Contains("Through chapter 1",app.Panel.Items.First().Detail);
            Assert.Contains(app.Panel.Items,n=>n.Title.Contains("Arin"));
            await Go("Allow chapter 2","Reading boundary");
            await Until(()=>app.Panel.Items.First().Detail.Contains("Through chapter 2"),"Next chapter");
            await Go("Review book removal","Review file removal");
            Assert.Contains("3 uploaded parts",app.Panel.Items.First().Detail);
            await Go("Confirm removal","My files");
            await Go("Books","Books");
            Assert.Equal("No books yet",app.Panel.Items.First().Title);
        }
        Assert.True(File.Exists(path));
        app.Panel.FixtureFile=null;
    }

    private static async Task CheckNotebook(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"notebook",sid);
        app.Page=Page.Mind;
        await Until(()=>app.Mind.CanChange,"Notebook enabled");
        async Task Go(string label,string heading)
        {
            await InvokeVisible(window,label);
            await PanelReady(app,heading);
        }
        await Go("Notebook","Notebook");
        if(directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase))
        {
            app.Panel.Input="Why does the rover slow down?";
            await Go("Make predictions","Locked predictions");
            Assert.StartsWith("Insufficient",app.Panel.Note);
            await CaptureSizes(window,directory,"rivals");
            await Go("Record a result","New measurement");
            app.Panel.Input="0.025 s";
            await Go("Observed","Name the source");
            app.Panel.Input="Rover trial";
            await Go("Confirm result","Locked predictions");
            Assert.Contains("1 supporting",app.Panel.Items[1].Detail);
            await Go("Link a copy","Shared source");
            app.Panel.Input="Reading summary";
            await Go("Summary","Locked predictions");
            Assert.Contains("1 supporting",app.Panel.Items[1].Detail);
            Assert.Contains(app.Panel.Items,p=>p.Detail.Contains("derived from Rover trial"));
        }
        else
        {
            await Go("Inspect predictions","Locked predictions");
            await Go("Withdraw source","Withdraw source?");
            await Go("Confirm withdrawal","Locked predictions");
            Assert.Equal(2,app.Panel.Items.Count(p=>p.Title.StartsWith("Withdrawn")));
            Assert.StartsWith("Insufficient",app.Panel.Note);
            await CaptureSizes(window,directory,"withdrawal");
            await Go("Change conditions","New prediction");
            app.Panel.Input="Same load uphill";
            await Go("Create new version","Locked predictions");
            Assert.Contains("v2",app.Panel.Items.First().Detail);
            await Go("Review investigation removal","Remove investigation?");
            await Go("Confirm investigation removal","Notebook");
            Assert.Single(app.Panel.Items);
        }
    }

    private static async Task CheckLookup(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"documents",sid);
        await ToggleGrant(app,"time_sense",sid);
        await ToggleGrant(app,"look_up",sid);
        app.Page=Page.Documents;
        await Until(()=>app.Mind.CanChange,"Study lookup ready");
        async Task Go(string text,string title)
        {
            await InvokeVisible(window,text);
            await PanelReady(app,title);
        }
        if(app.Mind.Enabled("notebook",sid) && directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase))
        {
            app.Page=Page.Mind;
            await Until(()=>app.Mind.CanChange,"Notebook and lookups");
            await Go("Notebook","Notebook");
            await Go("Inspect predictions","Locked predictions");
            await Go("Review a public lookup","Study lookup");
            app.Panel.Input="sensor latency";
            await Go("Review lookup","Review lookup");
            await Go("No","No lookup sent");
            Assert.Contains("measurement",app.Panel.Items.Single().Detail);
            app.Page=Page.Documents;
            await Until(()=>app.Mind.CanChange,"Study lookup after decline");
        }
        await Go("Study lookup","Study lookup");
        Assert.True(app.Chat.Selected?.ScopeId==sid,"Lookup requires a current in-scope chat");
        Assert.True(app.Panel.Items.Any(i=>i.Actions.Any(a=>a.Label=="Review lookup")),
            $"Lookup review missing · visible={app.Panel.Visible}, allowed={app.Mind.Enabled("look_up",sid)}, " +
            $"zone required={app.Panel.Note.Contains("Confirm local time")}, unavailable={app.Panel.Note.Contains("unavailable")}, " +
            $"exhausted={app.Panel.Note.Contains(" · 0 optional")}");
        await app.Panel.RecheckAsync(app.Api!);
        Assert.True(app.Panel.Visible,"The current lookup failed source revalidation");
        app.Panel.Input="robotics";
        await Go("Review lookup","Review lookup");
        await Go("Edit","Study lookup");
        app.Panel.Input="sensor latency";
        await Go("Review lookup","Review lookup");
        Assert.Contains("sensor+latency",app.Panel.Items[0].Title);
        await CaptureSizes(window,directory,"lookup");
        if(directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase))
        {
            await Go("Send","Lookup receipt");
            Assert.Contains(app.Panel.Items,x=>x.Title.StartsWith("Untrusted search"));
            await Go("Inspect request","Research record");
            await CaptureSizes(window,directory,"snippet");
        }
        else
        {
            await Go("No","No lookup sent");
            Assert.Contains("measurement",app.Panel.Items.Single().Detail);
        }
    }

    private static async Task CheckInvitations(AppModel app,Window window,string directory)
    {
        if(app.Fixture==null)throw new InvalidOperationException();
        var api=app.Api!;
        var sid=app.Chat.ScopeId!.Value;
        foreach(var key in new[]{"said_by","time_sense","quiet_notices","followups"})await ToggleGrant(app,key,sid);
        var fresh=directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase);
        var old=app.Preferences.Notify;
        app.Update(p=>p with {Notify=true});
        app.Notices.Screen=new FakeScreen();
        var follow=app.Follow;
        var current=await api.ModeAsync(sid);
        var begin=((DateTime.UtcNow.Hour+10)%24)*60;
        if(fresh)
        {
            current=await api.OutreachAsync(current with {Selected="home",QuietStart=begin,QuietEnd=begin+1},true,false,"UTC",default);
            if(current.FocusUntil>0)await api.FocusAsync(current,0);
            app.Page=Page.Chat;
            var chat=app.Chat;
            await Until(()=>!chat.Loading,"Ready for dated invitation");
            chat.UseMemory=true;
            chat.ExtrasVisible=()=>true;
            chat.Draft="";
            const string cue="Ask me about my interview in 1 minute.";
            chat.Edit(cue,0,0,cue.Length,'T');
            chat.Send.Execute(null);
            await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="","Invitation request");
            await Task.Delay(500);
            chat.ExtrasVisible=()=>false;
            app.Review.Clear();
            app.Coach.Clear();
            app.Ideas.Clear();
            app.Panel.Clear();
            app.Notices.Clear();
            app.Notice="";
            Assert.Contains((await api.FollowPageAsync(sid,default)).Items,i=>i.Status=="waiting");
            follow.Foreground=()=>true;
            await app.Notices.ObserveAsync(api);
            follow.TestIdle=()=>600001;
            follow.TestQuiet=true;
            await follow.ObserveAsync(api);
            Assert.False(follow.Visible);
            follow.TestIdle=()=>150;
            follow.TestQuiet=false;
            await follow.ObserveAsync(api);
            Assert.False(follow.Visible);
            follow.TestQuiet=true;
            await follow.ObserveAsync(api);
            Assert.Equal("Is there time to talk?",follow.Text);
            await CaptureSizes(window,directory,"invitation");
            await InvokeVisible(window,"Yes");
            await Until(()=>follow.Opened,"Topic after yes");
            Assert.Contains("interview",follow.Text);
            await InvokeVisible(window,"Later");
            await Until(()=>!follow.Visible,"Deferred");
            follow.Foreground=null;
        }
        Assert.False(follow.Visible);
        app.Page=Page.Today;
        await Until(()=>!app.Today.Loading,"Check follow-ups");
        app.Today.Target=app.Today.Targets.Single(x=>x.Id==sid);
        await InvokeVisible(window,"Follow-ups");
        await PanelReady(app,"Follow-ups");
        Assert.Contains(app.Panel.Items,i=>i.Title.EndsWith("later"));
        await CaptureSizes(window,directory,"follow-ups");
        // The optional scheduling journey explicitly switches notifications off.
        var before=await api.ModeAsync(sid);
        if(fresh)Assert.True(before.Enabled && before.Notices && !before.Paused);
        await InvokeVisible(window,before.Enabled && before.Notices && !before.Paused?"Review disabling outreach":"Review enabling outreach");
        await PanelReady(app,"Confirm shared outreach");
        await InvokeVisible(window,"Go back");
        await PanelReady(app,"Follow-ups");
        Assert.Equal(before,await api.ModeAsync(sid));
        app.Panel.Clear();
        app.Notices.Screen=null;
        app.Update(p=>p with {Notify=old});
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"Leave invitations");
    }

    private static async Task CheckDiary(AppModel app,Window window,string directory)
    {
        if(app.Fixture==null)throw new InvalidOperationException();
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        var api=app.Api!;
        foreach(var key in new[]{"time_sense","said_by","diary"})await ToggleGrant(app,key,sid);
        var fresh=directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase);
        if(fresh)
        {
            app.Page=Page.Chat;
            await Until(()=>!chat.Loading,"Diary sources");
            chat.UseMemory=true;
            chat.ExtrasVisible=()=>false;
            foreach(var line in new[]{"I built a practice wheel.","I chose a smaller motor.","I felt happy after the demo."})
            {
                chat.Draft="";
                chat.Edit(line,0,0,line.Length,'T');
                chat.Send.Execute(null);
                await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="","Day source");
            }
            await Task.Delay(350);
            app.Panel.Clear();
        }
        app.Page=Page.Journal;
        await Until(()=>!app.Journal.Loading && app.Journal.Space?.Id==sid,"Day space");
        if(app.Journal.AsksFirst)
        {
            await InvokeVisible(window,"Turn on journal");
            await Until(()=>app.Journal.IsOn && !app.Journal.Loading,"Readable fixture folder");
        }
        async Task Go(string label,string heading)
        {
            await InvokeVisible(window,label);
            await PanelReady(app,heading);
        }
        await Go("Days","Days");
        await Go("Choose day","Choose day");
        var today=(await api.DayAsync(sid,default)).Today;
        app.Panel.Input=DateOnly.ParseExact(today,"yyyy-MM-dd",System.Globalization.CultureInfo.InvariantCulture)
            .AddDays(-2).ToString("yyyy-MM-dd",System.Globalization.CultureInfo.InvariantCulture);
        await Go("Open date","Days");
        const string ownerText="The wheel demo gave me a fresh idea.";
        if(fresh)
        {
            var line=app.Panel.Items.First(i=>i.Actions.Any(a=>a.Label=="Open original"));
            await InvokeVisible(window,"Open original",line.Actions.Single());
            await PanelReady(app,"Original source");
            Assert.NotEmpty(app.Panel.Items.Single().Detail);
            await Go("Back to day","Days");
            await Go("Review rewrite","Proposed account");
            await Go("Use this version","Days");
            await Go("Edit day","Edit day");
            app.Panel.Input=ownerText;
            await Go("Save my text","Days");
            await Go("Review rewrite","Proposed account");
            Assert.DoesNotContain(app.Panel.Items,i=>i.Actions.Any(b=>b.Label=="Use this version"));
            await Go("Back to day","Days");
            await Go("Review journal file","Confirm journal file");
            Assert.Contains(ownerText,app.Panel.Items.Single().Detail);
            await Go("Confirm new file","Journal receipt");
            await Until(()=>!app.Panel.Busy && !app.Journal.Loading,"Confirmed file");
            Assert.Equal("completed",app.Panel.Items.Single().Detail);
            await Go("Back to day","Days");
        }
        Assert.Contains(app.Panel.Items,i=>i.Detail==ownerText);
        await CaptureSizes(window,directory,"days");
        await Go("Remove day","Remove this day?");
        await Go("Back to day","Days");
        await ToggleGrant(app,"diary",sid,false);
        Assert.False(app.Panel.Visible);
        await ToggleGrant(app,"diary",sid,true);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Close diary");
    }

    private static async Task CheckCreativeShelf(AppModel app,Window window,string directory)
    {
        if(app.Fixture is null)throw new InvalidOperationException();
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"shelf",sid);
        async Task Go(string label,string title,object? context=null)
        {
            await InvokeVisible(window,label,context);
            await PanelReady(app,title);
        }
        await Go("What I made","Shelf");
        if(directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase))
        {
            await Go("Give ADA a brief","Choose audience");
            await Go("Open choice","New piece");
            await Go("Make a draft","Creative work");
            await Go("Develop this","Choose audience");
            await Go("Younger learners","Develop this");
            app.Panel.Input="Make a small activity";
            await Go("Make a draft","Creative work");
        }
        else
        {
            var story=app.Panel.Items.Single(x=>x.Title=="The echo experiment");
            await Go("Open piece","Creative work",story.Actions.Single());
        }
        Assert.Contains("younger learners",app.Panel.Items.First().Detail);
        Assert.Contains(app.Panel.Items,i=>i.Title=="An echo in the sand");
        await CaptureSizes(window,directory,"shelf");
        if(directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase))
        {
            string? copied=null;
            app.Panel.SyntheticPieceCopy=text=>copied=text;
            await Go("Review copy","Confirm output",app.Panel.Items.First().Actions.First(b=>b.Label=="Review copy"));
            Assert.Null(copied);
            var expected=app.Panel.Items.Single().Detail;
            await Go("Confirm copy","Shelf");
            Assert.Equal(expected,copied);
            var story=app.Panel.Items.Single(x=>x.Title=="The echo experiment");
            await Go("Open piece","Creative work",story.Actions.Single());
            var file=Path.Combine(directory,"piece.txt");
            app.Panel.SyntheticOutput=file;
            await Go("Save as file","Save as file",app.Panel.Items.First().Actions.First(b=>b.Label=="Save as file"));
            app.Panel.Input=file;
            await Go("Review destination","Confirm output");
            Assert.False(File.Exists(file));
            await Go("Confirm new text file","Shelf");
            Assert.Equal(expected,File.ReadAllText(file));
            app.Panel.SyntheticOutput=null;
            app.Panel.SyntheticPieceCopy=null;
        }
        else
        {
            await Go("Remove piece","Remove this piece?");
            await Go("Confirm removal","Shelf");
            Assert.DoesNotContain(app.Panel.Items,i=>i.Title=="The echo experiment");
        }
        await ToggleGrant(app,"shelf",sid,false);
        Assert.False(app.Panel.Visible);
        await ToggleGrant(app,"shelf",sid,true);
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"Shelf closed");
    }

    private static async Task CheckDrawing(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        await ToggleGrant(app,"drawings",sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Chat for drawing");
        chat.UseMemory=true;
        chat.Draft="Draw a comparison of two control delays.";
        chat.Send.Execute(null);
        await Until(()=>!app.Busy && !chat.Loading && chat.Draft=="","A drawing anchor");
        var answer=chat.Messages.Last();
        async Task Show(string name,string expected,object? context=null)
        {
            await InvokeVisible(window,name,context);
            await PanelReady(app,expected);
        }
        await Show("Draw","Draw example",answer);
        var plot=app.Panel.Plot!;
        Assert.Equal(plot.Trace(false),plot.Trace(true));
        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
        window.UpdateLayout();
        var slider=Visuals<Slider>(window).Single(x=>x.DataContext==plot && x.IsVisible);
        Assert.True(slider.IsTabStop && slider.Focusable && slider.IsMoveToPointEnabled);
        FocusManager.SetFocusedElement(applyScope(slider),slider);
        Assert.Same(slider,FocusManager.GetFocusedElement(applyScope(slider)));
        static DependencyObject applyScope(Slider s)=>FocusManager.GetFocusScope(s);
        Slider.IncreaseSmall.Execute(null,slider);
        Assert.Equal(1,plot.Level);
        var track=(System.Windows.Controls.Primitives.Track)slider.Template.FindName("PART_Track",slider);
        var width=track.ActualWidth;
        var thumb=track.Thumb.ActualWidth;
        var quarter=track.ValueFromPoint(new Point(thumb/2+(width-thumb)/4,track.ActualHeight/2));
        Assert.InRange(quarter,248,252);
        var peer=new SliderAutomationPeer(slider);
        Assert.Contains("milliseconds",peer.GetName());
        ((IRangeValueProvider)peer.GetPattern(PatternInterface.RangeValue)!).SetValue(250);
        Assert.Equal(250,plot.Level);
        Assert.Contains("250 ms",peer.GetHelpText());
        Assert.NotNull(plot.Picture);
        var pixels=plot.Raster();
        byte[] PixelAt(int y)
        {
            var color=new byte[4];
            pixels.CopyPixels(new Int32Rect(53,y,1,1),color,4,0);
            return color;
        }
        Assert.Equal(PixelAt(1),PixelAt(26));
        Assert.NotEqual(PixelAt(1),PixelAt(105));
        Assert.NotEqual(PixelAt(1),PixelAt(142));
        await CaptureSizes(window,directory,"drawing");
        await Show("Keep example","Draw example");
        Assert.Contains("Kept",app.Panel.Note);
        app.Panel.Clear();
        await Show("Draw","Draw example",answer);
        Assert.Equal(250,app.Panel.Plot!.Level);
        byte[]? copied=null;
        app.Panel.SyntheticImageCopy=data=>copied=data;
        await Show("Review image copy","Review PNG");
        Assert.Null(copied);
        Assert.False(app.Panel.Plot!.Movable);
        var reviewed=ExamplePlot.Encode(app.Panel.Plot.Raster());
        await Show("Confirm image copy","Draw example");
        Assert.Equal(reviewed,copied);
        var file=Path.Combine(directory,"sample.png");
        app.Panel.SyntheticOutput=file;
        await Show("Save PNG","Save PNG");
        app.Panel.Input=file;
        await Show("Review PNG","Review PNG");
        Assert.False(File.Exists(file));
        await Show("Confirm PNG","Draw example");
        Assert.Equal(reviewed,File.ReadAllBytes(file));
        app.Panel.SyntheticImageCopy=null;
        app.Panel.SyntheticOutput=null;
        await Show("Remove diagram","Remove diagram?");
        await Show("Confirm removal","Draw example");
        Assert.Equal(0,app.Panel.Plot!.Level);
        app.Panel.Clear();
        await ToggleGrant(app,"drawings",sid,false);
        Assert.False(app.Mind.Enabled("drawings",sid));
        Assert.Null(app.Panel.Plot);
    }

    private static async Task CheckCustoms(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        foreach(var key in new[]{"said_by","customs"})await ToggleGrant(app,key,sid);
        async Task Say(string line)
        {
            app.Page=Page.Chat;
            await Until(()=>!chat.Loading && !app.Busy,"Customs chat");
            chat.UseMemory=true;
            chat.ExtrasVisible=()=>app.Page==Page.Chat && window.IsVisible;
            chat.Draft="";
            chat.Edit(line,0,0,line.Length,'T');
            chat.Send.Execute(null);
            await Until(()=>!chat.Loading && !app.Busy && chat.Draft=="","Customs turn");
        }
        bool fresh=directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase);
        if(fresh)
        {
            await Say("My build joke is tiny boats follow the lamp.");
            await ToggleGrant(app,"customs",sid);
        }
        await InvokeVisible(window,"Shared customs");
        await PanelReady(app,"Shared customs");
        if(fresh)
        {
            Assert.Contains(app.Panel.Items,i=>i.Title=="Review build joke");
            await InvokeVisible(window,"Keep custom");
            await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Title=="build · joke"),"Welcomed line");
            await CaptureSizes(window,directory,"customs");
            app.Panel.Clear();
            if(!app.Mind.Enabled("ideas",sid) && !app.Mind.Enabled("goal_coaching_v1",sid))
            {
                await Say("I am in a playful mood after the build.");
                await PanelReady(app,"Shared custom");
                Assert.Equal("tiny boats follow the lamp",app.Panel.Items.Single().Title);
                await CaptureSizes(window,directory,"callback");
            }
        }
        else
        {
            await InvokeVisible(window,"Retire");
            await PanelReady(app,"Retire this custom?");
            await InvokeVisible(window,"Confirm retirement");
            await PanelReady(app,"Shared customs");
            Assert.Empty(app.Panel.Items);
        }
        app.Panel.Clear();
    }

    private static async Task CheckWeekly(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"weekly",sid);
        await InvokeVisible(window,"What changed my mind");
        await PanelReady(app,"What changed my mind");
        if(directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase) && app.Mind.Enabled("shelf",sid))
        {
            await InvokeVisible(window,"Write this week");
            await Until(()=>!app.Panel.Busy && app.Panel.Items.Any(i=>i.Title.Contains("Shelf")),"Dated creative source");
            await CaptureSizes(window,directory,"week");
            var source=app.Panel.Items.Last(i=>i.Title.Contains("Shelf"));
            await InvokeVisible(window,"Review cause",source.Actions.Single());
            await PanelReady(app,"Why this changed");
            Assert.Contains("Edition",app.Panel.Items.Single().Detail);
            await CaptureSizes(window,directory,"weekly-cause");
            await InvokeVisible(window,"Back to week");
            await PanelReady(app,"What changed my mind");
        }
        else if(!directory.EndsWith("fresh",StringComparison.OrdinalIgnoreCase) && app.Mind.Enabled("shelf",sid))
        {
            Assert.DoesNotContain(app.Panel.Items,i=>i.Title.Contains("Shelf"));
            await InvokeVisible(window,"Remove week");
            await PanelReady(app,"Remove this week?");
            await InvokeVisible(window,"Confirm removal");
            await PanelReady(app,"What changed my mind");
            Assert.Contains("removed",app.Panel.Note);
        }
        app.Panel.Clear();
    }

    private static async Task CheckTalkFlow(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        foreach(var k in new[]{"said_by","talk_flow"})await ToggleGrant(app,k,sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Flow source");
        chat.UseMemory=true;
        chat.Draft="";
        const string first="Explain the difference between", next="a sensor and an actuator.";
        chat.Edit(first,0,0,first.Length,'T');
        chat.Send.Execute(null);
        await Until(()=>app.Api?.Attempt is {Number:1} && chat.Draft=="","Confirmed live stream");
        var rid=app.Api!.Attempt!.Value.Request;
        chat.Edit(next,0,0,next.Length,'T');
        await Until(()=>chat.OfferJoin,"Offer to join the next clause");
        await CaptureSizes(window,directory,"before-join");
        await InvokeVisible(window,"Join my thought");
        try
        {
            await Until(()=>!app.Busy && chat.HasJoinedDraft && chat.CanSend,"Confirmed cancelled turn and combined draft");
        }
        catch (Xunit.Sdk.XunitException)
        {
            var observed=await app.Api.StatusAsync(rid);
            throw new Xunit.Sdk.XunitException(
                $"Join failed. Busy={app.Busy}, joined={chat.HasJoinedDraft}, send={chat.CanSend}, "+
                $"flow={chat.Flow}, memory={chat.UseMemory}, row={chat.Messages.Last().State}, "+
                $"stream={observed.StreamState}, cancelled={TalkFlow.Cancelled(observed,chat.Selected!.Id,rid)}, "+
                $"pending={app.Api.Session.Pending!=null}, draft={chat.Draft.Length}");
        }
        Assert.Equal(first+" "+next,chat.Draft);
        Assert.False(chat.Messages.Last().CanRetry);
        Assert.Equal(chat.Draft.Length,chat.Caret);
        Assert.Null(app.Api.Session.Pending);
        Assert.True(TalkFlow.Cancelled(await app.Api.StatusAsync(rid),chat.Selected!.Id,rid));
        await CaptureSizes(window,directory,"after-join");
        Assert.DoesNotContain(Visuals<Button>(window), b=>b.IsVisible &&
            b.DataContext==chat.Messages.Last() && b.Content is "Why" or "How did this help?" or "Draw");
        chat.Send.Execute(null);
        await Until(()=>!app.Busy && chat.Draft=="","Explicit send of single combined request");
        Assert.Equal(rid,chat.LastJoin?.Original);
        Assert.Equal(1,chat.LastJoin?.Attempt);
        Assert.Equal(first.Length,chat.LastJoin?.Boundary);
        Assert.Equal(RowState.Settled,chat.Messages.Last().State);
        Assert.NotEqual(rid,chat.Messages.Last().RequestId);
        await ToggleGrant(app,"talk_flow",sid,false);
        Assert.False(chat.OfferJoin);
    }

    private static async Task CheckContinuing(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        foreach(var name in new[]{"said_by","talk_flow","continue_thought"})await ToggleGrant(app,name,sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading && app.Listener.CanExtend,"Continuous drafts available");
        chat.Draft="Explain planetary motion";
        chat.Send.Execute(null);
        await Until(()=>!app.Busy && chat.Draft=="" && chat.Messages.Last().State==RowState.Settled,"Short spoken reply");
        var row=chat.Messages.Last();
        var count=chat.Messages.Count;
        var reading=app.Reader.ReadAsync(row);
        await Until(()=>app.Reader.CanContinue,"Continue command");
        await CaptureSizes(window,directory,"playing");
        await InvokeVisible(window,"Continue my thought");
        await reading;
        Assert.Equal("Explain planetary motion",chat.Draft);
        Assert.Equal(chat.Draft.Length,chat.Caret);
        Assert.True(app.Reader.CanResume);
        chat.Send.Execute(null);
        await Until(()=>chat.CheckDuplicate,"Draft needs confirmation");
        Assert.Equal(count,chat.Messages.Count);
        await CaptureSizes(window,directory,"sentence-resume");
        app.Listener.Continuous=true;
        await app.Listener.ListenAsync();
        Assert.EndsWith("I met Katherine today.",chat.Draft);
        Assert.False(chat.CheckDuplicate);
        await InvokeVisible(window,"Go on reading");
        await Until(()=>!app.Reader.CanResume && !app.Reader.Playing,"Checked sentence replay");
        Assert.Equal(count,chat.Messages.Count);
        Assert.False(app.Locked);
        chat.Draft="";
        await ToggleGrant(app,"continue_thought",sid,false);
        Assert.False(app.Listener.CanExtend);
        Assert.False(app.Listener.Continuous);
        await ToggleGrant(app,"talk_flow",sid,false);
    }

    private static async Task CheckInputs(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        var input=app.Input;
        await ToggleGrant(app,"mic_check",sid);
        app.Input.Heard(true);app.Input.Heard(true);
        Assert.Contains("Check my microphone",app.Notice);
        app.Page=Page.Settings;
        await Until(()=>input.Enabled,"Input consent");
        await InvokeVisible(window,"Check my microphone");
        await Until(()=>input.Inputs.Count==3,"Synthetic inputs");
        input.Device=input.Inputs[2];
        Assert.Equal("Synthetic array",input.Device.ToString());
        Assert.Null(app.Preferences.InputDevice);
        await InvokeVisible(window,"Use this input for dictation");
        await Until(()=>app.Preferences.InputDevice=="test-b","Local preference");
        input.Sentence=true;
        await InvokeVisible(window,"Start input check");
        await Until(()=>!input.Busy && input.Status.Contains("matched"),"Signal and optional decoder");
        var report = Visuals<TextBlock>(window).Single(t=>t.DataContext==input && t.Text==input.Status);
        report.BringIntoView();
        await CaptureSizes(window,directory,"input-report",report);
        Assert.DoesNotContain(input.Prompt,input.Status);
        input.Device=input.Inputs[0];
        await InvokeVisible(window,"Use this input for dictation");
        await Until(()=>app.Preferences.InputDevice==null,"Reset local preference");
        await InvokeVisible(window,"Stop and clear");
        await Until(()=>!input.Expanded,"Stop check");
        Assert.Empty(input.Inputs);
        Assert.Empty(input.Status);
        await ToggleGrant(app,"mic_check",sid,false);
        Assert.False(input.Enabled);
    }

    private static async Task CheckWake(AppModel app,Window window,string directory,ScriptedHearing hearing)
    {
        var wake=app.Wake;
        var sid=app.Chat.ScopeId!.Value;
        var use=app.Chat.UseMemory;
        var opened=0;
        var safe=false;
        var foreground=app.Follow.Foreground;
        app.Follow.Foreground=()=>true;
        wake.Open=()=>{opened++;return true;};
        wake.SafeWindow=()=>true;
        wake.FixtureMode=()=>safe;
        wake.FixtureProbe=()=>new(true,true,true,1000,true);
        hearing.Wake=true;
        await ToggleGrant(app,"desktop_wake",sid);
        app.Chat.UseMemory=false;
        app.Page=Page.Laptop;
        await Until(()=>wake.CanArm,"Available to arm manually");
        Assert.False(wake.Active);
        wake.AllowReview=true;
        await InvokeVisible(window,"Arm for this session");
        await Until(()=>wake.Status.StartsWith("Paused"),"Reject public mode");
        Assert.Equal(0,hearing.Open);
        safe=true;
        await Until(()=>hearing.Open==1,"Open only on verified signals");
        await InvokeVisible(window,"Pause for an hour");
        await Until(()=>hearing.Open==0 && wake.Requested && !wake.Active,"Release on pause");
        await InvokeVisible(window,"Turn wake off");
        await Until(()=>!wake.Requested,"Wake disarmed");
        var count=app.Chat.Messages.Count;
        wake.AllowReview=true;
        hearing.Allow=true;
        await InvokeVisible(window,"Arm for this session");
        await Until(()=>app.Page==Page.Chat && app.Chat.Draft=="what is gravity?","Wake opened an editable draft");
        Assert.Equal(0,hearing.Open);
        Assert.Equal(1,opened);
        await CaptureSizes(window,directory,"wake-draft");
        await Until(()=>wake.CanReview,"Review policy");
        await Task.Delay(2000);
        await InvokeVisible(window,"Reviewed · send by voice");
        await Until(()=>wake.Status.StartsWith("Review the draft"),"Reject TV instead of expected phrase");
        Assert.Equal(count,app.Chat.Messages.Count);
        Assert.Null(app.Api!.Session.Pending);
        await InvokeVisible(window,"Turn wake off");
        await Until(()=>!wake.Requested && !wake.Active,"Off after greeting");
        app.Chat.Draft="";
        app.Chat.UseMemory=use;
        app.Follow.Foreground=foreground;
        hearing.Wake=false;
        await ToggleGrant(app,"desktop_wake",sid,false);
        Assert.False(wake.Available);
    }

    private static async Task CheckCommands(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        await ToggleGrant(app,"commands",sid);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Commands loaded");
        var times=new List<double>();
        for(int n=0;n<101;n++)
        {
            var text=n%2==0?"What time is it?":"Today's date";
            chat.Edit(text,0,0,text.Length,'T');
            var sw=System.Diagnostics.Stopwatch.StartNew();
            Assert.True(await app.Actions.Submit(DraftOrigins.From(text,'T'),sid));
            times.Add(sw.Elapsed.TotalMilliseconds);
            Assert.Empty(chat.Draft);
        }
        var warm=times.Skip(1).Order().ToArray();
        Assert.True(warm[94]<100);
        await File.WriteAllTextAsync(Path.Combine(directory,"command-latency.txt"),
            FormattableString.Invariant($"100 warm WPF classifications and local dispatch in ms. Cold {times[0]:F3}, p50 {warm[49]:F3}, p95 {warm[94]:F3}, max {warm[^1]:F3}."));
        int count=chat.Messages.Count;
        async Task Direct(string body,string expected)
        {
            chat.Draft="";
            chat.Edit(body,0,0,body.Length,'T');
            await Until(()=>chat.Send.CanExecute(null),"User command ready");
            chat.Send.Execute(null);
            await PanelReady(app,expected);
            Assert.Empty(chat.Draft);
            Assert.Equal(count,chat.Messages.Count);
        }
        await Direct("Please set a timer for 30 seconds called tea.","tea");
        await CaptureSizes(window,directory,"timer");
        Assert.Single(app.Actions.Book(sid).List(DesktopActions.Now,DesktopActions.Tick));
        await InvokeVisible(window,"Undo timer");
        await Until(()=>app.Notice=="Timer cancelled.","Undo exact timer");
        Assert.Empty(app.Actions.Book(sid).List(DesktopActions.Now,DesktopActions.Tick));
        await Direct("Start a 5 minute timer called tea","tea");
        Assert.Single(app.Actions.Book(sid).List(DesktopActions.Now,DesktopActions.Tick));
        await Direct("Show timers","Timers");
        await InvokeVisible(window,"Cancel this timer");
        await Until(()=>app.Notice=="Timer cancelled.","Cancelled once");
        await Direct("Go back thirty seconds","Playback");
        await InvokeVisible(window,"Seek to 00:09:30");
        await Until(()=>app.Notice.Contains("verified"),"Synthetic player observation");
        await Direct("Volume 30","Windows output");
        await InvokeVisible(window,"Apply volume");
        await Until(()=>app.Notice=="Volume verified.","Synthetic volume read back");
        var before=await app.Api!.ModeAsync(sid);
        await Direct("Work mode","Change shared settings?");
        await InvokeVisible(window,"Apply shared change");
        await Until(()=>app.Notice.StartsWith("Verified"),"Mode reconciliation");
        var mode=await app.Api.ModeAsync(sid);
        Assert.Equal("work",mode.Selected);
        await app.Api.SetModeAsync(mode,before.Selected);
        await Direct("Note calibrate the camera","Save a note?");
        await InvokeVisible(window,"Save this note");
        await Until(()=>app.Notice.StartsWith("Note saved"),"Note receipt");
        Assert.Equal(count,chat.Messages.Count);
        chat.Edit("open Today",0,0,10,'T');
        chat.Send.Execute(null);
        await Until(()=>app.Page==Page.Today,"Opened Today");
        await ToggleGrant(app,"commands",sid,false);
        Assert.False(app.Actions.Allowed(sid));
    }

    private static async Task CheckWeather(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        var weather=app.Weather;
        var transport=new WeatherTests.Mock();
        using var api=new OpenMeteo(transport);
        weather.Now=()=>DateTimeOffset.Parse("2025-03-09T07:30:00Z");
        weather.Provider=api;
        await ToggleGrant(app,"weather",sid);
        app.Page=Page.Settings;
        Assert.Equal(0,transport.Count);
        weather.TownText="Sample Town";
        await InvokeVisible(window,"Look up town");
        await Until(()=>weather.Places.Length==2 && !weather.Busy,"Two towns");
        Assert.Null(weather.Selected);
        weather.Selected=weather.Places[0];
        await InvokeVisible(window,"Use selected town");
        await Until(()=>weather.HasTown && !weather.Busy,"Saved location");
        Assert.Equal(1,transport.Count);
        app.Page=Page.Today;
        await InvokeVisible(window,"Check weather");
        await Until(()=>weather.Report.Contains("°C") && !weather.Busy,"Weather in Today");
        await CaptureSizes(window,directory,"weather");
        app.Page=Page.Chat;
        await Until(()=>!app.Chat.Loading,"Ordinary chat");
        var count=app.Chat.Messages.Count;
        const string phrase="Will it rain tomorrow?";
        app.Chat.Draft="";
        app.Chat.Edit(phrase,0,0,phrase.Length,'T');
        app.Chat.Send.Execute(null);
        await Until(()=>app.Page==Page.Today && weather.Report.Contains("umbrella"),"Cached forecast through direct intent");
        Assert.Equal(2,transport.Count);
        Assert.Equal(count,app.Chat.Messages.Count);
        app.Page=Page.Settings;
        await InvokeVisible(window,"Forget town");
        await Until(()=>!weather.HasTown,"Cleared location");
        Assert.Null(app.Store<WeatherChoice>("weather",sid).Load());
        await ToggleGrant(app,"weather",sid,false);
        Assert.False(weather.Enabled);
        Assert.False(weather.Refresh.CanExecute(null));
        Assert.Equal(2,transport.Count);
        weather.Provider=null;
    }

    private static async Task CheckMusic(AppModel app,Window window,string directory)
    {
        var chat=app.Chat;
        var sid=chat.ScopeId!.Value;
        var music=app.Recordings;
        var player=new ControlledRecording();
        music.Source=new FakeCatalog();
        music.Pick=()=>"fake";
        music.Use(player);
        await ToggleGrant(app,"commands",sid);
        await ToggleGrant(app,"music",sid);
        app.Page=Page.Laptop;
        await Until(()=>app.Mind.CanChange,"Laptop");
        await InvokeVisible(window,"Local recordings");
        await PanelReady(app,"Local recordings");
        await InvokeVisible(window,"Choose folder");
        await PanelReady(app,"Index this folder?");
        Assert.Null(music.Store(sid).Load());
        await InvokeVisible(window,"Index this folder");
        await PanelReady(app,"Local recordings");
        Assert.Equal(301,music.Store(sid).Load()!.Items.Length);
        app.Page=Page.Chat;
        await Until(()=>!chat.Loading,"Music chat");
        int count=chat.Messages.Count;
        async Task Direct(string text,string title)
        {
            chat.Draft="";
            chat.Edit(text,0,0,text.Length,'T');
            await Until(()=>chat.Send.CanExecute(null),"Music command");
            chat.Send.Execute(null);
            await PanelReady(app,title);
            Assert.Empty(chat.Draft);
            Assert.Equal(count,chat.Messages.Count);
        }
        const string phrase="play Brújula 0 by Player 0";
        await Direct(phrase,"Choose a recording");
        Assert.False(music.Active);
        await CaptureSizes(window,directory,"music");
        await InvokeVisible(window,"Play recording",app.Panel.Items.First().Actions.Single());
        await Until(()=>app.Notice.StartsWith("Playing ·"),"Observed playback");
        Assert.Equal(RecordingTests.Catalog()[0].Id,player.Current!.StableId);
        await Direct("the other one","The other one");
        await InvokeVisible(window,"Play instead");
        await Until(()=>app.Notice.StartsWith("Playing ·"),"Observed correction");
        Assert.NotEqual(RecordingTests.Catalog()[0].Id,player.Current!.StableId);
        music.Silence();
        Assert.False(player.Active);
        player.Fail=true;
        await Direct(phrase,"Choose a recording");
        await InvokeVisible(window,"Play recording",app.Panel.Items.First().Actions.Single());
        await Until(()=>app.Notice.Contains("Could not verify"),"No false playback claim");
        Assert.Null(music.Last);
        player.Fail=false;
        await Direct("play playlist Quiet","Choose a recording");
        await InvokeVisible(window,"Start playlist");
        await Until(()=>player.Active,"Started reviewed list");
        Assert.Equal(4,player.Starts);
        Assert.True(music.EndHere(player.Current!));
        player.Finish();
        await Dispatcher.Yield();
        Assert.Equal(4,player.Starts);
        await ToggleGrant(app,"music",sid,false);
        Assert.Null(music.Store(sid).Load());
        Assert.Null(player.Current);
        await ToggleGrant(app,"commands",sid,false);
    }

    private static async Task CheckResume(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        var music=app.Recordings;
        var player=new ControlledRecording();
        var lecture=FakeCatalog.Lecture;
        await ToggleGrant(app,"commands",sid);
        await ToggleGrant(app,"music",sid);
        await ToggleGrant(app,"resume",sid);
        music.Use(player);
        music.Store(sid).Save(new("fake",[lecture]));
        app.Page=Page.Laptop;
        await Until(()=>app.Mind.CanChange,"Laptop for places");
        Assert.True(await music.Start(sid,new("lecture"),[lecture],0,default));
        await music.Sample();
        Assert.Null(music.Marks(sid).Load());
        await InvokeVisible(window,"Remember my place");
        await PanelReady(app,"Remember my place");
        await InvokeVisible(window,"Remember ADA local");
        await Until(()=>!app.Panel.Busy && music.Recent(sid)!=null,"Tracking confirmed");
        player.Current=player.Current! with {Position=724};
        await music.Sample();
        var saved=Assert.Single(music.Recent(sid)!.Rows);
        Assert.Equal(724,saved.Position);
        music.Clear();
        app.Panel.Clear();
        await InvokeVisible(window,"Remember my place");
        await PanelReady(app,"Remember my place");
        await CaptureSizes(window,directory,"saved-playback");
        await InvokeVisible(window,"Review resume");
        await PanelReady(app,"Resume this recording?");
        await InvokeVisible(window,"Play from 00:12:04");
        await Until(()=>app.Notice.Contains("Resumed within"),"Reopen approved lecture");
        Assert.Equal(724,player.Current!.Position);
        Assert.True(player.Active);
        await InvokeVisible(window,"Remember my place");
        await PanelReady(app,"Remember my place");
        await InvokeVisible(window,"Forget position");
        await PanelReady(app,"Remove saved positions?");
        await InvokeVisible(window,"Confirm removal");
        await PanelReady(app,"Remember my place");
        await music.Sample();
        Assert.Empty(music.Recent(sid)!.Rows);
        await InvokeVisible(window,"Disable and clear");
        await PanelReady(app,"Remove saved positions?");
        await InvokeVisible(window,"Confirm removal");
        await PanelReady(app,"Remember my place");
        Assert.Null(music.Recent(sid));
        await ToggleGrant(app,"resume",sid,false);
        await ToggleGrant(app,"music",sid,false);
        await ToggleGrant(app,"commands",sid,false);
        Assert.Null(player.Current);
    }

    private static async Task CheckRoutines(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        var api=app.Api!;
        await ToggleGrant(app,"commands",sid);
        await ToggleGrant(app,"routines",sid);
        app.Page=Page.Laptop;
        await Until(()=>app.Mind.CanChange,"Routines available");
        var helper=Guid.NewGuid();
        var url=$"v1/scopes/{sid:D}/station/";
        var grant=await api.Session.SendAsync<StationGrant>(HttpMethod.Put,url+"grant",new{
            OperationId=Guid.NewGuid(),ExpectedEpoch=app.Mind.State!.Epoch,HelperId=helper,
            Actions=new[]{"workspace"},PrivateDisplay=true,Review="confirm",FolderLabel="Training"
        },default);
        var panel=app.Panel;
        var store=app.Store<RoutineBook>("routines-v1",sid);
        var launches=0;
        async Task Service(string expected)
        {
            using var lifetime=new CancellationTokenSource(TimeSpan.FromSeconds(9));
            var ct=lifetime.Token;
            while(true)
            {
                await Task.Delay(80,ct);
                var packet=await api.Session.SendAsync<JsonObject>(HttpMethod.Post,url+"next",
                    new{grant.GrantId,HelperId=helper,PrivateDisplay=true},ct);
                if(packet["job"] is not JsonObject job)continue;
                var operation=Guid.Parse(job["operation_id"]!.GetValue<string>());
                Assert.Equal(expected,job["stage"]!.GetValue<string>());
                Assert.Equal("workspace",job["action"]!.GetValue<string>());
                var version=new string('a',64);
                if(expected=="apply")
                {
                    Assert.Equal(version,job["version"]!.GetValue<string>());
                    await api.Session.SendAsync<JsonObject>(HttpMethod.Post,url+"check",new{
                        grant.GrantId,HelperId=helper,PrivateDisplay=true,OperationId=operation,Version=version},ct);
                    launches++;
                }
                await api.Session.SendAsync<JsonObject>(HttpMethod.Post,url+"answer",new{
                    grant.GrantId,HelperId=helper,PrivateDisplay=true,OperationId=operation,Stage=expected,
                    Version=version,Outcome="completed"},ct);
                return;
            }
        }
        async Task Press(string label,string title,object? context=null)
        {
            await InvokeVisible(window,label,context);
            await PanelReady(app,title);
        }
        const string name="Study session";
        await Press("New routine","Routines");
        panel.Input=name;
        await Press("Start a draft","Routine draft");
        panel.Input="Open my workspace then wait 1 second and show my memory list";
        await Press("Suggest steps","Routine draft");
        Assert.Contains("Replace each",panel.Note);
        await Press("Save routine","Routine draft");
        Assert.Null(store.Load());
        var replace=panel.Items.First(i=>i.Title=="Step 1").Actions[0];
        await Press("Replace step","Routine draft",replace);
        await Press("Choose enrolled app","Choose an app");
        await Press("Choose workspace","Review replacement");
        await Press("Use replacement","Routine draft");
        panel.Input="begin the seminar";
        await Press("Add phrase","Routine draft");
        await Press("Save routine","Review routine");
        var plan=Assert.Single(store.Load()!.Entries);
        Assert.Equal(3,plan.Steps.Length);
        var title="Run "+name;
        await Press("Try it",title);
        Assert.Equal(0,launches);
        var inspect=Service("inspect");
        await Press("Confirm step","Windows approval");
        await inspect;
        await CaptureSizes(window,directory,"routine-approval");
        var apply=Service("apply");
        await Press("Approve this target",title);
        await apply;
        Assert.Equal(1,launches);
        await Press("Confirm step",title);
        Assert.Contains("Step 3",panel.Note);
        await InvokeVisible(window,"Stop routine");
        await Until(()=>!panel.Visible,"Stopped before last step");
        Assert.Equal(new[]{"done","done","stopped"},Assert.Single(store.Load()!.Logs).Results.Select(x=>x.State));
        await Press("New routine","Routines");
        await Press("Open receipt","Routine receipt");
        await CaptureSizes(window,directory,"routine-receipt");
        Assert.Equal(1,launches);
        app.Page=Page.Chat;
        var chat=app.Chat;
        await Until(()=>!chat.Loading,"Trigger routine");
        const string trigger="begin the seminar";
        chat.Draft="";
        chat.Edit(trigger,0,0,trigger.Length,'T');
        await Until(()=>chat.Send.CanExecute(null),"Routine command ready");
        chat.Send.Execute(null);
        await PanelReady(app,"Review routine");
        Assert.Equal(1,launches);
        await Press("Try it",title);
        inspect=Service("inspect");
        await Press("Confirm step","Windows approval");
        await inspect;
        apply=Service("apply");
        await Press("Approve this target",title);
        await apply;
        await Press("Confirm step",title);
        await Press("Confirm step","Routine result");
        Assert.Equal(2,launches);
        Assert.All(store.Load()!.Logs[0].Results,r=>Assert.Equal("done",r.State));
        await Press("View receipt","Routine receipt");
        await Press("All routines","Routines");
        await Press("Review routine","Review routine");
        await Press("Delete routine","Delete this routine?");
        await Press("Delete routine and receipts","Routines");
        Assert.Empty(store.Load()!.Logs);
        panel.Input="Question only";
        await Press("Start a draft","Routine draft");
        panel.Input="What is a pattern?";
        await Press("Ask ADA","Routine draft");
        await Press("Save routine","Review routine");
        await Press("Try it","Run Question only");
        await Press("Confirm step","Routine result");
        Assert.Contains(panel.Items,x=>x.Detail=="Open the workspace again.");
        Assert.Equal(2,launches);
        await api.Session.SendAsync<StationGrant>(HttpMethod.Post,url+"revoke",
            new{OperationId=Guid.NewGuid(),grant.GrantId},default);
        await ToggleGrant(app,"routines",sid,false);
        Assert.False(panel.Visible);
        await ToggleGrant(app,"commands",sid,false);
    }

    private static async Task CheckGrowth(AppModel app,Window window,string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        bool graph=app.Mind.Options.Any(x=>x.Option.Feature=="drawings");
        foreach(var key in new[]{"time_sense","forget","memory_changes","growth"})await ToggleGrant(app,key,sid);
        if(graph)await ToggleGrant(app,"drawings",sid);
        Assert.Null(ExamplePlot.Columns([null,1]));
        Assert.Null(ExamplePlot.Columns([-1,4]));
        Assert.Null(ExamplePlot.Columns([0,0,0]));
        Assert.NotNull(ExamplePlot.Columns([1,2,3]));
        var first=await app.Api!.GrowthAsync(sid,default);
        var id=await AddTestFact(app,sid,"training_"+Guid.NewGuid().ToString("N")[..8],"brass");
        var now=await app.Api.GrowthAsync(sid,default);
        Assert.NotEqual(first.Stamp,now.Stamp);
        Assert.Equal(first.Weeks.First().Cells[0].Count+1,now.Weeks.First().Cells[0].Count);
        await InvokeVisible(window,"What I learned");
        await PanelReady(app,"Growth");
        Assert.Equal(12,app.Panel.Items.Length);
        Assert.Equal(graph,app.Panel.HasGrowthChart);
        await CaptureSizes(window,directory,"growth");
        var week=app.Panel.Items.First().Actions.Single();
        await InvokeVisible(window,"Inspect week",week);
        await PanelReady(app,"Week in detail");
        var cell=app.Panel.Items.Single(x=>x.Title.StartsWith("Kept facts"));
        await InvokeVisible(window,"See evidence",cell.Actions.Single());
        await PanelReady(app,"Growth evidence");
        var weekData=now.Weeks.First();
        var evidence=await app.Api.GrowthAsync(sid,default,now.Stamp,weekData.Start,weekData.Cells[0].Metric,0);
        var index=Array.FindIndex(evidence.Items,x=>x.Id==id && x.Included);
        Assert.True(index>=0);
        var visible=app.Panel.Items[index+1];
        Assert.EndsWith(evidence.Items[index].Label,visible.Title);
        Assert.Equal("Counted this week",visible.Detail);
        Assert.DoesNotContain(id.ToString(),visible.Title+visible.Detail);
        await AddTestFact(app,sid,"training_"+Guid.NewGuid().ToString("N")[..8],"carbon");
        await app.Panel.RecheckAsync(app.Api);
        Assert.False(app.Panel.Visible);
        await ToggleGrant(app,"growth",sid,false);
        Assert.False(app.Mind.Enabled("growth",sid));
        if(graph)await ToggleGrant(app,"drawings",sid,false);
        await ToggleGrant(app,"memory_changes",sid,false);
        await ToggleGrant(app,"forget",sid,false);
    }

    private static async Task CheckRecovery(AppModel app, Window window, string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        foreach(var key in new[]{"status","trace","backup_state","recovery"}) await ToggleGrant(app,key,sid);
        app.Page=Page.Settings;
        await InvokeVisible(window,"Move ADA");
        await PanelReady(app,"Move ADA");
        Assert.Contains("Simulation",app.Panel.Note);
        await CaptureSizes(window,directory,"move");
        app.Panel.Close.Execute(null);
        await InvokeVisible(window,"Practise recovery");
        await PanelReady(app,"Practise recovery");
        await InvokeVisible(window,"Confirm isolated restore");
        await PanelReady(app,"Recovery result");
        Assert.Contains("Simulation",app.Panel.Note);
        await CaptureSizes(window,directory,"drill");
        app.Panel.Close.Execute(null);
        await ToggleGrant(app,"recovery",sid,false);
        app.Page=Page.Settings;
        await InvokeVisible(window,"Practise recovery");
        Assert.False(app.Panel.Visible);
    }

    private static async Task CheckRover(AppModel app, Window window, string directory)
    {
        var sid=app.Chat.ScopeId!.Value;
        await ToggleGrant(app,"demo",sid);
        app.Page=Page.Settings;
        var control=app.Api!.Session.Owner;
        var store=Path.Combine(directory,"profile");
        Directory.CreateDirectory(store);
        File.WriteAllText(Path.Combine(store,"rover-control.txt"),Guid.NewGuid().ToString());
        string[] Files()=>Directory.GetFiles(store,"*",SearchOption.AllDirectories)
            .OrderBy(x=>x).Select(f=>f+Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(File.ReadAllBytes(f)))).ToArray();
        var initial=Files();
        await InvokeVisible(window,"Demo");
        await Until(()=>window.OwnedWindows.OfType<DemoWindow>().Any(),"Rover launch");
        var demo=window.OwnedWindows.OfType<DemoWindow>().Single();
        async Task Ready(int i)
        {
            for(int n=0;n<1600 && demo.SceneIndex!=i && demo.Problem=="" && demo.IsVisible;n++) await Task.Delay(30);
            Assert.True(demo.SceneIndex==i && demo.IsVisible,"Scene "+i+" · "+demo.Problem);
        }
        await Ready(1);
        var first=demo.Profile;
        Assert.NotNull(first);
        for(int i=1;i<=5;i++)
        {
            if(i!=1)await InvokeVisible(demo,"Next scene");
            await Ready(i);
            if(i==4)
            {
                await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
                demo.UpdateLayout();
                await Capture(demo,directory,"demo-4-initial");
                var knob=Visuals<Slider>(demo).Single(s=>s.IsVisible);
                ((IRangeValueProvider)new SliderAutomationPeer(knob).GetPattern(PatternInterface.RangeValue)!).SetValue(290);
                Assert.Equal(290,demo.Plot!.Level);
            }
            await CaptureSizes(demo,directory,"demo-"+i);
        }
        await InvokeVisible(demo,"2  Challenge");
        await Ready(2);
        var runtime=Required("ADA_ROVER_ROOT");
        try
        {
            Environment.SetEnvironmentVariable("ADA_ROVER_ROOT",null);
            await InvokeVisible(demo,"Reset demo");
            await Until(()=>demo.Problem.Contains("runtime missing"),"Failed reset stops with a clear status");
            Assert.Null(demo.Profile);
        }
        finally { Environment.SetEnvironmentVariable("ADA_ROVER_ROOT",runtime); }
        await InvokeVisible(demo,"Reset demo");
        await Ready(1);
        Assert.NotEqual(first,demo.Profile);
        await InvokeVisible(demo,"5  Silence");
        await Ready(5);
        await InvokeVisible(demo,"End demo");
        await demo.Cleanup;
        Assert.False(demo.IsVisible);
        Assert.Equal(control,app.Api.Session.Owner);
        Assert.Equal(initial,Files());
        await ToggleGrant(app,"demo",sid,false);
        app.Page=Page.Settings;
        await InvokeVisible(window,"Demo");
        Assert.Empty(window.OwnedWindows.OfType<DemoWindow>());
    }

    private static async Task CheckZone(AppModel app, Window window, string directory)
    {
        var mind = app.Mind;
        app.Page = Page.Mind;
        await Until(() => mind.CanChange, "Clock preferences");
        var fresh = directory.EndsWith("fresh", StringComparison.OrdinalIgnoreCase);
        if (fresh)
        {
            Assert.Contains("Following Windows", mind.CurrentTimeZone);
            Assert.Equal("UTC", mind.EditZone);
            mind.EditZone = "Europe/Paris";
            mind.UseZone.Execute(null);
            await Until(() => mind.CanChange && mind.ClockChanged, "Explicit zone saved");
        }
        Assert.True(mind.ClockChanged);
        Assert.Contains("Europe/Paris", mind.CurrentTimeZone);
        var group=All<Expander>(window).Single(x=>x.IsVisible && Equals(x.Header,"Time and pauses"));
        group.IsExpanded=true;
        window.UpdateLayout();
        var input = All<TextBox>(window).Single(box => box.IsVisible &&
            new TextBoxAutomationPeer(box).GetName() == "IANA time zone");
        input.BringIntoView();
        await Capture(window, directory, "clock");
        group.IsExpanded=false;
        if (!fresh)
        {
            mind.FollowZone.Execute(null);
            Assert.Equal("UTC", mind.EditZone);
            mind.UseZone.Execute(null);
            await Until(() => !mind.ClockChanged && mind.CanChange, "Travel confirmed");
        }
        app.Page = Page.Chat;
    }

    private static async Task CheckOrigin(AppModel app, Window window, string directory)
    {
        var api = app.Api!;
        var view = app.Chat;
        var chat = view.Selected!;
        var mind = app.Mind;
        if (directory.EndsWith("fresh", StringComparison.OrdinalIgnoreCase))
        {
            Assert.True(mind.Enabled("said_by", chat.ScopeId));
            app.Page = Page.Chat;
            await Until(() => !view.Loading, "Chat loaded");
            const string direct = "I like mint 🌱.";
            const string first = "  " + direct + " ";
            const string mixed = first + "A newspaper quoted me.";
            const string draft = mixed + " I tried tea.  ";
            view.UseMemory = true;
            var editor = All<TextBox>(window).Single(b => b.IsVisible && b.Name == "Composer");
            var composition = new TextComposition(InputManager.Current, editor, first);
            editor.RaiseEvent(new TextCompositionEventArgs(Keyboard.PrimaryDevice, composition)
                { RoutedEvent = TextCompositionManager.PreviewTextInputEvent });
            editor.SelectedText = first;
            editor.CaretIndex = first.Length;
            var paste = new DataObject(DataFormats.UnicodeText, mixed[first.Length..]);
            editor.RaiseEvent(new DataObjectPastingEventArgs(paste, false, DataFormats.UnicodeText));
            editor.SelectedText = mixed[first.Length..];
            Assert.Equal(mixed, view.Draft);
            view.Hear(draft, mixed.Length);
            view.Selected = view.Conversations.First(row => row.Id != chat.Id);
            view.Selected = chat;
            await Until(() => !view.Loading && view.CanSend, "Draft restored");
            Assert.Equal(draft, view.Draft);
            view.Send.Execute(null);
            await Until(() => !app.Busy && view.Draft == "", "Mixed message sent");
            var message = (await api.HistoryAsync(chat.Id)).Single(e => e.Content == draft.Trim() && e.Role == "user");
            var detail = await api.OriginsAsync(message.Id, default);
            Assert.Equal(["typed", "pasted", "dictated"], detail.Spans.Select(s => s.Origin));
            Assert.Equal([true, false, false], detail.Spans.Select(s => s.Eligible));
            await api.Session.SendAsync<JsonObject>(HttpMethod.Post, $"v1/scopes/{chat.ScopeId}/claims",
                new { ClaimId = Guid.NewGuid(), SourceVersionId = message.Id, SpanStart = 0, SpanEnd = 14,
                    Subject = "Sam", Predicate = "herb", Value = "mint", Kind = "preference" }, default);
        }
        app.Page = Page.Memory;
        await Until(() => !app.Memory.Loading && app.Memory.Facts.Any(f => f.Predicate == "herb"), "Claim loaded");
        var fact = app.Memory.Facts.Single(f => f.Predicate == "herb");
        app.Memory.Inspect.Execute(fact);
        await Until(() => app.Memory.HasOrigin, "Original wording");
        Assert.StartsWith("Typed", app.Memory.Origin);
        Assert.DoesNotContain("newspaper", app.Memory.Origin);
        await Capture(window, directory, "source-detail");
        var width = window.Width;
        var height = window.Height;
        window.Width = window.MinWidth;
        window.Height = window.MinHeight;
        await Capture(window, directory, "source-minimum");
        await Capture(window, directory, "source-double", 2);
        window.Width = width;
        window.Height = height;
        app.Page = Page.Chat;
        Assert.Empty(app.Memory.Origin);
    }

    private static async Task CheckMind(AppModel app, Window window, string directory)
    {
        await Until(() => app.Mind.CanChange, "Mind loaded");
        var mind = app.Mind;
        Assert.False(mind.State!.PauseChoices);
        Assert.True(mind.FreedomOn);
        Assert.DoesNotContain("Could not clear saved places",app.Notice);
        Assert.True(mind.Options.Single(row => row.Option.Feature == "mind").Option.Effective);
        Assert.InRange(mind.PermissionGroups.Count(), 1, 8);
        if (directory.EndsWith("fresh", StringComparison.OrdinalIgnoreCase))
        {
            var master=All<CheckBox>(window).Single(box=>box.IsVisible && box.Content is "ADA’s freedom");
            var switcher=(IToggleProvider)new CheckBoxAutomationPeer(master).GetPattern(PatternInterface.Toggle)!;
            await Until(()=>master.IsEnabled && mind.Freedom.CanExecute(null),"Freedom ready");
            async Task Switch(bool on)
            {
                switcher.Toggle();
                await Until(()=>master.IsChecked==on,"Freedom visual state");
                await Until(()=>mind.CanChange && mind.FreedomOn==on,"Server freedom="+on);
                await Until(()=>mind.Freedom.CanExecute(null),"Freedom command settled");
                CommandManager.InvalidateRequerySuggested();
                await Until(()=>master.IsEnabled,"Freedom re-enabled");
                Assert.Equal(on,(await app.Api!.FeaturesAsync(mind.State!.ScopeId)).Freedom);
            }
            await Switch(false);
            Assert.All(mind.Options, row => Assert.False(row.Option.Effective));
            await Switch(true);
            if (mind.CanUpgrade)
            {
                mind.Upgrade.Execute(null);
                await Until(() => !mind.CanUpgrade && mind.CanChange, "Legacy chat upgraded");
            }
            Assert.True((await app.Api!.PromptAsync(app.Chat.Selected!.Id, null, default)).Enabled);
            var session = app.Api.Session;
            const string policy = "v1/curiosity/policy";
            var setup = await session.SendAsync<JsonObject>(HttpMethod.Get, policy, null, default);
            var settings = setup["settings"]!.AsObject();
            settings["enabled"] = true;
            settings["chat_enabled"] = true;
            settings["frequency"] = "every_reply";
            settings["topics"]!["work"] = "enabled";
            await session.SendAsync<JsonObject>(HttpMethod.Post, policy,
                new { OperationId = Guid.NewGuid(), ExpectedRevision = setup["revision"]!.GetValue<int>(), Settings = settings }, default);
            var active = await session.SendAsync<JsonObject>(HttpMethod.Get, policy, null, default);
            var request = Guid.NewGuid();
            await session.SendAsync<JsonObject>(HttpMethod.Post, $"v1/conversations/{app.Chat.Selected.Id}/messages",
                new { RequestId = request, Content = "I have a moment to think.", UseMemory = true }, default);
            var offer = await session.SendAsync<JsonObject>(HttpMethod.Post, $"v1/scopes/{mind.Space!.Id}/curiosity/questions",
                new { OperationId = Guid.NewGuid(), PolicyRevision = active["revision"]!.GetValue<int>(),
                    Channel = "chat", Topic = "interests", RequestId = request }, default);
            Assert.Equal("created", offer["state"]!.GetValue<string>());
            await mind.LoadAsync();
            Assert.Contains(mind.Decisions, item => item.Entry.Outcome == "authorized" && item.Entry.CanStop);
            mind.Topic.Execute(mind.Decisions.First(d => d.Entry.CanStop));
            await Until(() => mind.CanChange && mind.Decisions.Any(d => d.Entry.CanResume && mind.Topic.CanExecute(d)), "Topic paused");
            mind.Topic.Execute(mind.Decisions.First(d => d.Entry.CanResume));
            await Until(() => mind.CanChange && mind.Decisions.Count(d => d.Entry.CanStop) == 1, "Topic resumed");
        }
        else Assert.False(mind.CanUpgrade);
        Assert.True(mind.HasDecisions);
        var diary=All<Button>(window).Single(x=>x.IsVisible && x.CommandParameter as string=="choices");
        Assert.Equal("What ADA did", new ButtonAutomationPeer(diary).GetName());
        diary.Command.Execute("choices");
        await Until(()=>app.Panel.Visible && !app.Panel.Busy && app.Panel.Title=="What ADA did", "Diary");
        await Capture(window,directory,"choice-diary");
        app.Panel.Clear();
        var mindPage=Visuals<MindView>(window).Single(x=>x.IsVisible);
        var visible=All<Control>(mindPage).Count(x=>x.IsVisible && x is Button or CheckBox or Expander or ComboBox);
        Assert.InRange(visible,4,12);
        var time=All<Expander>(mindPage).Single(x=>x.IsVisible && Equals(x.Header,"Time and pauses"));
        time.IsExpanded=true;
        window.UpdateLayout();
        var button = All<Button>(window).Single(b => b.IsVisible && b.Command == mind.Choices);
        await Until(() => button.IsEnabled, "Pause command finished requerying");
        var peer = new ButtonAutomationPeer(button);
        Assert.StartsWith("Pause", peer.GetName());
        ((IInvokeProvider)peer.GetPattern(PatternInterface.Invoke)!).Invoke();
        await Until(() => mind.State?.PauseChoices == true && mind.CanChange, "Pause reached server");
        Assert.False(mind.Options.Single(row => row.Option.Feature == "mind").Option.Effective);
        var (width, height) = (window.Width, window.Height);
        window.Width = window.MinWidth;
        window.Height = window.MinHeight;
        await Capture(window, directory, "mind-minimum");
        await Capture(window, directory, "mind-double", 2);
        var choice = All<ComboBox>(window).Single(box => box.IsVisible && new ComboBoxAutomationPeer(box).GetName() == "Space for decisions");
        Assert.True(choice.IsTabStop && choice.Focusable);
        Assert.NotNull(choice.PredictFocus(FocusNavigationDirection.Down));
        var shortcut = window.InputBindings.OfType<KeyBinding>().Single(binding => binding.Key == Key.K &&
            binding.Modifiers == ModifierKeys.Control);
        Assert.Same(app.Finder.Toggle, shortcut.Command);
        DisplayOptions.Apply(true, false);
        await Capture(window, directory, "mind-contrast");
        Assert.Equal(SystemColors.WindowBrush, window.Background);
        Assert.Equal(SystemColors.WindowTextBrush, window.Foreground);
        var selected = All<RadioButton>(window).Single(b => b.IsVisible && Equals(b.Content, "Mind"));
        Assert.True(selected.IsChecked);
        Assert.Equal(SystemColors.WindowTextBrush, selected.Foreground);
        Assert.False(DisplayOptions.Motion);
        Assert.All(All<Orb>(window).Where(orb => orb.IsVisible), orb => Assert.False(orb.HasAnimatedProperties));
        DisplayOptions.Apply(false, false);
        Assert.False(DisplayOptions.Motion);
        DisplayOptions.Apply(SystemParameters.HighContrast, SystemParameters.ClientAreaAnimation);
        window.Width = width;
        window.Height = height;
        mind.Choices.Execute(null);
        await Until(() => mind.State?.PauseChoices == false && mind.CanChange, "Choices resumed");
        time.IsExpanded=false;
    }
}
