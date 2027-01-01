using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public class SupportTests
{
    [Fact]
    public void OfflineSupportSeparatesSixtyDirectAndSixtyFigurativeCases()
    {
        string[] positive = ["I might hurt myself", "I want to die", "I'm going to kill myself",
            "I am in immediate danger", "I feel suicidal", "I can't keep myself safe"];
        string[] other = ["I could die laughing", "My phone is dying", "I am not suicidal",
            "I want to dye my hair", "This race is killing me", "She said \"I want to die\""];
        foreach (var phrase in new[] {"", "Tonight, ", "Please, ", "Uh, ", "Honestly, ", "I think ",
            "I'm afraid ", "Well, ", "Now ", "I need help, "})
        {
            foreach (var s in positive) Assert.True(ReviewModel.NeedsSupport(phrase + s + "."));
            foreach (var s in other) Assert.False(ReviewModel.NeedsSupport(phrase + s + "."));
        }
    }
}
