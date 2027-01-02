using System.IO;
using System.Windows.Threading;
using System.Xml.Linq;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;

namespace Ada.Client.Tests;

public class ReminderNoticeTests
{
    private sealed class NoStartup : IStartupList
    {
        public string? Get(string name) => null;
        public void Set(string name, string command) { }
        public void Remove(string name) { }
    }

    [Fact]
    public void A_reminder_is_marked_as_one_and_has_the_button_windows_requires()
    {
        var toast = XElement.Parse(WindowsNotices.Content("ADA reminder", "You have <one> & more", reminder: true));
        Assert.Equal("reminder", toast.Attribute("scenario")?.Value);
        Assert.Equal(["Open ADA", "Close"], toast.Descendants("action").Select(a => a.Attribute("content")!.Value));
        Assert.Equal("You have <one> & more", toast.Descendants("text").Last().Value);
    }

    [Fact]
    public void Another_notice_is_ordinary() =>
        Assert.Null(XElement.Parse(WindowsNotices.Content("ADA answered", "Ready", reminder: false)).Attribute("scenario"));

    [Fact]
    public Task Each_reminder_is_announced_once_even_when_it_came_due_behind_the_lock_screen() =>
        OnDispatcher(Run);

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public Task Outstanding_heartbeat_cannot_skip_unlock_or_disconnect_the_next_sign_in(bool switchOwner) =>
        OnDispatcher(async () =>
        {
            var profile = Directory.CreateTempSubdirectory("ada-heartbeat-");
            try
            {
                var fake = new FakeAda();
                fake.Route = call => call.Path is "/v1/conversations" or "/v1/scopes" ? FakeAda.Json("[]") : null;
                var app = new AppModel(new PreferenceFile(profile.FullName), "fixture", new Startup(new NoStartup(), "test"));
                Assert.True(ServerAddress.TryParse("http://127.0.0.1:18770", out var address, out _));
                app.Attach(address, fake.Open().Api);
                await app.SignInAsync(address, "first", "testing-only");
                var release = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
                var started = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
                fake.BeforeAnswer = call =>
                {
                    if (call.Path != "/health/ready" || !started.TrySetResult()) return Task.CompletedTask;
                    return release.Task;
                };
                app.Chat.NewSpace = new Space(Guid.NewGuid(), "First scope");
                var poll = app.BeatAsync();
                await started.Task.WaitAsync(TimeSpan.FromSeconds(3));
                if (switchOwner)
                {
                    await app.SignOutAsync();
                    Assert.Null(app.Chat.NewSpace);
                    fake.Me = Guid.NewGuid();
                    await app.SignInAsync(address, "other", "testing-only");
                }
                else
                {
                    await app.LockAsync(true);
                    Assert.Null(app.Chat.NewSpace);
                    await app.LockAsync(false);
                }
                fake.Ready = false;
                release.SetResult();
                await poll;
                Assert.Equal(2, fake.Count("/v1/conversations"));
                Assert.Equal(Link.Online, app.Link);
                Assert.Equal(fake.Me, app.Api?.Session.Owner?.Id);
                await app.SignOutAsync();
            }
            finally { profile.Delete(recursive: true); }
        });

    private static async Task OnDispatcher(Func<Task> check)
    {
        var done = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var thread = new Thread(() =>
        {
            var ui = Dispatcher.CurrentDispatcher;
            SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext(ui));
            ui.BeginInvoke(async () =>
            {
                try { await check(); done.SetResult(); }
                catch (Exception error) { done.SetException(error); }
                finally { ui.BeginInvokeShutdown(DispatcherPriority.Background); }
            });
            Dispatcher.Run();
        }) { IsBackground = true };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        await done.Task.WaitAsync(TimeSpan.FromSeconds(30));
    }

    private static async Task Run()
    {
        var profile = Directory.CreateTempSubdirectory("ada-reminder-");
        try
        {
            var inbox = new List<Guid>();
            var fake = new FakeAda();
            fake.Route = call => call.Path switch
            {
                "/v1/capabilities" => FakeAda.Json("""{"api_version":"v1","authority":"server","chat":true,"streaming":true,"scheduling_protocol":"ada-scheduling-v1"}"""),
                "/v1/scheduling/policy" => FakeAda.Json("""{"revision":1,"enabled":true,"globally_enabled":true}"""),
                "/v1/scheduling/inbox" => FakeAda.Json("[" + string.Join(",", inbox.Select(id =>
                    $$"""{"id":"{{id}}","scope_id":"{{id}}","kind":"reminder","text":"private text","state":"unread","available_at":1,"expires_at":9999999999999}""")) + "]"),
                "/v1/conversations" or "/v1/scopes" => FakeAda.Json("[]"),
                _ => null
            };
            var app = new AppModel(new PreferenceFile(profile.FullName), "fixture", new Startup(new NoStartup(), "test"));
            var notices = new List<string>();
            var handled = 0;
            app.Announce += (title, text, _) => notices.Add($"{title}: {text}");
            app.RemindersHandled += () => handled++;
            Assert.True(ServerAddress.TryParse("http://127.0.0.1:18770", out var address, out _));
            app.Attach(address, fake.Open().Api);
            inbox.Add(Guid.NewGuid());
            await app.SignInAsync(address, "sam", "not-a-real-password");
            await app.BeatAsync();
            Assert.Empty(notices); // It was waiting before the app looked, so Today shows it.

            inbox.Add(Guid.NewGuid());
            await app.BeatAsync();
            await app.BeatAsync();
            Assert.Equal(["ADA reminder: You have a reminder waiting."], notices);

            await app.LockAsync(true);
            inbox.Add(Guid.NewGuid());
            await app.BeatAsync();
            Assert.Single(notices);
            await app.LockAsync(false);
            Assert.Equal(2, notices.Count);

            inbox.Clear();
            await app.BeatAsync();
            Assert.Equal(1, handled);
            await app.SignOutAsync();
        }
        finally { profile.Delete(recursive: true); }
    }
}
