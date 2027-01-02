using System.Text.Json;

namespace Ada.Client;

/// <summary>Protected storage for one small secret, bound to one server.</summary>
public interface ICredentialVault
{
    string? Read();
    void Write(string secret);
    void Delete();
}

/// <summary>The reply being waited for when the app closed. Identifiers only, never the message.</summary>
public sealed record PendingReply(Guid RequestId, Guid ConversationId);

public sealed record SavedSession(string Refresh, Guid Owner, string Name, long Epoch, Guid SessionId, bool Renewing = false)
{
    public PendingReply? Pending { get; init; }
    public PendingSchedule? PendingSchedule { get; init; }
}

public enum SessionState { SignedOut, SignedIn }

/// <summary>
/// Password sign-in with one-use renewal tokens. The access token stays in memory. Before a renewal
/// is sent the stored token is marked as in flight; only proof that it never left this PC clears the
/// mark, so a token that may have been spent is never sent twice.
/// </summary>
public sealed class Session(AdaHttp http, ICredentialVault vault, TimeProvider? clock = null)
{
    private readonly TimeProvider clock = clock ?? TimeProvider.System;
    private readonly SemaphoreSlim gate = new(1, 1);
    private readonly Lock writing = new();
    private SavedSession? saved;
    private string? access;
    private long accessExpires;
    // Refresh keeps this identity. A new sign-in, even to the same account, does not.
    private volatile object identity = new();

    public event Action<SessionState>? Changed;

    public SessionState State { get; private set; } = SessionState.SignedOut;
    public Me? Owner { get; private set; }
    public Capabilities Capabilities { get; private set; } = new();
    public PendingReply? Pending => saved?.Pending;
    public PendingSchedule? PendingSchedule => saved?.PendingSchedule;

    internal void TrackSchedule(PendingSchedule pending, bool resolved = false)
    {
        lock (writing)
        {
            if (saved == null || saved.Owner != pending.Owner || saved.Epoch != pending.Epoch)
                throw new AdaException(Failure.SignedOut);
            if (saved.PendingSchedule != null && saved.PendingSchedule != pending)
                throw new AdaException(Failure.Changed);
            Store(saved with { PendingSchedule = resolved ? null : pending });
        }
    }
    public bool HasSavedSignIn => Load() is { Renewing: false };

    public async Task SignInAsync(string username, string password, CancellationToken cancel = default)
    {
        await gate.WaitAsync(cancel).ConfigureAwait(false);
        try
        {
            Forget();
            var reply = await http.SendAsync<LoginReply>(HttpMethod.Post, "v1/auth/login",
                new { username, password }, null, cancel, freshConnection: true).ConfigureAwait(false);
            await AcceptAsync(reply, null, cancel).ConfigureAwait(false);
        }
        finally { gate.Release(); }
        Announce();
    }

    /// <summary>Continues the saved sign-in. Offline keeps it; a refusal removes it.</summary>
    public async Task ResumeAsync(CancellationToken cancel = default)
    {
        await gate.WaitAsync(cancel).ConfigureAwait(false);
        try
        {
            if (State == SessionState.SignedIn) return;
            await RenewAsync(cancel).ConfigureAwait(false);
        }
        finally
        {
            gate.Release();
            Announce();
        }
    }

    public async Task SignOutAsync()
    {
        await gate.WaitAsync().ConfigureAwait(false);
        var token = access;
        Forget();
        gate.Release();
        Announce();
        if (token is null) return;
        try
        {
            await http.SendAsync<Acknowledgement>(HttpMethod.Post, "v1/auth/logout", new { }, token, default,
                TimeSpan.FromSeconds(8)).ConfigureAwait(false);
        }
        catch (AdaException) { /* Signed out here either way. The server session expires by itself. */ }
    }

    public Task<T> SendAsync<T>(HttpMethod method, string path, object? body, CancellationToken cancel, TimeSpan? timeout = null) =>
        WithAccessAsync(token => http.SendAsync<T>(method, path, body, token, cancel, timeout), cancel);

    internal async Task<T> WithAccessAsync<T>(Func<string, Task<T>> send, CancellationToken cancel)
    {
        var origin = identity;
        var token = await TokenForAsync(origin, null, cancel).ConfigureAwait(false);
        T result;
        try
        {
            result = await send(token).ConfigureAwait(false);
        }
        catch (AdaException error) when (error.Failure == Failure.SignedOut)
        {
            // A 401 permits one retry only within the original sign-in.
            token = await TokenForAsync(origin, token, cancel).ConfigureAwait(false);
            try
            {
                result = await send(token).ConfigureAwait(false);
            }
            catch (AdaException again) when (again.Failure == Failure.SignedOut)
            {
                await EndAsync(origin, token).ConfigureAwait(false);
                throw;
            }
        }
        if (origin == identity) return result;
        if (result is IDisposable resource) resource.Dispose();
        throw new AdaException(Failure.SignedOut);
    }

    /// <summary>A usable access token. Pass the one that was just refused to force a newer one.</summary>
    public Task<string> TokenAsync(string? refused, CancellationToken cancel) =>
        TokenForAsync(identity, refused, cancel);

    private async Task<string> TokenForAsync(object origin, string? refused, CancellationToken cancel)
    {
        await gate.WaitAsync(cancel).ConfigureAwait(false);
        var before = State;
        try
        {
            if (identity != origin || State != SessionState.SignedIn) throw new AdaException(Failure.SignedOut);
            var fresh = access is not null && clock.GetUtcNow().ToUnixTimeMilliseconds() < accessExpires - 30_000;
            if (fresh && access != refused) return access!;
            // Finish the renewal even if this caller gives up, so its result is never lost.
            await RenewAsync(CancellationToken.None).ConfigureAwait(false);
            return access!;
        }
        finally
        {
            gate.Release();
            if (before != State) Announce();
        }
    }

    public void Track(PendingReply? pending)
    {
        lock (writing)
        {
            if (saved is null) return;
            Store(saved with { Pending = pending });
        }
    }

    private async Task EndAsync(object origin, string token)
    {
        await gate.WaitAsync().ConfigureAwait(false);
        var ended = origin == identity && access == token;
        if (ended) Forget();
        gate.Release();
        if (ended) Announce();
    }

    private async Task RenewAsync(CancellationToken cancel)
    {
        var prior = saved ?? Load();
        if (prior is null) throw new AdaException(Failure.SignedOut);
        if (prior.Renewing)
        {
            Forget();
            throw new AdaException(Failure.SignedOut, "renewal_uncertain");
        }
        // ADA may simply not be started yet. Ask first, so a stopped server never costs a sign-in.
        try
        {
            var health = await http.SendAsync<Health>(HttpMethod.Get, "health/ready", null, null, cancel,
                TimeSpan.FromSeconds(15)).ConfigureAwait(false);
            if (health.Status != "ready") throw new AdaException(Failure.Offline);
        }
        catch (AdaException error) when (error.Failure != Failure.Offline)
        {
            throw new AdaException(Failure.Offline, inner: error);
        }
        lock (writing) Store(prior with { Renewing = true });
        LoginReply reply;
        try
        {
            reply = await http.SendAsync<LoginReply>(HttpMethod.Post, "v1/auth/refresh",
                new { refresh_token = prior.Refresh }, null, cancel, freshConnection: true).ConfigureAwait(false);
        }
        catch (AdaException error) when (error.Failure == Failure.Offline)
        {
            lock (writing) Store((saved ?? prior) with { Renewing = false });
            throw;
        }
        catch (AdaException error) when (error.Status == 429 || error.Code == "authentication_busy")
        {
            // Turned away at the door, before the token was looked at.
            lock (writing) Store((saved ?? prior) with { Renewing = false });
            throw;
        }
        catch (Exception error)
        {
            Forget();
            throw error is AdaException { Failure: Failure.SignedOut } ? error
                : new AdaException(Failure.SignedOut, "renewal_uncertain", inner: error);
        }
        await AcceptAsync(reply, prior, cancel).ConfigureAwait(false);
    }

    private async Task AcceptAsync(LoginReply reply, SavedSession? prior, CancellationToken cancel)
    {
        var now = clock.GetUtcNow().ToUnixTimeMilliseconds();
        if (string.IsNullOrEmpty(reply.AccessToken) || string.IsNullOrEmpty(reply.RefreshToken) || reply.AccessExpiresAt <= now ||
            (prior is not null && (prior.SessionId != reply.SessionId || prior.Refresh == reply.RefreshToken)))
        {
            Forget();
            throw new AdaException(Failure.Unexpected);
        }
        // The old token is spent now, so save its replacement before anything else can fail.
        if (prior is not null)
            lock (writing) Store((saved ?? prior) with { Refresh = reply.RefreshToken, Renewing = false });
        Me me;
        Capabilities offered;
        try
        {
            me = await http.SendAsync<Me>(HttpMethod.Get, "v1/me", null, reply.AccessToken, cancel).ConfigureAwait(false);
            offered = await http.SendAsync<Capabilities>(HttpMethod.Get, "v1/capabilities", null, reply.AccessToken, cancel).ConfigureAwait(false);
        }
        catch (AdaException error) when (error.Failure == Failure.SignedOut)
        {
            Forget();
            throw;
        }
        if (offered is not { ApiVersion: "v1", Authority: "server", Chat: true })
        {
            Forget();
            throw new AdaException(Failure.Unexpected);
        }
        if (prior is not null && (prior.Owner != me.Id || prior.Epoch != me.DataEpoch))
        {
            Forget();
            throw new AdaException(Failure.SignedOut, "owner_changed");
        }
        lock (writing)
            Store(new SavedSession(reply.RefreshToken, me.Id, me.Name, me.DataEpoch, reply.SessionId)
                { Pending = (saved ?? prior)?.Pending, PendingSchedule = (saved ?? prior)?.PendingSchedule });
        access = reply.AccessToken;
        accessExpires = reply.AccessExpiresAt;
        Owner = me;
        Capabilities = offered;
        State = SessionState.SignedIn;
    }

    private SavedSession? Load()
    {
        try
        {
            return vault.Read() is { } raw ? JsonSerializer.Deserialize<SavedSession>(raw, AdaHttp.Json) : null;
        }
        catch (JsonException)
        {
            return null;
        }
    }

    private void Store(SavedSession value)
    {
        vault.Write(JsonSerializer.Serialize(value, AdaHttp.Json));
        saved = value;
    }

    private void Forget()
    {
        lock (writing)
        {
            identity = new();
            saved = null;
            access = null;
            accessExpires = 0;
            Owner = null;
            Capabilities = new();
            State = SessionState.SignedOut;
            vault.Delete();
        }
    }

    private void Announce() => Changed?.Invoke(State);
}
