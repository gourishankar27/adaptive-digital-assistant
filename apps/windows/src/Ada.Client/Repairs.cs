namespace Ada.Client;

public sealed record CheckFact(Guid Id,string Detail,string Quote,long Date,bool CanHide);
public sealed record Finding(Guid Id,string Code,string Title,CheckFact[] Facts);
public sealed record RepairList(Guid ScopeId,int Checked,int Total,int Offset,Guid? Cursor,Finding[] Items,MemoryImpact? Impact);

public sealed partial class AdaApi
{
    public async Task<RepairList> RepairsAsync(FeatureState state, Guid sid,CancellationToken ct,
        int offset=0,string? action=null,Guid? cursor=null,Guid? finding=null,Guid? target=null,Guid? operation=null, MemoryImpact? preview=null)
    {
        CheckAccess(state,sid);
        string path=$"v1/scopes/{sid:D}/memory/checks";
        var page=action==null?await session.SendAsync<RepairList>(HttpMethod.Get,path+"?offset="+offset,null,ct)
            :await session.SendAsync<RepairList>(HttpMethod.Post,path,new{operationId=operation??Guid.NewGuid(),
                expectedRevision=state.Revision,state.Epoch,action,cursor,finding,target,token=preview?.Token,expires=preview?.Expires},ct);
        if(page.ScopeId!=sid || page.Offset!=offset || page.Checked<0 || page.Total<0 || page.Items is not {Length:<=25} ||
            page.Items.Any(x=>x==null || x.Facts is not {Length:1 or 2} || x.Facts.Any(f=>f==null || f.Id==Guid.Empty || f.Detail==null)) ||
            action=="hide" && (preview==null ? page.Impact is not {State:"preview",Token:not null,Expires:not null}
                :page.Impact?.State!="hidden"))throw new AdaException(Failure.Changed);
        return page;
    }
}
