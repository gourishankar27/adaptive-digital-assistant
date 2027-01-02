namespace Ada.Client;

public sealed record FeatureOption(string Feature, string Label, string Page, string[] Requires,
    string? Device, bool Enabled, bool Effective, string Reason, bool DefaultEnabled = false);
public sealed record FeatureState(int Protocol, long Revision, long Epoch, Guid? HomeId, Guid? ScopeId,
    bool PauseChoices, bool PauseBackground, string Reason, FeatureOption[] Features, bool CanBeHome, bool Freedom = true);
public sealed record FeatureChange(Guid OperationId, long ExpectedRevision, long Epoch, Guid? HomeId,
    Guid? ScopeId, string Feature, bool Enabled);
public sealed record FeatureReceipt(Guid OperationId, long Revision);
public sealed record PromptState(Guid ConversationId, long Revision, long Epoch, bool Enabled);

public sealed partial class AdaApi
{
    public async Task<PromptState> PromptAsync(Guid conversation, PromptState? enable, CancellationToken cancel)
    {
        var path = $"v1/conversations/{conversation:D}/feature-prompt";
        if (enable is not null && (enable.ConversationId != conversation || enable.Epoch != session.Owner?.DataEpoch))
            throw new AdaException(Failure.Changed);
        var body = enable is null ? null :
            new { OperationId = Guid.NewGuid(), ExpectedRevision = enable.Revision, enable.Epoch };
        var result = await session.SendAsync<PromptState>(
            enable is null ? HttpMethod.Get : HttpMethod.Put, path, body, cancel).ConfigureAwait(false);
        if (result.ConversationId != conversation || result.Epoch != session.Owner?.DataEpoch ||
            result.Revision < 0 || enable is not null && !result.Enabled) throw new AdaException(Failure.Unexpected);
        return result;
    }

    public async Task<FeatureState> FeaturesAsync(Guid? scope, CancellationToken cancel = default)
    {
        var path = "v1/me/features" + (scope is Guid id ? $"?scope_id={id:D}" : "");
        var state = await session.SendAsync<FeatureState>(HttpMethod.Get, path, null, cancel, TimeSpan.FromSeconds(5))
            .ConfigureAwait(false);
        if (state.Protocol != 1 || state.Epoch != session.Owner?.DataEpoch || state.ScopeId != scope ||
            state.Revision < 0 || state.Features is not { Length: > 0 and <= 128 } ||
            state.Features.Any(f => f is null || string.IsNullOrWhiteSpace(f.Feature) ||
                string.IsNullOrWhiteSpace(f.Label) || f.Requires is null || f.Effective && !f.Enabled) ||
            state.Features.DistinctBy(f => f.Feature).Count() != state.Features.Length)
            throw new AdaException(Failure.Unexpected);
        return state;
    }

    public async Task<FeatureReceipt> ChangeFeatureAsync(FeatureChange change, CancellationToken cancel)
    {
        var result = await session.SendAsync<FeatureReceipt>(HttpMethod.Put, "v1/me/features", change, cancel)
            .ConfigureAwait(false);
        if (result.OperationId != change.OperationId || result.Revision != change.ExpectedRevision + 1)
            throw new AdaException(Failure.Uncertain);
        return result;
    }
}
