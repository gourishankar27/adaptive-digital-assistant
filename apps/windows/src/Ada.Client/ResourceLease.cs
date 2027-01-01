namespace Ada.Client;

public sealed record ResourceLease(Guid Challenge,string Box);
public sealed record SharedVoice(Guid ScopeId,long PolicyRevision,string Manual,long? Expires,string Reason,
    bool Active,string State,int CooldownSeconds,int? ResidentMib,long Generation);

public sealed partial class AdaApi
{
    public async Task<ResourceLease> VoiceProofAsync(FeatureState state,Guid scopeId,CancellationToken token)
    {
        CheckAccess(state,scopeId);
        var link=await session.SendAsync<ResourceLease>(HttpMethod.Post,"v1/laptop-voice/local-proof",new{scopeId},token);
        if(link.Challenge==Guid.Empty || link.Box is not {Length:>0 and <4096}) throw new AdaException(Failure.Changed);
        return link;
    }

    public async Task<SharedVoice> ResourcesAsync(FeatureState state,Guid scopeId,ResourceLease link,string proof,
        string action,long policyRevision,Guid operationId,CancellationToken token,bool sample=false,int? otherGpu=null)
    {
        CheckAccess(state,scopeId);
        var result=await session.SendAsync<SharedVoice>(sample?HttpMethod.Post:HttpMethod.Put,
            "v1/laptop-voice/resources"+(sample?"/sample":""),
            new{scopeId,state.Epoch,expectedRevision=state.Revision,operationId,action,policyRevision,
                link.Challenge,proof,fullScreen=otherGpu!=null,otherGpu},token);
        CheckAccess(state,scopeId);
        if(result.ScopeId!=scopeId || result.PolicyRevision<policyRevision || result.Generation<0 ||
            result.Manual is not ("none" or "hour" or "tonight" or "hold") ||
            result.State is not ("off" or "starting" or "ready") || string.IsNullOrWhiteSpace(result.Reason) ||
            result.CooldownSeconds is <0 or >7200 || result.ResidentMib is <1 or >131072 ||
            result.Expires is <0 or >253402300799999L)throw new AdaException(Failure.Changed);
        return result;
    }
}
