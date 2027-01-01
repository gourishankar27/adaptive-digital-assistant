namespace Ada.Client;

public sealed record NightItem(Guid Id,Guid Night,long Date,string Predicate,string Value,string Quote,string Reason,Guid? Claim,Guid? Stamp);
public sealed record NightSummary(Guid ScopeId,bool Allowed,bool Automatic,Guid? Stamp,string Result,NightItem[] Ideas,
    NightItem[] Saved,int Reviewed,int Quarantined,int Affected,int Protected,Guid? Token,long? Expires,Guid[] Nights,Dictionary<Guid,long> Dates);

public sealed partial class AdaApi
{
    public async Task<NightSummary> NightsAsync(FeatureState state,Guid sid,CancellationToken cancel,string? action=null,
        Guid? chat=null,Guid? night=null,Guid? target=null,Guid? stamp=null,Guid? operation=null,NightSummary? preview=null)
    {
        CheckAccess(state,sid);
        string path=$"v1/scopes/{sid:D}/memory/ideas";
        var data=action==null
            ? await session.SendAsync<NightSummary>(HttpMethod.Get,night.HasValue?$"v1/me/nights?scope_id={sid:D}&night={night:D}":
                path+(chat.HasValue?$"?conversation_id={chat:D}":""),null,cancel)
            : await session.SendAsync<NightSummary>(HttpMethod.Post,path,new {action,epoch=state.Epoch,expectedRevision=state.Revision,
                operationId=operation??Guid.NewGuid(),conversationId=chat,night,target,stamp,token=preview?.Token,expires=preview?.Expires},cancel,
                TimeSpan.FromSeconds(45));
        if(data.ScopeId!=sid || data.Ideas==null || data.Saved==null || data.Nights==null || data.Dates==null ||
            data.Nights.Any(id=>!data.Dates.TryGetValue(id,out long at) || at is <1 or >253402300799999L) ||
            data.Ideas.Concat(data.Saved).Any(i=>i==null || i.Date is <1 or >253402300799999L || i.Id==Guid.Empty ||
                string.IsNullOrWhiteSpace(i.Quote) || string.IsNullOrWhiteSpace(i.Value) || !i.Quote.Contains(i.Value,StringComparison.Ordinal)) ||
            chat.HasValue && data.Stamp==null || action=="undo" && preview==null &&
            (data.Token==null || data.Expires==null || data.Affected!=data.Saved.Length || data.Saved.Length==0 ||
            data.Saved.Any(i=>i.Night!=night || target.HasValue && i.Id!=target)))throw new AdaException(Failure.Changed);
        return data;
    }
}
