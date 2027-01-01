namespace Ada.Client;

public sealed record Edition(Guid Id,string Medium,string Title,string Body,string Purpose,string Audience,
    string[] Invented,string? Citation,long At);
public sealed record Creation(Guid Id,Guid Stamp,bool Autonomous,string Rating,bool Away,Edition[] Editions);
public sealed record Creations(Creation[] Items,bool Full,Guid? Preview,int Affected,Guid? Created,Guid? Mentioned);

public sealed partial class AdaApi
{
    public async Task<Creations> CreationsAsync(FeatureState state,Guid scope,CancellationToken ct,
        string? action=null,Creation? row=null,string brief="",string audience="general",Guid? document=null,
        Guid? preview=null,Guid? request=null,Guid? op=null)
    {
        Check(state.ScopeId==scope);
        object? body=action==null?null:new {OperationId=op??Guid.NewGuid(),ExpectedRevision=state.Revision,
            state.Epoch,Action=action,Item=row?.Id,Stamp=row?.Stamp,Brief=brief,Audience=audience,
            Document=document,Preview=preview,Request=request};
        var page=await session.SendAsync<Creations>(body==null?HttpMethod.Get:HttpMethod.Post,$"v1/scopes/{scope:D}/shelf",body,ct).ConfigureAwait(false);
        Check(page.Items is {Length:<=200} && page.Items.All(i=>i.Editions is {Length:>0 and <=6} && i.Id!=Guid.Empty));
        return page;
    }
}
