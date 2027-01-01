using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class ReviewPanelTests
{
    [Theory]
    [InlineData(404)]
    [InlineData(409)]
    [InlineData(0)]
    public async Task Retired_projection_cannot_dismiss_the_new_receipt(int status)
    {
        var pending = new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        var current = true;
        var result = ReviewPanel.ProjectionLost(() => pending.Task, () => current);
        Assert.False(result.IsCompleted);
        current = false; // Erasure replaced the old report with the operation state.
        if (status == 0) pending.SetResult(false);
        else pending.SetException(new AdaException(status == 404 ? Failure.Hidden : Failure.Changed, status:status));
        Assert.False(await result);
    }

    [Theory]
    [InlineData(404)]
    [InlineData(409)]
    public async Task Disappearing_current_source_must_clear_the_panel(int status)
    {
        Assert.True(await ReviewPanel.ProjectionLost(
            () => throw new AdaException(Failure.Changed, status:status), () => true));
        Assert.True(await ReviewPanel.ProjectionLost(() => Task.FromResult(false), () => true));
        Assert.False(await ReviewPanel.ProjectionLost(() => Task.FromResult(true), () => true));
    }

    [Theory]
    [InlineData(401)]
    [InlineData(403)]
    [InlineData(503)]
    public async Task Session_or_server_error_still_reaches_the_fail_closed_handler(int status)
    {
        var failure = new AdaException(status == 401 ? Failure.SignedOut : Failure.Server, status:status);
        Assert.Same(failure, await Assert.ThrowsAsync<AdaException>(
            () => ReviewPanel.ProjectionLost(() => throw failure, () => false)));
    }
}
