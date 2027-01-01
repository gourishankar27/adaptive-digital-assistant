namespace Ada.Client;

public sealed record MutationRow(Guid Id,long At,string Cause,string Actor,string TargetKind,Guid Target,Guid? Chat,bool Available,
    bool Reversible,string Detail,int? Previous,int? Following);
public sealed record MutationPage(string Day,string Zone,int Total,MutationRow[] Items,int Offset,long Revision,Guid ScopeId,long Epoch);
public sealed record ReversePlan(Guid? Token,long? Expires,string State,string Reason,Dictionary<string,int> Affects);

public sealed partial class AdaApi
{
    internal void CheckAccess(FeatureState state,Guid sid)
    {
        if(state.ScopeId!=sid || session.Owner?.DataEpoch!=state.Epoch)throw new AdaException(Failure.Changed);
    }

    public async Task<MutationPage> ChangesAsync(FeatureState state,Guid sid,Guid? conversation,DateOnly? day,int offset,CancellationToken ct)
    {
        CheckAccess(state,sid);
        var path=$"v1/me/memory-changes?scope_id={sid:D}&offset={offset}" +
            (conversation.HasValue?$"&conversation_id={conversation:D}":day.HasValue?"&day="+day.Value.ToString("yyyy-MM-dd",System.Globalization.CultureInfo.InvariantCulture):"");
        var data=await session.SendAsync<MutationPage>(HttpMethod.Get,path,null,ct);
        if(data.ScopeId!=sid || data.Epoch!=state.Epoch || data.Revision!=state.Revision || data.Offset!=offset ||
            data.Items is not {Length: <=40} || data.Items.Any(x=>x==null || conversation.HasValue && x.Chat!=conversation) ||
            !DateOnly.TryParseExact(data.Day,"yyyy-MM-dd",out _))throw new AdaException(Failure.Changed);
        return data;
    }

    public async Task<ReversePlan> UndoChangeAsync(FeatureState state,Guid sid,Guid change,Guid operationId,ReversePlan? review,CancellationToken ct)
    {
        CheckAccess(state,sid);
        var body=new{operationId,ExpectedRevision=state.Revision,state.Epoch,Token=review?.Token,Expires=review?.Expires};
        var data=await session.SendAsync<ReversePlan>(HttpMethod.Post,$"v1/scopes/{sid:D}/changes/{change:D}/reverse",body,ct);
        if(data.Affects==null || string.IsNullOrWhiteSpace(data.Reason) ||
           (review==null ? data.State!="preview" || data.Token==null || data.Expires==null : data.State!="reversed"))
            throw new AdaException(Failure.Changed);
        return data;
    }
}
