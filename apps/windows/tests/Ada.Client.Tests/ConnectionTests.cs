using System.Net;
using Ada.Client;

namespace Ada.Client.Tests;

public class ConnectionTests
{
    [Theory]
    [InlineData("https://ada.example.ts.net", "https://ada.example.ts.net")]
    [InlineData("ada.example.ts.net", "https://ada.example.ts.net")]
    [InlineData(" https://ada.example.ts.net:8443/ ", "https://ada.example.ts.net:8443")]
    [InlineData("http://127.0.0.1:18770", "http://127.0.0.1:18770")]
    [InlineData("http://[::1]:18770", "http://[::1]:18770")]
    public void Accepts_safe_addresses(string typed, string expected)
    {
        Assert.True(ServerAddress.TryParse(typed, out var address, out _));
        Assert.Equal(expected, address.Text);
    }

    [Theory]
    [InlineData("")]
    [InlineData(null)]
    [InlineData("http://ada.example.ts.net")]
    [InlineData("http://192.168.1.4:8000")]
    [InlineData("https://user:secret@ada.example.ts.net")]
    [InlineData("https://ada.example.ts.net/v1")]
    [InlineData("https://ada.example.ts.net/?next=x")]
    [InlineData("http://127.0.0.1:5432")]
    [InlineData("http://127.0.0.1:11434")]
    [InlineData("ftp://ada.example.ts.net")]
    [InlineData("not an address")]
    public void Refuses_everything_else(string? typed)
    {
        Assert.False(ServerAddress.TryParse(typed, out var address, out var problem));
        Assert.Null(address);
        Assert.NotEmpty(problem);
    }

    [Fact]
    public void Tries_both_address_families_in_turn()
    {
        var order = Connector.Interleave([IPAddress.Parse("10.0.0.1"), IPAddress.Parse("10.0.0.2"), IPAddress.Parse("fd00::1")]);
        Assert.Equal(["fd00::1", "10.0.0.1", "10.0.0.2"], order.Select(a => a.ToString()));
    }

    [Fact]
    public async Task A_silent_address_does_not_hold_up_one_that_works()
    {
        IPAddress silent = IPAddress.Parse("fd00::1"), working = IPAddress.Parse("10.0.0.1");
        var stopped = new TaskCompletionSource();
        var won = await Connector.RaceAsync([silent, working], async (address, stop) =>
        {
            if (!address.Equals(silent)) return new Socketlike(address);
            try { await Task.Delay(Timeout.Infinite, stop); }
            finally { stopped.TrySetResult(); }
            return new Socketlike(address);
        }, TimeSpan.FromMilliseconds(10), default);
        Assert.Equal(working, won.Address);
        await stopped.Task.WaitAsync(TimeSpan.FromSeconds(5));
    }

    [Fact]
    public void Also_tries_this_pcs_other_address_when_ada_runs_here()
    {
        IPAddress four = IPAddress.Parse("10.0.0.1"), six = IPAddress.Parse("fd00::1"), local = IPAddress.Parse("fe80::1");
        IPAddress[] other = [IPAddress.Parse("10.9.9.9"), IPAddress.Parse("fd00::9")];
        Assert.Equal([six, four], Connector.Interleave(Connector.WithOwn([four], [[four, six, local], other])));
    }

    [Fact]
    public void Leaves_another_computers_address_alone()
    {
        IPAddress far = IPAddress.Parse("10.0.0.2");
        Assert.Equal([far], Connector.WithOwn([far], [[IPAddress.Parse("10.0.0.1"), IPAddress.Parse("fd00::1")]]));
    }

    [Fact]
    public async Task Reports_the_failure_when_no_address_answers()
    {
        await Assert.ThrowsAsync<InvalidOperationException>(() => Connector.RaceAsync<Socketlike>(
            [IPAddress.Parse("10.0.0.1"), IPAddress.Parse("10.0.0.2")],
            (_, _) => throw new InvalidOperationException(), TimeSpan.FromMilliseconds(1), default));
    }

    [Fact]
    public void A_folder_problem_is_not_blamed_on_another_device()
    {
        var folder = new AdaException(Failure.Changed, "journal_unsafe_folder", 409).Friendly;
        Assert.Contains("journal folder", folder);
        Assert.NotEqual(new AdaException(Failure.Changed, "journal_conflict", 409).Friendly, folder);
    }

    private sealed record Socketlike(IPAddress Address) : IDisposable
    {
        public void Dispose() { }
    }
}
