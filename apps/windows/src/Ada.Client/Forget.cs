namespace Ada.Client;

public sealed record ForgottenRow(Guid Id,string Label,long Until,bool Expired);
public sealed record RelearningBlock(Guid Id,long Created);
public sealed record ForgottenList(Guid ScopeId,long Revision,long Epoch,ForgottenRow[] Items,RelearningBlock[] Blocks);
public sealed record MemoryImpact(string State,Guid? Token,long? Expires,string Label,int Related,string[] Blockers,
    string[] Affected,Dictionary<string,int> Counts);

public sealed partial class AdaApi
{
    public async Task<ForgottenList> ForgottenAsync(Guid sid,CancellationToken ct)
    {
        var result=await session.SendAsync<ForgottenList>(HttpMethod.Get,$"v1/scopes/{sid:D}/memory/forgotten",null,ct);
        if (result.ScopeId!=sid || result.Epoch!=session.Owner?.DataEpoch || result.Items==null || result.Blocks==null ||
            result.Items.Any(r=>r==null || string.IsNullOrEmpty(r.Label) || r.Id==Guid.Empty))
            throw new AdaException(Failure.Changed);
        return result;
    }

    public async Task<MemoryImpact> ReviewMemoryAsync(FeatureState state,Guid id,Guid operationId,string action,
        MemoryImpact? approved,CancellationToken ct)
    {
        if(state.ScopeId is not Guid sid || state.Epoch!=session.Owner?.DataEpoch || approved is { Blockers.Length: >0 })
            throw new AdaException(Failure.Changed);
        var body=new{operationId,action,ExpectedRevision=state.Revision,state.Epoch,Token=approved?.Token,Expires=approved?.Expires};
        var response=await session.SendAsync<MemoryImpact>(HttpMethod.Post,$"v1/scopes/{sid:D}/memory/{id:D}/review",body,ct);
        var required=approved==null?"preview": action switch
        {
            "forget"=>"hidden","restore"=>"restored","erase"=>"erased","release"=>"released",
            _=>throw new AdaException(Failure.Changed)
        };
        if(response.State!=required || response.Blockers==null || response.Affected==null || response.Counts==null ||
           approved==null && (response.Token==null || response.Expires==null))
            throw new AdaException(Failure.Changed);
        return response;
    }
}
