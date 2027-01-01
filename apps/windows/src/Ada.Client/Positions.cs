namespace Ada.Client;

public record ViewDraft(Guid Id,Guid Stamp,string Category,string Claim,string Basis,bool Duplicate);
public record ViewStep(Guid Id,long At,long Dated,string Origin,int Before,int After,string Basis,string Position,string Strength,
    string Limitation,string Test,string Weight);
public record PositionItem(Guid Id,Guid Stamp,string Category,string Claim,string Position,string Strength,Guid? Counter,ViewStep[] Changes);
public record PositionsPage(Guid ScopeId,ViewDraft? Draft,PositionItem[] Items);

public sealed partial class AdaApi
{
    public async Task<PositionsPage> PositionsAsync(FeatureState state,Guid scope,CancellationToken stop,Guid? request=null,
        string? action=null,Guid? target=null,Guid? stamp=null,string resolver="argument")
    {
        CheckAccess(state,scope);
        if(resolver is not ("argument" or "study" or "notebook"))throw new AdaException(Failure.Changed);
        var path=$"v1/scopes/{scope:D}/positions";
        var page=action==null
            ?await session.SendAsync<PositionsPage>(HttpMethod.Get,path+(request.HasValue?$"?request={request:D}&resolver={resolver}":""),null,stop)
            :await session.SendAsync<PositionsPage>(HttpMethod.Post,path,new {operationId=Guid.NewGuid(),expectedRevision=state.Revision,
                epoch=state.Epoch,action,target,stamp,resolver},stop);
        if(page.ScopeId!=scope || request!=page.Draft?.Id || page.Items==null ||
           page.Items.Any(x=>x==null || x.Changes==null || x.Changes.Length==0 || x.Stamp==Guid.Empty || x.Id==Guid.Empty ||
                x.Category is not ("empirical" or "taste") || x.Changes.Any(v=>v==null || v.Id==Guid.Empty ||
                v.At is <1 or >253402300799999L || v.Dated is <1 or >253402300799999L || v.Before>=v.After) ||
                (x.Counter is Guid id && !x.Changes.Any(v=>v.Id==id))))throw new AdaException(Failure.Changed);
        return page;
    }
}
