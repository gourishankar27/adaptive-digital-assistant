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

    internal static async Task Capture(Window window, string directory, string name, int scale = 1)
    {
        await Dispatcher.Yield(DispatcherPriority.ApplicationIdle);
        var root = (FrameworkElement)window.Content;
        root.UpdateLayout();
        var bitmap = new RenderTargetBitmap((int)root.ActualWidth * scale, (int)root.ActualHeight * scale,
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
        var app = new AppModel(new PreferenceFile(profile, transient: true), profile,
            new Startup(new FixtureStartup(), ""), fixture: plan.Fixture);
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
                var features = !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("ADA_WPF_FEATURES"));
                Assert.Equal(features, app.Mind.Available);
                if (features && owner == "casey") Assert.Equal(0, app.Mind.State!.Revision);
                if (owner == "sam")
                {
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
                        await Capture(window, destination, "page-" + page);
                    }
                    app.Page = Page.Chat;
                    await Capture(window, destination, "normal");
                    window.Width = window.MinWidth;
                    window.Height = window.MinHeight;
                    await Capture(window, destination, "minimum");
                    await Capture(window, destination, "double", 2);
                }
                app.Chat.Draft = "Transient synthetic draft";
                await app.LockAsync(true);
                Assert.Empty(app.Chat.Draft);
                Assert.Empty(app.Chat.Conversations);
                Assert.Empty(app.Chat.Messages);
                Assert.False(app.Mind.Available);
                Assert.Empty(app.Mind.Spaces);
                Assert.Empty(app.Mind.Options);
                Assert.Empty(app.Mind.Decisions);
                await app.LockAsync(false);
                await app.SignOutAsync();
                Assert.True(app.NeedsSignIn);
            }
        }
        finally { window.Hide(); }
    }

    private static async Task CheckMind(AppModel app, Window window, string directory)
    {
        await Until(() => app.Mind.CanChange, "Mind loaded");
        var mind = app.Mind;
        var start = mind.State!.Revision;
        Assert.False(mind.State.PauseChoices);
        var option = mind.Options.Single(row => row.Option.Feature == "mind");
        if (start == 0)
        {
            Assert.False(option.Option.Enabled);
            Assert.True(mind.Toggle.CanExecute(option));
            mind.Toggle.Execute(option);
            await Until(() => mind.State?.Revision == 1 && mind.CanChange, "Space consent");
        }
        Assert.True(mind.Options.Single(row => row.Option.Feature == "mind").Option.Effective);
        if (start == 0)
        {
            Assert.True(mind.CanUpgrade);
            mind.Upgrade.Execute(null);
            await Until(() => !mind.CanUpgrade && mind.CanChange, "Feature prompt enabled");
            Assert.True((await app.Api!.PromptAsync(app.Chat.Selected!.Id, null, default)).Enabled);
            var session = app.Api.Session;
            const string policy = "v1/curiosity/policy";
            var setup = await session.SendAsync<JsonObject>(HttpMethod.Get, policy, null, default);
            var settings = setup["settings"]!.AsObject();
            settings["enabled"] = true;
            settings["chat_enabled"] = true;
            settings["frequency"] = "every_reply";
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
            mind.Topic.Execute(mind.Decisions[0]);
            await Until(() => mind.CanChange && mind.Decisions.Any(d => d.Entry.CanResume), "Topic paused");
            mind.Topic.Execute(mind.Decisions.First(d => d.Entry.CanResume));
            await Until(() => mind.CanChange && mind.Decisions.Count(d => d.Entry.CanStop) == 1, "Topic resumed");
        }
        else Assert.False(mind.CanUpgrade);
        Assert.True(mind.HasDecisions);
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
        Assert.Equal(Page.Mind, shortcut.CommandParameter);
        Assert.Same(app.Go, shortcut.Command);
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
    }
}
