namespace Ada.Client;

public sealed record RecallDetail(Guid Id,Guid ScopeId,bool Pinned,bool Sleeping,int Count,int Size,Guid Stamp,int Uses,bool CanPin);
public sealed record RecallConnection(SourceAge? Fact);

public sealed partial class AdaApi
{
    public async Task<RecallDetail> RecallAsync(FeatureState state,Guid sid,Guid id,CancellationToken ct,
        RecallDetail? prior=null,string? action=null)
    {
        CheckAccess(state,sid);
        var path=$"v1/scopes/{sid:D}/memory/{id:D}/recall";
        var result=prior==null?await session.SendAsync<RecallDetail>(HttpMethod.Get,path,null,ct)
            :await session.SendAsync<RecallDetail>(HttpMethod.Post,path,
                new{expectedRevision=state.Revision,state.Epoch,operationId=Guid.NewGuid(),prior.Stamp,action},ct);
        if(result.Id!=id || result.ScopeId!=sid || result.Stamp==Guid.Empty || result.Size<0 ||
            result.Count<0 || result.Uses<0 || result is {Pinned:true,Sleeping:true}) throw new AdaException(Failure.Changed);
        return result;
    }

    public async Task<SourceAge?> RelatedAsync(FeatureState state, Guid sid,Guid request,Guid operationId,CancellationToken ct)
    {
        CheckAccess(state,sid);
        var response=await session.SendAsync<RecallConnection>(HttpMethod.Post,$"v1/scopes/{sid:D}/recall/{request:D}/connection",
            new{expectedRevision=state.Revision,state.Epoch,operationId},ct);
        if(response.Fact is {} fact && (!ValidAge(fact,sid) || fact.Historical || fact.Label is not ("said" or "confirmed")))
            throw new AdaException(Failure.Changed);
        return response.Fact;
    }
}
