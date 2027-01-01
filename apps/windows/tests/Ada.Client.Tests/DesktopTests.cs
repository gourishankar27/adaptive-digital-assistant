using Ada.Desktop.Models;
using Ada.Desktop.Shell;

namespace Ada.Client.Tests;

public class DesktopTests
{
    [Fact]
    public void Fictional_demo_checks_a_separate_server_kind_and_fresh_identity()
    {
        var id="Rover"+Guid.NewGuid().ToString("N");
        Assert.True(RoverService.Matches(new(RoverService.Kind,id),id));
        Assert.False(RoverService.Matches(new("ada-windows-test-v1",id),id));
        Assert.False(RoverService.Matches(new(RoverService.Kind,id),id+"X"));
        Assert.False(RoverService.Matches(new(RoverService.Kind,id),"Rover"+Guid.NewGuid().ToString("N")));
        Assert.False(RoverService.Matches(new(RoverService.Kind,"owner"),"owner"));
    }

    private sealed class List : IStartupList
    {
        public Dictionary<string, string> Items { get; } = [];
        public string? Get(string name) => Items.GetValueOrDefault(name);
        public void Set(string name, string command) => Items[name] = command;
        public void Remove(string name) => Items.Remove(name);
    }

    [Fact]
    public void Starting_with_windows_is_off_until_turned_on()
    {
        var list = new List();
        var startup = new Startup(list, @"C:\Apps\ADA.exe");
        Assert.False(startup.IsOn);
        Assert.Empty(list.Items);
        startup.Turn(true);
        Assert.Equal("\"C:\\Apps\\ADA.exe\" --tray", list.Items["ADA"]);
        Assert.True(startup.IsOn);
        startup.Turn(false);
        Assert.Empty(list.Items);
    }

    [Fact]
    public void Turning_it_off_leaves_another_programs_entry_alone()
    {
        var list = new List { Items = { ["ADA"] = "\"D:\\Other\\ADA.exe\"" } };
        var startup = new Startup(list, @"C:\Apps\ADA.exe");
        Assert.False(startup.IsOn);
        startup.Turn(false);
        Assert.Single(list.Items);
    }

    [Theory]
    [InlineData("Plan  my\nweek", "Plan my week")]
    [InlineData("Write a long and friendly note to everyone who helped with the move last weekend", "Write a long and friendly note to everyone who…")]
    public void Titles_come_from_the_first_message(string text, string title) => Assert.Equal(title, Words.TitleFrom(text));

    [Fact]
    public void A_title_never_splits_an_emoji()
    {
        var title = Words.TitleFrom(new string('a', 46) + "😀😀😀😀");
        Assert.DoesNotContain(title, c => char.IsSurrogate(c) && !title.Contains("😀"));
        Assert.EndsWith("…", title);
    }

    [Theory]
    [InlineData(16)]
    [InlineData(20)]
    [InlineData(32)]
    public void The_tray_icon_is_drawn_at_the_size_windows_asks_for(int size)
    {
        using var ready = Tray.Draw(online: true, busy: false, size);
        using var away = Tray.Draw(online: false, busy: false, size);
        Assert.Equal(size, ready.Width);
        Assert.Equal(size, away.Width);
    }

    [Fact]
    public void Screen_capture_is_hidden_by_default() => Assert.True(new Preferences().HideFromCapture);
}
