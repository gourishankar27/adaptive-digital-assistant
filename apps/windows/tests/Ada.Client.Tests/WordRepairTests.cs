using System.Diagnostics;
using Ada.Desktop.Models;
using Xunit.Abstractions;

namespace Ada.Client.Tests;

public sealed class WordRepairTests(ITestOutputHelper log)
{
    private static Spelling Rule(string from, string to, string context = "") =>
        new(Guid.NewGuid(), from, to, context, true, Guid.NewGuid());

    [Fact]
    public void FiftyPlausibleRepairsAndFiftyOrdinaryEdits()
    {
        (string before, string after)[] terms = [
            ("Katherine","Catherine"), ("Jon","John"), ("Sara","Sarah"), ("mira","Mira"),
            ("kallman","Kalman"), ("Ada lab","Adalab"), ("lora","Laura"), ("Phil","Fil"),
            ("robo ticks","robotics"), ("neral net","neural net")];
        string[] openings = ["I met", "I studied", "We found", "I called", "Review"];
        string[] other = ["a very different thought", "not Katherine", "Catherine tomorrow afternoon",
            "the red cabinet", "a long message", "never Mira", "the laboratory", "somebody else", "every project", "all three"];
        foreach (var prefix in openings)
        foreach (var (pair, i) in terms.Select((p,n) => (p,n)))
        {
            var heard = $"{prefix} {pair.before}.";
            var good = WordRepair.Align(heard, $"{prefix} {pair.after}.");
            Assert.True(good != null, heard);
            Assert.NotEqual(good.Heard, good.Intended);
            Assert.Null(WordRepair.Align(heard, $"{prefix} {other[i]}."));
        }
        Assert.Null(WordRepair.Align("I won't go.", "I will go."));
        Assert.Null(WordRepair.Align("I support it.", "I do not support it."));
        Assert.Null(WordRepair.Align("I met Sam.", "I met Sam!"));
    }

    [Fact]
    public void LongestOnceContextPunctuationAmbiguityAndCycles()
    {
        var index = new Spellings([Rule("Ada","Adda"), Rule("Ada lab","Adalab"), Rule("May","Mae","met")]);
        var result = index.Apply("Ada lab, Adafruit. May I? I met May.");
        Assert.Equal("Adalab, Adafruit. May I? I met Mae.",result.Text);
        Assert.Equal(2,result.Marks.Count);
        Assert.Equal(7,result.Marks[0].RawEnd - result.Marks[0].RawStart);
        Assert.Equal("Mae",result.Text[result.Marks[1].Start..result.Marks[1].End]);
        var collision = new Spellings([Rule("Myra","Mira"),Rule("Myra","Maira")]).Apply("Myra");
        Assert.Equal("Myra", collision.Text);
        Assert.True(Assert.Single(collision.Marks).Unsure);
        Assert.Equal("Myra", new Spellings([Rule("Myra","Mira"),Rule("Mira","Myra")]).Apply("Myra").Text);
        Assert.Equal("Draft", new Spellings([Rule("Draft","Drafts") with { Active = false }]).Apply("Draft").Text);
    }

    [Fact]
    public void UncertainNameDoesNotTaintOtherStatements()
    {
        var text = "I met Mira. I like cycling.";
        var origins = new DraftOrigins(text, "VVVVVVUUUUV" + new string('V', text.Length-11));
        var marks = origins.Ranges();
        Assert.Equal(["unknown","reviewed_voice"], marks.Select(r => r.Origin));
        Assert.Equal(11,marks[1].Start);
    }

    [Fact]
    public void WarmLookupWithThreeHundredRepairs()
    {
        var rules = Enumerable.Range(0,300).Select(i =>
            Rule("Name" + (char)('A' + i/26) + (char)('a'+ i%26), "Naim" + (char)('A' + i/26) + (char)('a'+ i%26))).ToArray();
        var bank = new Spellings(rules);
        var input = string.Join(" ",rules.Select(r => r.Heard));
        Assert.Equal(300,bank.Apply(input).Marks.Count);
        var samples = Enumerable.Range(0,100).Select(_ =>
        {
            var start = Stopwatch.GetTimestamp();
            var result = bank.Apply(input);
            var elapsed = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
            Assert.Equal(300,result.Marks.Count);
            return elapsed;
        }).Order().ToArray();
        log.WriteLine($"300 entries, 300 matches, 100 runs, warm p95 {samples[94]:F3} ms");
        Assert.True(samples[94] < 20, $"Warm p95 {samples[94]} ms");
    }
}
