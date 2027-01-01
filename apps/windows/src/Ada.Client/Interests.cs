namespace Ada.Client;

public record Interest(Guid Id,int Revision,string Subject,string Area,string Question,string Why,bool Pinned,bool Quiet,double Weight,long? AskedAt);
public record Interests(bool Consent,string[] Topics,Interest[] Items,Guid? Asked);
public record QuestionSettings(bool Enabled,bool ChatEnabled,bool InboxEnabled,bool NotificationsEnabled,string Frequency,string Depth,Dictionary<string,string> Topics);
public record QuestionPolicy(string Version,int Revision,QuestionSettings Settings);
public record QuestionReceipt(Guid OperationId);

public sealed partial class AdaApi
{
    public Task<QuestionPolicy> QuestionPolicyAsync(CancellationToken ct)=>
        session.SendAsync<QuestionPolicy>(HttpMethod.Get,"v1/curiosity/policy",null,ct);
    public async Task SetQuestionsAsync(QuestionPolicy current,QuestionSettings settings,CancellationToken ct)
    {
        if(current.Version!="ada-curiosity-v1" || settings.NotificationsEnabled)throw new AdaException(Failure.Changed);
        var operationId=Guid.NewGuid();
        var got=await session.SendAsync<QuestionReceipt>(HttpMethod.Post,"v1/curiosity/policy",
            new{operationId,expectedRevision=current.Revision,settings},ct);
        if(got.OperationId!=operationId)throw new AdaException(Failure.Changed);
    }

    public async Task<Interests> InterestsAsync(FeatureState state,Guid scope,CancellationToken ct,string? action=null,
        Interest? item=null,Guid? request=null,Guid? op=null)
    {
        CheckAccess(state,scope);
        var route=$"v1/scopes/{scope:D}/interests";
        var page=action==null?await session.SendAsync<Interests>(HttpMethod.Get,route,null,ct):
            await session.SendAsync<Interests>(HttpMethod.Post,route,new{operationId=op??Guid.NewGuid(),expectedRevision=state.Revision,
                state.Epoch,action,itemId=item?.Id,revision=item?.Revision,requestId=request},ct);
        if(page.Items.Length>120 || page.Items.Any(x=>x.Question.Length>165 || x.Why.Length>190 || !page.Topics.Contains(x.Area)) ||
           page.Asked.HasValue && !page.Items.Any(x=>x.Id==page.Asked && !x.Quiet && x.AskedAt.HasValue))
            throw new AdaException(Failure.Changed);
        return page;
    }
}
