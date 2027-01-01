namespace Ada.Client;

public sealed record SourceAge(Guid Id,Guid ScopeId,string Label,long Effective,long Recorded,long? Confirmed,string Quote,
    string Citation,bool Historical,Guid? Stamp,bool CanConfirm);
public sealed record Attribution(Guid RequestId, Guid ConversationId,SourceAge[] Items);

public sealed partial class AdaApi
{
    private static bool ValidAge(SourceAge? age,Guid scope)=>age!=null && age.ScopeId==scope &&
        age.Id!=Guid.Empty && !string.IsNullOrWhiteSpace(age.Quote) && age.Recorded is >0 and <=253402300799999L &&
        age.Effective is >=0 and <=253402300799999L && age.Confirmed is null or >=0 and <=253402300799999L &&
        age.Label is "said" or "confirmed" or "may be outdated" or "disputed" or "imported document";
    public async Task<SourceAge> SourceAgeAsync(FeatureState state,Guid sid, Guid id,CancellationToken ct,Guid? stamp=null)
    {
        CheckAccess(state,sid);
        var path=$"v1/scopes/{sid:D}/memory/{id:D}/";
        var detail=stamp.HasValue
            ? await session.SendAsync<SourceAge>(HttpMethod.Post,path+"confirm-current",
                new{operationId=Guid.NewGuid(),expectedRevision=state.Revision,state.Epoch,stamp},ct)
            : await session.SendAsync<SourceAge>(HttpMethod.Get,path+"sureness",null,ct);
        if(!ValidAge(detail,sid) || detail.Id!=id || detail.Historical || !detail.Stamp.HasValue)
            throw new AdaException(Failure.Changed);
        return detail;
    }
    public async Task<SourceAge[]> AttributionAsync(FeatureState state, Guid sid,Guid cid,Guid request,CancellationToken ct)
    {
        CheckAccess(state,sid);
        var result=await session.SendAsync<Attribution>(HttpMethod.Get,
            $"v1/requests/{request:D}/sureness?scope_id={sid:D}&conversation_id={cid:D}",null,ct);
        if(result.RequestId!=request || result.ConversationId!=cid || result.Items==null ||
            result.Items.Any(x=>!ValidAge(x,sid) || string.IsNullOrEmpty(x.Citation)))throw new AdaException(Failure.Changed);
        return result.Items;
    }
}
