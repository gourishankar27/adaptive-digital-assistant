using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class CertaintyTests
{
    [Fact]
    public void Attribution_is_a_whole_request_with_a_selected_answer()
    {
        string[] verbs={"get","read","find","see","hear","learn","pick up"};
        var queries=verbs.SelectMany(verb=>new[]{"this","it","that"}.SelectMany(word=>
            new[]{$"Where did you {verb} {word}?", $"Ada, where did you {verb} {word} from?"})).ToArray();
        Assert.Equal(42,queries.Distinct().Count());
        Assert.All(queries,q=>Assert.True(ReviewPanel.AsksForSource(q),q));
        foreach(var q in new[]{"How do you know?","How did you know that about me?","When did I say that?",
            "Give me your source","Please show me the evidence for your answer.","Why do you believe that?"})
            Assert.True(ReviewPanel.AsksForSource(q),q);
        foreach(var q in new[]{"Why is this slow?","How do you know how to write?","give me the source code",
            "Why?","Someone asked how do you know?","What is the source of the Nile?","Did you hear that?",
            "Where did you get it and why?","How do you know? Also email it.","How do you know that word?"})
            Assert.False(ReviewPanel.AsksForSource(q),q);
    }
}
