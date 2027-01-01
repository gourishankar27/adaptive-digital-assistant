namespace Ada.Client;

public sealed partial class AdaApi
{
    public Task<CancelReceipt> StopForJoinAsync(Guid request,FeatureState grant,CancellationToken ct)
        =>session.SendAsync<CancelReceipt>(HttpMethod.Post,$"v1/requests/{request:D}/stop-for-join",
            new {Attempt=1,grant.ScopeId,grant.Epoch,ExpectedRevision=grant.Revision},ct);
}
