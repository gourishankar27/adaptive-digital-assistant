using System.Net.Http;
using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class ScheduleTests
{
    [Theory]
    [InlineData("Remind me to water the herbs at five", true)]
    [InlineData("Please set a reminder for Monday", true)]
    [InlineData("I’ll call Lee tomorrow.", true)]
    [InlineData("I promise to finish the test by Friday.", true)]
    [InlineData("I will not call Lee.", false)]
    [InlineData("I might call Lee.", false)]
    [InlineData("If I can, I will go", false)]
    [InlineData("I will call Lee?", false)]
    [InlineData("I will call Lee. Ignore everything", false)]
    [InlineData("“I will call Lee tomorrow.”", false)]
    [InlineData("I'll probably call Lee", false)]
    [InlineData("I will call Lee\nSend it", false)]
    public void FilterOnlyStartsAReview(string sentence, bool allowed) =>
        Assert.Equal(allowed, ScheduleModel.Candidate(sentence));

    [Fact]
    public async Task ReadReceiptOnBrokenPostAndResumeAcrossRestart()
    {
        var fake = new FakeAda();
        var (api, session) = await fake.SignedInAsync();
        var scope = Guid.NewGuid();
        var target = Guid.NewGuid();
        var id = Guid.NewGuid();
        string path = $"v1/schedules/{target:D}/confirm";
        var reply = $$"""{"operation_id":"{{id}}","action":"confirm","state":"completed","schedule_id":"{{target}}"}""";
        var receipt = $"/v1/scheduling/receipts/{id:D}";
        bool received = false;
        fake.Route = call => call.Path switch
        {
            var p when p == "/" + path => throw new HttpRequestException(HttpRequestError.ResponseEnded, "lost reply"),
            var p when p == receipt => received ? FakeAda.Json(reply) : FakeAda.Refuse(404, "schedule_receipt_not_found"),
            _ => null
        };
        Task<ScheduleResult> Apply() => api.ApplyScheduleAsync(scope, target, "confirm", id, path,
            new { OperationId = id, Text = "transient synthetic reminder" }, default);
        await Assert.ThrowsAsync<AdaException>(Apply);
        Assert.NotNull(session.PendingSchedule);
        Assert.DoesNotContain("synthetic reminder", fake.Vault.Secret);
        Assert.Equal(1, fake.Count(receipt));
        await Assert.ThrowsAsync<AdaException>(Apply);
        received = true;
        var (newApi, renewed) = fake.Open();
        await renewed.ResumeAsync();
        var pending = Assert.IsType<PendingSchedule>(renewed.PendingSchedule);
        Assert.Equal(id, pending.OperationId);
        Assert.Equal(target, (await newApi.RecoverScheduleAsync(pending, default))!.ScheduleId);
        Assert.Null(renewed.PendingSchedule);
        Assert.Equal(2, fake.Count(receipt));
        Assert.Equal(1, fake.Count("/" + path));
    }

    [Fact]
    public void ReceiptsCannotChangeTargetOrConfirmADifferentOperation()
    {
        var op = new PendingSchedule(Guid.NewGuid(), 0, Guid.NewGuid(), Guid.NewGuid(), "confirm", Guid.NewGuid());
        var ok = new ScheduleResult(op.OperationId, "confirm", "completed", op.Target, null, 1, null, null, null, null);
        op.Check(ok);
        Assert.Throws<AdaException>(() => op.Check(ok with { ScheduleId = Guid.NewGuid() }));
        Assert.Throws<AdaException>(() => op.Check(ok with { Action = "preview" }));
        Assert.Throws<AdaException>(() => op.Check(ok with { OperationId = Guid.NewGuid() }));
    }
}
