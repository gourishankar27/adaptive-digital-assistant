namespace Ada.Client;

public record PublicReview(Guid Stamp,string Query,PublicCall Request);
public record LookupPage(int RuleRevision,string[] Choices,string[] Terms,bool Project,string Destination,long Until,int Budget,
    int Remaining,bool Available,string Reason,string Alternative,PublicReview? Preview,ResearchRun? Run);

public sealed partial class AdaApi
{
    public async Task<LookupPage> LookupAsync(FeatureState state,Guid sid,Guid chat,CancellationToken stop,string? action=null,
        string? query=null,Guid? stamp=null,int? revision=null,string[]? terms=null,int? budget=null,Guid? note=null)
    {
        CheckAccess(state,sid);
        string path=$"v1/scopes/{sid:D}/look-up";
        var page=action==null?await session.SendAsync<LookupPage>(HttpMethod.Get,path,null,stop):
            await session.SendAsync<LookupPage>(HttpMethod.Post,path,new{operationId=Guid.NewGuid(),expectedRevision=state.Revision,
                state.Epoch,chatId=chat,action,query,stamp,ruleRevision=revision,terms=terms??[],budget,noteId=note},stop,TimeSpan.FromSeconds(60));
        if(page.Destination!="en.wikipedia.org" || page.Budget is <0 or >10 || page.Remaining is <0 or >10 ||
            page.Terms.Length>8 || page.Terms.Except(page.Choices).Any() ||
            page.Preview is {} p && (p.Request.Recipient!=page.Destination || p.Request.Method!="GET" || p.Query!=query ||
                p.Request.Kind!="search" || p.Request.Url!="https://en.wikipedia.org/w/rest.php/v1/search/page?q="+
                    Uri.EscapeDataString(p.Query).Replace("%20","+")+"&limit=3") ||
            page.Run is {} r && (r.ScopeId!=sid || r.ConversationId!=chat || r.Question!=query))
            throw new AdaException(Failure.Changed);
        return page;
    }
}
