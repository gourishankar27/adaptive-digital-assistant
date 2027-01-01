namespace Ada.Client;

public sealed record PatternOffer(Guid Id,Guid Stamp,string Text,string Kind,int Days,int Observed,string Details,bool Shelve);
public sealed record PatternReply(Guid ScopeId,PatternOffer? Item,bool Preview);
public sealed partial class AdaApi
{
    public async Task<PatternReply> PatternsAsync(FeatureState state,Guid sid,CancellationToken cancel,string action="present",PatternOffer? prior=null)
    {
        CheckAccess(state,sid);
        var value=await session.SendAsync<PatternReply>(HttpMethod.Post,$"v1/scopes/{sid:D}/patterns",
            new {action,epoch=state.Epoch,expectedRevision=state.Revision,operationId=Guid.NewGuid(),target=prior?.Id,stamp=prior?.Stamp},cancel);
        if(value.ScopeId!=sid || value.Preview!=(action=="yes") || value.Preview && (value.Item==null || value.Item!=prior) ||
            value.Item is {} row && (row.Id==Guid.Empty || row.Stamp==Guid.Empty || row.Kind is not ("goal" or "routine") ||
                row.Days<2 || row.Days>90 || string.IsNullOrWhiteSpace(row.Text) || row.Text.Length>90))
            throw new AdaException(Failure.Changed);
        return value;
    }

    public async Task<WorkWrite> PreviewGoalAsync(FeatureState state,Guid sid,PatternOffer offer,CancellationToken cancel)
    {
        CheckAccess(state,sid);
        var draft=new WorkWrite(Guid.NewGuid(),0,new("goal",offer.Text));
        var preview=await session.SendAsync<WorkPreview>(HttpMethod.Post,$"v1/scopes/{sid:D}/work/{offer.Id:D}/preview",draft,cancel);
        if(preview.DueAt!=null || string.IsNullOrWhiteSpace(preview.PreviewHash))throw new AdaException(Failure.Changed);
        return draft with {PreviewHash=preview.PreviewHash};
    }

    public async Task ConfirmGoalAsync(FeatureState state,Guid sid,PatternOffer offer,WorkWrite draft,CancellationToken cancel)
    {
        await PatternsAsync(state,sid,cancel,"yes",offer);
        if(draft.Fields.Kind!="goal" || draft.Fields.Description!=offer.Text || draft.ExpectedRevision!=0 || offer.Kind!="goal")
            throw new AdaException(Failure.Changed);
        var receipt=await session.SendAsync<WorkReceipt>(HttpMethod.Post,$"v1/scopes/{sid:D}/work/{offer.Id:D}",draft,cancel);
        if(receipt.ItemId!=offer.Id || receipt.OperationId!=draft.OperationId)throw new AdaException(Failure.Changed);
    }
}
