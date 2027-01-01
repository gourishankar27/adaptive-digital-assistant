namespace Ada.Client;

public record BackgroundState(Guid ScopeId,long Epoch,long Revision,bool Paused,string Reason,long? ObservationAgeMs,
    string? Kind,int? LeaseMs,long? NextWindow,string? Last);

public sealed partial class AdaApi
{
    public async Task<BackgroundState> BackgroundAsync(FeatureState state,Guid sid,CancellationToken token)
    {
        CheckAccess(state,sid);
        var data=await session.SendAsync<BackgroundState>(HttpMethod.Get,$"v1/me/background?scope_id={sid:D}",null,token);
        if(data.ScopeId!=sid || data.Epoch!=state.Epoch || data.Revision!=state.Revision ||
            data.Paused!=state.PauseBackground || string.IsNullOrEmpty(data.Reason) ||
            data.ObservationAgeMs<0 || data.LeaseMs is <0 or >60000 || data.Kind!=null && data.LeaseMs==null)
            throw new AdaException(Failure.Changed);
        return data;
    }

    public async Task PauseAsync(BackgroundState current,CancellationToken token)
    {
        var op=Guid.NewGuid();
        var result=await session.SendAsync<FeatureReceipt>(HttpMethod.Put,"v1/me/background",
            new {current.ScopeId,current.Epoch,operationId=op,expectedRevision=current.Revision,paused=!current.Paused},token);
        if(result.OperationId!=op || result.Revision<=current.Revision)throw new AdaException(Failure.Changed);
    }
}
