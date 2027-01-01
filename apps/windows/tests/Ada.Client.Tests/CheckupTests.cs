using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class CheckupTests
{
    [Fact]
    public async Task EveryComponentHasADeadlineAndLocalAdvice()
    {
        foreach (var key in DiagnosticLine.Names.Keys)
        {
            var blocked = new TaskCompletionSource<ProbeReading>();
            var result = await CheckupModel.Bounded(key, _ => blocked.Task, default, 10);
            Assert.Equal("timeout", result.Code);
            Assert.NotEmpty(result.Remedy);
            var failed = await CheckupModel.Bounded(key, _ =>
                Task.FromException<ProbeReading>(new AdaException(Failure.Offline)), default);
            Assert.Equal("unavailable", failed.Code);
            Assert.NotEmpty(failed.Remedy);
            var ready = await CheckupModel.Bounded(key, _ => Task.FromResult(new ProbeReading(key, "ready", 1)), default);
            Assert.Empty(ready.Remedy);
        }
    }

    [Fact]
    public void ClipboardKeysAndStatesComeFromFixedLists()
    {
        var report = DiagnosticLine.Report([new("model", "sensitive-canary", 100),
            new("sensitive-canary", "ready", 111), new("server", "busy", 112)]);
        Assert.Equal("model = unknown" + Environment.NewLine + "server = busy", report);
        Assert.DoesNotContain("sensitive-canary", report);
    }
}
