using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class StatusTests
{
    [Fact]
    public void AllPairsFollowPriorityInEitherOrder()
    {
        Signal[] order = [Signal.Locked, Signal.SignedOut, Signal.Listening, Signal.Transcribing, Signal.Speaking,
            Signal.Answering, Signal.Waiting, Signal.Background, Signal.Paused, Signal.Ready];
        foreach (var left in order)
        foreach (var right in order)
        {
            var expected = order.First(i => i == left || i == right);
            var actual = ActivityView.Choose(left | right, Link.Online);
            Assert.Equal(expected, actual.Signal);
            Assert.NotEmpty(actual.Reason);
            Assert.Contains(actual.Label, actual.TrayText);
        }
        var offline = ActivityView.Choose(Signal.Listening, Link.Offline);
        Assert.True(offline.Active);
        Assert.Contains("offline", offline.Accessible);
        Assert.False(ActivityView.Choose(Signal.Locked | Signal.Listening, Link.Offline).Active);
    }
}
