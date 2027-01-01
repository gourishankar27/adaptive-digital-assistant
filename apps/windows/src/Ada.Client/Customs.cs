namespace Ada.Client;

public sealed record Tradition(Guid Id,Guid Stamp,string Topic,string Phrase,string Style,long NextAt,long Expires);
public sealed record Customs(Tradition[] Items,Tradition[] Suggestions,Guid? Shown);

public sealed partial class AdaApi
{
    public async Task<Customs> CustomsAsync(FeatureState state,Guid scope,CancellationToken stop,
        string? action=null,Tradition? row=null,Guid? request=null,Guid? operation=null)
    {
        Check(state.ScopeId==scope);
        object? body=action==null?null:new{state.Epoch,ExpectedRevision=state.Revision,OperationId=operation??Guid.NewGuid(),
            Action=action,Item=row?.Id,Stamp=row?.Stamp,Request=request};
        var page=await session.SendAsync<Customs>(body==null?HttpMethod.Get:HttpMethod.Post,$"v1/scopes/{scope:D}/customs",body,stop).ConfigureAwait(false);
        Check(page.Items is {Length:<=32} && page.Suggestions is {Length:<=20} &&
            page.Items.Concat(page.Suggestions).All(r=>r.Id!=Guid.Empty && r.Stamp!=Guid.Empty && r.Style is "ritual" or "joke" &&
                r.Topic is {Length:>0 and <=36} && r.Phrase is {Length:>0 and <=90} && r.Expires is >0 and <=253402300799999));
        return page;
    }
}
