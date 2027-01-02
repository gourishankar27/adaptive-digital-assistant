namespace Ada.Client;

public sealed record DiaryEntry(Guid Id,long At,string Kind,string Text,string Reason,MutationRow? Undo);
public sealed record ChoicePage(Guid ScopeId,long Epoch,long Revision,DiaryEntry[] Items,Guid? Next);

public sealed partial class AdaApi
{
    public async Task<ChoicePage> ChoicesAsync(FeatureState state,Guid sid,Guid? before,CancellationToken ct)
    {
        CheckAccess(state,sid);
        var path=$"v1/scopes/{sid:D}/choices"+(before is Guid cursor?$"?before={cursor:D}":"");
        var page=await session.SendAsync<ChoicePage>(HttpMethod.Get,path,null,ct);
        if(page.ScopeId!=sid || page.Epoch!=state.Epoch || page.Revision!=state.Revision ||
           page.Items is not {Length: <=25} || page.Next==Guid.Empty || before.HasValue && before==page.Next)
            throw new AdaException(Failure.Changed);
        var seen=new HashSet<Guid>();
        var last=DateTimeOffset.MaxValue.ToUnixTimeMilliseconds();
        foreach(var x in page.Items)
        {
            if(x==null || x.Id==Guid.Empty || !seen.Add(x.Id) || x.At>last || x.At<0 ||
               x.Kind is not ("offered" or "declined" or "made" or "view" or "changed" or "saved" or "wondered" or "noticed") ||
               string.IsNullOrWhiteSpace(x.Text) || string.IsNullOrWhiteSpace(x.Reason) ||
               x.Undo is { } undo && (x.Kind!="saved" || undo.Id!=x.Id || undo.At!=x.At || !undo.Reversible ||
                    !undo.Available || undo.TargetKind!="claim" || undo.Detail!=x.Text))
                throw new AdaException(Failure.Changed);
            last=x.At;
        }
        return page;
    }
}
