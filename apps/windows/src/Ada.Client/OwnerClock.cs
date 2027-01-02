namespace Ada.Client;

public sealed record OwnerClock(string? Zone, long ClockRevision, long? ObservedAt, long Revision, long Epoch, bool Automatic = false);

public sealed partial class AdaApi
{
    public async Task<OwnerClock> ClockAsync(Guid scope, CancellationToken cancel, OwnerClock? before = null, string? zone = null, bool automatic = false)
    {
        var path = "v1/me/clock";
        if (before == null) path += $"?scope_id={scope:D}";
        var payload = before == null ? null : new
        {
            OperationId = Guid.NewGuid(), ExpectedRevision = before.Revision, ScopeId = scope,
            before.Epoch, before.ClockRevision, Zone = zone, Automatic = automatic, ObservedAt = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()
        };
        var result = await session.SendAsync<OwnerClock>(before == null ? HttpMethod.Get : HttpMethod.Put,
            path, payload, cancel).ConfigureAwait(false);
        if (result.Epoch != session.Owner?.DataEpoch || result.Zone?.Length > 96 || result.ClockRevision < 0 ||
            (before != null && (result.ClockRevision != before.ClockRevision + 1 || result.Zone != zone)))
            throw new AdaException(Failure.Unexpected);
        return result;
    }
}
