using Ada.Desktop.Models;
using Ada.Desktop.Shell;

namespace Ada.Client.Tests;

public sealed class FixtureBoundaryTests
{
    private static readonly string Run = Guid.NewGuid().ToString("N");

    [Theory]
    [InlineData("--profile")]
    [InlineData("--profile bad-name")]
    [InlineData("--profile ../owner")]
    [InlineData("--profile Owner")]
    [InlineData("--profile one --profile two")]
    [InlineData("--profile owner --fixture 18770")]
    [InlineData("--profile AdaTest123 --fixture 8000")]
    [InlineData("--profile AdaTest123 --fixture 18764")]
    [InlineData("--profile AdaTest123 --fixture 11434")]
    [InlineData("--profile AdaTest123 --fixture -1")]
    [InlineData("--fixture 18770")]
    [InlineData("--profile AdaTest123 --fixture 18770 --tray")]
    public void Bad_test_arguments_never_open_the_owner(string line)
    {
        Assert.Null(DesktopLaunch.Parse(line.Split(' '), Run));
    }

    [Fact]
    public void Fixture_requires_a_separate_identity_and_profile()
    {
        string[] args = ["--profile", "AdaTest123", "--fixture", "18770"];
        Assert.Null(DesktopLaunch.Parse(args, null));
        Assert.Null(DesktopLaunch.Parse([], Run));
        Assert.Null(DesktopLaunch.Parse(["--profile", ""], null));
        Assert.Equal("owner", DesktopLaunch.Parse(["--tray"], null)!.Profile);
        Assert.Equal("test", DesktopLaunch.Parse(["--profile", "test"], null)!.Profile);
        var launch = DesktopLaunch.Parse(args, Run)!;
        Assert.Equal("http://127.0.0.1:18770", launch.Fixture!.Text);
        Assert.Equal("AdaTest123", launch.Profile);
        Assert.True(launch.Matches(new FixtureIdentity("ada-windows-test-v1", Run)));
        Assert.False(launch.Matches(new FixtureIdentity("ada-windows-test-v1", Guid.NewGuid().ToString("N"))));
        Assert.False(launch.Matches(new FixtureIdentity("other", Run)));
    }

    [Fact]
    public async Task Fixture_disables_discovery_and_credential_retargeting()
    {
        var address = DesktopLaunch.Parse(["--profile", "AdaTest123", "--fixture", "18770"], Run)!.Fixture!;
        var file = new PreferenceFile("AdaTest123", transient: true);
        var app = new AppModel(file, "AdaTest123", new Startup(new FixtureStartup(), ""), fixture: address);
        await app.SignIn.FindAsync();
        Assert.Equal(address.Text, app.SignIn.Address);
        Assert.True(ServerAddress.TryParse("http://127.0.0.1:8000", out var other, out _));
        var ex = await Assert.ThrowsAsync<AdaException>(() => app.SignInAsync(other!, "sam", "unused"));
        Assert.Equal(Failure.Invalid, ex.Failure);
        Assert.Null(app.Api);
        app.Settings.StartWithWindows = true;
        Assert.False(app.Settings.StartWithWindows);
        Assert.False(app.Preferences.Notify);
        Assert.False(app.Preferences.Shortcut);
    }
}
