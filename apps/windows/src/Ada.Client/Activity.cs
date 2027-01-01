namespace Ada.Client;

public sealed record BackgroundActivity(long Epoch, long Revision, string? Kind, long RemainingMs);
public sealed record DecisionReason(Guid Id, string State, string[] Checks, string? Assessment);

public sealed partial class AdaApi
{
    public async Task<BackgroundActivity> ActivityAsync(Guid scope, CancellationToken token)
    {
        var info = await session.SendAsync<BackgroundActivity>(HttpMethod.Get,
            $"v1/me/activity?scope_id={scope:D}", null, token).ConfigureAwait(false);
        if (info.Epoch != session.Owner?.DataEpoch || info.RemainingMs is < 0 or > 60000 ||
            (info.Kind is null) != (info.RemainingMs == 0)) throw new AdaException(Failure.Changed);
        return info;
    }

    public async Task<DecisionReason> WhyAsync(Guid scope, Guid id, bool request, CancellationToken token)
    {
        var url = request ? $"v1/requests/{id:D}/why-now" : $"v1/me/offers/{id:D}/why";
        var detail = await session.SendAsync<DecisionReason>(HttpMethod.Get, $"{url}?scope_id={scope:D}", null, token)
            .ConfigureAwait(false);
        if ((!request && detail.Id != id) || detail.Checks is null || detail.Checks.Length is 0 or > 8 ||
            detail.Checks.Any(s => s is null || s.Length > 500) || detail.Assessment?.Length > 480)
            throw new AdaException(Failure.Unexpected);
        return detail;
    }
}
