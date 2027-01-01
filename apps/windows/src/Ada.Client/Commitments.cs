namespace Ada.Client;

public sealed record PromiseLine(Guid Id,Guid Stamp,Guid Request,string Quote,string Capability,string State,long Created,
    long? Deadline,Guid? Schedule,Guid? Proof,string Reason,bool CanAccept,bool CanWithdraw);
public sealed record PromisePage(Guid ScopeId,PromiseLine[] Items);
public sealed record PromiseCorrection(string Notice);

public sealed partial class AdaApi
{
    public async Task<PromisePage> OwedAsync(FeatureState state,Guid sid,CancellationToken cancel,
        string? action=null,PromiseLine? item=null,Guid? target=null)
    {
        CheckAccess(state,sid);
        var result=action==null
            ? await session.SendAsync<PromisePage>(HttpMethod.Get,$"v1/me/commitments?scope_id={sid:D}",null,cancel)
            : await session.SendAsync<PromisePage>(HttpMethod.Post,$"v1/me/commitments/{item!.Id:D}/actions",
                new {action,operationId=Guid.NewGuid(),scopeId=sid,epoch=state.Epoch,expectedRevision=state.Revision,item.Stamp,target},cancel);
        if(result.ScopeId!=sid || result.Items==null || result.Items.Any(x=>x==null || x.Id==Guid.Empty || x.Stamp==Guid.Empty ||
            string.IsNullOrWhiteSpace(x.Quote) || x.Created is <1 or >253402300799999L || x.Deadline is <1 or >253402300799999L ||
            x.State is not ("said" or "unsupported" or "accepted" or "planned" or "missed" or "changed" or "completed") ||
            (x.State=="completed")!=x.Proof.HasValue || x.State=="planned" && !x.Schedule.HasValue))
            throw new AdaException(Failure.Changed);
        return result;
    }
    public Task<PromiseCorrection> CorrectPromiseAsync(FeatureState state,Guid sid,Guid rid,Guid operation,CancellationToken cancel)
    {
        CheckAccess(state,sid);
        return session.SendAsync<PromiseCorrection>(HttpMethod.Post,$"v1/requests/{rid:D}/commitment-correction",
            new {operationId=operation,scopeId=sid,epoch=state.Epoch,expectedRevision=state.Revision},cancel);
    }
}
