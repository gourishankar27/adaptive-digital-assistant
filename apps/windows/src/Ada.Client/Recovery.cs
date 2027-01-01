namespace Ada.Client;

public sealed record RecoveryView(bool Ready,Guid? Stamp,string SchemaHead,int Entries,int Tables,long Bytes,
    long SnapshotAt,bool Verified,bool Synthetic);

public sealed partial class AdaApi
{
    public async Task<RecoveryView> RecoveryAsync(Guid sid,FeatureState state,Guid? stamp,CancellationToken ct)
    {
        Check(sid==state.ScopeId);
        object? body=stamp==null?null:new {state.Epoch,ExpectedRevision=state.Revision,OperationId=Guid.NewGuid(),Stamp=stamp,Review="rehearse"};
        var view=await session.SendAsync<RecoveryView>(stamp==null?HttpMethod.Get:HttpMethod.Post,
            $"v1/scopes/{sid:D}/recovery",body,ct).ConfigureAwait(false);
        Check(view.Verified==(stamp!=null) && (view.Ready?
            (view.SchemaHead=="0025" && view.Entries>=0 && view.Tables>0 && view.Bytes>0 &&
             view.SnapshotAt is >=0 and <253402300800000 && view.Stamp!=Guid.Empty && (view.Stamp==null)==view.Verified):
            (!view.Verified && view.Stamp==null)));
        return view;
    }
}
