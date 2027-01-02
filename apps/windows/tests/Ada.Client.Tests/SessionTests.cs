using System.Net.Http;
using Ada.Client;

namespace Ada.Client.Tests;

public class SessionTests
{
    private const string Renew = "/v1/auth/refresh";
    private readonly FakeAda ada = new();

    /// <summary>A second start of the app with the sign-in the first one saved.</summary>
    private async Task<Session> RestartedAsync()
    {
        await ada.SignedInAsync();
        return ada.Open().Session;
    }

    [Fact]
    public async Task Signing_in_saves_only_the_renewal_token()
    {
        var (_, session) = await ada.SignedInAsync();
        Assert.Equal(SessionState.SignedIn, session.State);
        Assert.Equal("Sam", session.Owner!.Name);
        Assert.Contains("refresh-1", ada.Vault.Secret);
        Assert.DoesNotContain("access-1", ada.Vault.Secret);
        Assert.DoesNotContain("not-a-real-password", ada.Vault.Secret);
    }

    [Fact]
    public async Task Restarting_continues_without_a_password()
    {
        var session = await RestartedAsync();
        Assert.True(session.HasSavedSignIn);
        await session.ResumeAsync();
        Assert.Equal(SessionState.SignedIn, session.State);
        Assert.Contains("refresh-2", ada.Vault.Secret);
    }

    [Fact]
    public async Task Starting_while_ada_is_off_keeps_the_sign_in_and_spends_nothing()
    {
        var session = await RestartedAsync();
        ada.Ready = false;
        for (var i = 0; i < 3; i++)
            Assert.Equal(Failure.Offline, (await Assert.ThrowsAsync<AdaException>(() => session.ResumeAsync())).Failure);
        Assert.Equal(0, ada.Count(Renew));
        Assert.True(session.HasSavedSignIn);
        ada.Ready = true;
        await session.ResumeAsync();
        Assert.Equal(SessionState.SignedIn, session.State);
    }

    [Fact]
    public async Task Failing_to_connect_for_the_renewal_keeps_the_sign_in()
    {
        var session = await RestartedAsync();
        ada.Route = call => call.Path == Renew ? throw FakeAda.NoConnection() : null;
        Assert.Equal(Failure.Offline, (await Assert.ThrowsAsync<AdaException>(() => session.ResumeAsync())).Failure);
        Assert.True(session.HasSavedSignIn);
        ada.Route = _ => null;
        await session.ResumeAsync();
        Assert.Equal(SessionState.SignedIn, session.State);
    }

    [Theory]
    [InlineData(429, "authentication_rate_limited")]
    [InlineData(503, "authentication_busy")]
    public async Task Being_turned_away_before_the_token_is_read_keeps_the_sign_in(int status, string code)
    {
        var session = await RestartedAsync();
        ada.Route = call => call.Path == Renew ? FakeAda.Refuse(status, code) : null;
        await Assert.ThrowsAsync<AdaException>(() => session.ResumeAsync());
        Assert.True(session.HasSavedSignIn);
    }

    [Fact]
    public async Task A_renewal_with_no_known_result_is_never_sent_twice()
    {
        var session = await RestartedAsync();
        ada.Route = call => call.Path == Renew ? throw new HttpRequestException(HttpRequestError.ResponseEnded, "cut off") : null;
        Assert.Equal(Failure.SignedOut, (await Assert.ThrowsAsync<AdaException>(() => session.ResumeAsync())).Failure);
        Assert.False(session.HasSavedSignIn);
        await Assert.ThrowsAsync<AdaException>(() => session.ResumeAsync());
        Assert.Equal(1, ada.Count(Renew));
    }

    [Fact]
    public async Task A_crash_during_renewal_asks_for_the_password_instead_of_reusing_the_token()
    {
        await ada.SignedInAsync();
        ada.Vault.Secret = ada.Vault.Secret!.Replace("\"renewing\":false", "\"renewing\":true");
        var session = ada.Open().Session;
        Assert.False(session.HasSavedSignIn);
        Assert.Equal(Failure.SignedOut, (await Assert.ThrowsAsync<AdaException>(() => session.ResumeAsync())).Failure);
        Assert.Equal(0, ada.Count(Renew));
        Assert.Null(ada.Vault.Secret);
    }

    [Fact]
    public async Task The_replacement_token_is_saved_before_anything_else_can_fail()
    {
        var session = await RestartedAsync();
        ada.Route = call => call.Path == "/v1/me" ? throw FakeAda.NoConnection() : null;
        await Assert.ThrowsAsync<AdaException>(() => session.ResumeAsync());
        Assert.Contains("refresh-2", ada.Vault.Secret);
        ada.Route = _ => null;
        await session.ResumeAsync();
        Assert.Equal(SessionState.SignedIn, session.State);
    }

    [Fact]
    public async Task Another_owner_is_never_accepted_on_renewal()
    {
        var session = await RestartedAsync();
        ada.Me = Guid.NewGuid();
        await Assert.ThrowsAsync<AdaException>(() => session.ResumeAsync());
        Assert.Null(ada.Vault.Secret);
        Assert.Null(session.Owner);
    }

    [Fact]
    public async Task Many_calls_after_expiry_share_one_renewal()
    {
        var (_, session) = await ada.SignedInAsync();
        ada.Clock.Advance(TimeSpan.FromMinutes(20));
        var tokens = await Task.WhenAll(Enumerable.Range(0, 8).Select(_ => session.TokenAsync(null, default)));
        Assert.All(tokens, token => Assert.Equal("access-2", token));
        Assert.Equal(1, ada.Count(Renew));
    }

    [Fact]
    public async Task A_refused_call_is_repeated_once_after_renewing()
    {
        var (_, session) = await ada.SignedInAsync();
        var refused = 0;
        ada.Route = call => call.Path == "/v1/scopes" ? refused++ == 0 ? FakeAda.Refuse(401, "authentication_required") : FakeAda.Json("[]") : null;
        Assert.Empty(await session.SendAsync<List<Scope>>(HttpMethod.Get, "v1/scopes", null, default));
        Assert.Equal(2, ada.Count("/v1/scopes"));
        Assert.Equal(1, ada.Count(Renew));
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task An_old_request_cannot_return_data_or_retry_with_another_sign_in(bool refused)
    {
        var (_, session) = await ada.SignedInAsync();
        var answer = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        var sent = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        ada.BeforeAnswer = call =>
        {
            if (call.Path != "/v1/scopes") return Task.CompletedTask;
            sent.TrySetResult();
            return answer.Task;
        };
        ada.Route = call => call.Path != "/v1/scopes" ? null :
            refused && call.Token != ada.Access ? FakeAda.Refuse(401, "authentication_required") : FakeAda.Json("[]");
        var old = session.SendAsync<List<Scope>>(HttpMethod.Get, "v1/scopes", null, default);
        await sent.Task.WaitAsync(TimeSpan.FromSeconds(3));
        await session.SignOutAsync();
        ada.Me = Guid.NewGuid();
        await session.SignInAsync("other", "testing-only");
        answer.SetResult();

        Assert.Equal(Failure.SignedOut, (await Assert.ThrowsAsync<AdaException>(() => old)).Failure);
        Assert.Equal(1, ada.Count("/v1/scopes"));
        Assert.Equal(ada.Me, session.Owner?.Id);
    }

    [Fact]
    public async Task Being_refused_twice_signs_out()
    {
        var (_, session) = await ada.SignedInAsync();
        ada.Route = call => call.Path == "/v1/scopes" ? FakeAda.Refuse(401, "authentication_required") : null;
        await Assert.ThrowsAsync<AdaException>(() => session.SendAsync<List<Scope>>(HttpMethod.Get, "v1/scopes", null, default));
        Assert.Equal(SessionState.SignedOut, session.State);
        Assert.Null(ada.Vault.Secret);
    }

    [Fact]
    public async Task Signing_out_works_even_when_ada_is_off()
    {
        var (_, session) = await ada.SignedInAsync();
        ada.Route = _ => throw FakeAda.NoConnection();
        await session.SignOutAsync();
        Assert.Equal(SessionState.SignedOut, session.State);
        Assert.Null(ada.Vault.Secret);
    }
}
