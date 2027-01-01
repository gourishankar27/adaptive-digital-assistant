using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class HelpTests
{
    [Fact]
    public void PackagedNotesAndCompatibilityRemainUsableOffline()
    {
        var fallback = HelpBook.Release();
        foreach (string damaged in new[] { "", "broken\0", new string('X', 1600) })
            Assert.Equal(fallback, HelpBook.Release(damaged));
        Assert.Contains("unavailable", HelpBook.Versions("1", null, false));
        Assert.Contains("Unsupported", HelpBook.Versions("1", "v0", false));
        Assert.Contains("Unsupported", HelpBook.Versions("1", "v1", true));
        Assert.Contains("API v1", HelpBook.Versions("1", "v1", false));
    }

    [Fact]
    public void EverySettingExplainsHowToRestoreItsDefault()
    {
        Assert.Equal(Enum.GetValues<Page>().Length, HelpBook.Pages.Count);
        foreach (var (id, option) in HelpBook.Settings)
        {
            Assert.False(string.IsNullOrWhiteSpace(option.Effect));
            var choice = new HelpTopic(id, option.Label, option.Effect, Page.Settings, null, option.Initial, "Override");
            Assert.True(choice.Changed);
            Assert.Contains(option.Initial, choice.Preview);
            Assert.False((choice with { Current = option.Initial }).Changed);
        }
    }
}
