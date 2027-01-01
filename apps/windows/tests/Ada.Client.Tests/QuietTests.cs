using Ada.Desktop.Models;
using Ada.Desktop.Shell;

namespace Ada.Client.Tests;

public sealed class QuietTests
{
    private static Card Make(long at, NoticeKind kind = NoticeKind.Optional) =>
        new(Guid.NewGuid(), Guid.NewGuid(), kind, at);

    [Fact]
    public void QueueAndOverflowReconcile()
    {
        var model = new NoticeQueue();
        var batch = Enumerable.Range(0, 50).Select(i => Make(0)).ToList();
        foreach (var row in batch) Assert.True(model.Add(row, 0));
        Assert.Equal(batch[0], model.Present(0, true));
        Assert.Equal(3, model.Pending);
        Assert.Equal(46, model.Overflow);
        model.Resolve(batch[1].Key);
        model.Resolve(batch[8].Key);
        Assert.Equal(2, model.Pending);
        Assert.Equal(45, model.Overflow);
        model.Resolve(batch[0].Key);
        Assert.Equal(batch[2], model.Present(59999, true));
        Assert.Null(model.Present(60000, true));
        Assert.Equal(0, model.Overflow);
        Assert.False(model.Add(batch[1], 60000));
    }

    [Fact]
    public void RepeatedProblemsAndDuplicates()
    {
        var model = new NoticeQueue();
        var normal = Make(0);
        Assert.True(model.Add(normal, 0));
        for (var i = 0; i < 50; i++) Assert.False(model.Add(normal with { At = i }, i));
        Assert.False(model.Add(normal with { At = 119999 }, 119999));
        Assert.True(model.Add(normal with { At = 120000 }, 120000));
        var problem = Make(120000, NoticeKind.Problem);
        Assert.True(model.Add(problem, 120000));
        Assert.False(model.Add(problem with { At = 86519999 }, 86519999));
        Assert.True(model.Add(problem with { At = 86520000 }, 86520000));
    }

    [Fact]
    public void RollingWindowCannotBlockRequestedItems()
    {
        var model = new NoticeQueue();
        for (int i = 0; i < 6; i++)
        {
            var c = Make(i);
            model.Add(c, i);
            Assert.Equal(c, model.Present(i, true));
            model.Resolve(c.Key);
        }
        model.Add(Make(6), 6);
        Assert.Null(model.Present(6, true));
        var due = Make(6, NoticeKind.Due);
        model.Add(due, 6);
        Assert.Equal(due, model.Present(6, false));
        model.Resolve(due.Key);
        model.Add(Make(3599999), 3599999);
        Assert.Null(model.Present(3599999, true));
        Assert.NotNull(model.Present(3600000, true));
    }

    [Fact]
    public void ActivationNeverCarriesSecretsAndHoldsAreFailClosed()
    {
        foreach (var kind in Enum.GetValues<NoticeKind>())
        {
            var card = Make(0, kind);
            var xml = WindowsNotices.Content("ADA", card.Label, kind == NoticeKind.Due);
            Assert.DoesNotContain(card.Key.ToString(), xml);
            Assert.DoesNotContain(card.Scope.ToString(), xml);
        }
        foreach (int code in new[]{0,1,2,3,4,6,7,10}) Assert.False(WindowsScreenState.Accepts(code));
        Assert.True(WindowsScreenState.Accepts(5));
        var clear = new Attention(60000, true, true, false, false, false, false);
        Assert.True(clear.Allowed);
        foreach (var hold in new[]{clear with { Uptime = 59999 }, clear with { Known = false },
            clear with { Free = false }, clear with { Focus = true }, clear with { Listening = true },
            clear with { Speaking = true }, clear with { Locked = true }}) Assert.False(hold.Allowed);
        var queue = new NoticeQueue();
        var item = Make(0);
        queue.Add(item, 0);
        Assert.Null(queue.Present(0, false));
        Assert.Equal(item, queue.Present(0, true));
        Assert.Null(queue.Present(10, false));
        queue.Clear();
        Assert.Null(queue.Present(20, true));
    }
}
