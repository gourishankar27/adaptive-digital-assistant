namespace Ada.Client;

public sealed record Decision(Guid Id, long At, string Producer, string Outcome, string Cause,
    string? Explanation, bool CanStop, bool CanResume);
public sealed record DecisionPage(Decision[] Items, long Revision, long Epoch, Guid? Cursor, int Filtered);

public sealed partial class AdaApi
{
    public Task<Guid> DeliveryAsync(Guid scope, Guid request, Guid issued, CancellationToken cancel) =>
        session.SendAsync<Guid>(HttpMethod.Get, $"v1/requests/{request:D}/delivery?scope_id={scope:D}&issued={issued:D}", null, cancel);

    public async Task<DecisionPage> DecisionsAsync(Guid scope, Guid? cursor, CancellationToken cancel)
    {
        var path = $"v1/scopes/{scope:D}/decisions?limit=10" + (cursor is Guid id ? $"&before={id:D}" : "");
        var page = await session.SendAsync<DecisionPage>(HttpMethod.Get, path, null, cancel).ConfigureAwait(false);
        if (page.Epoch != session.Owner?.DataEpoch || page.Items is null || page.Items.Length > 10 ||
            page.Items.Any(i => i is null || i.Id == Guid.Empty || i.At is < 0 or > 253402300799999 ||
                i.CanStop && i.CanResume || i.Explanation?.Length > 960))
            throw new AdaException(Failure.Unexpected);
        return page;
    }

    public async Task<FeatureReceipt> DecisionActionAsync(Guid scope, Guid decision, string action,
        FeatureState state, CancellationToken cancel)
    {
        var operation = Guid.NewGuid();
        var path = $"v1/scopes/{scope:D}/decisions/{decision:D}";
        var body = new { OperationId = operation, ExpectedRevision = state.Revision, state.Epoch, Action = action };
        var receipt = await session.SendAsync<FeatureReceipt>(HttpMethod.Post, path, body, cancel).ConfigureAwait(false);
        if (receipt.OperationId != operation) throw new AdaException(Failure.Uncertain);
        return receipt;
    }
}
