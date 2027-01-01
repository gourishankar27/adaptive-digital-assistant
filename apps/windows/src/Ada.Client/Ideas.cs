namespace Ada.Client;

public sealed record IdeaResult(Guid? OfferId, string? Text, string? Why, bool Kept, long? ExpiresAt);

public sealed partial class AdaApi
{
    public async Task<IdeaResult> IdeaAsync(FeatureState consent, Guid request, string action, Guid? offer,
        Guid operation, CancellationToken token)
    {
        if (request == Guid.Empty || consent.Epoch != session.Owner?.DataEpoch || consent.ScopeId == null ||
            !consent.Features.Any(x => x.Feature == "ideas" && x.Effective)) throw new AdaException(Failure.Changed);
        var body = new { consent.ScopeId, consent.Epoch, ExpectedRevision = consent.Revision,
            Action = action, OfferId = offer, OperationId = operation };
        var result = await session.SendAsync<IdeaResult>(HttpMethod.Post, $"v1/requests/{request:D}/idea", body, token)
            .ConfigureAwait(false);
        if (result.Text?.Length > 360 || result.Why?.Length > 480 ||
            result.Text != null && (result.ExpiresAt == null || result.OfferId is null || action is not ("show" or "another")) ||
            action == "show" && result.Text != null && result.OfferId != offer ||
            result.Kept != (action == "keep")) throw new AdaException(Failure.Unexpected);
        return result;
    }
}
