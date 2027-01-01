namespace Ada.Client;

public sealed record FollowSignals(long Age,bool Foreground,bool Unlocked,bool Free,bool Approval,bool Presentation,
    bool Music,bool Call,bool Voice,bool Reply,bool Distress);
public sealed record FollowItem(Guid Id,Guid Stamp,string Category,long Earliest,long Expires,string Status,double Weight,long Rest);
public sealed record FollowDecision(long At,string Category,string Action,string Status);
public sealed record FollowPage(string Protocol,FollowItem[] Items,FollowDecision[] Decisions,bool Stopped,bool Speak,long Hold);
public sealed record Invitation(string Protocol,string State,Guid? LeaseId,Guid? ItemId,long Until,string Question);

public sealed partial class AdaApi
{
    private const string FollowVersion="ada-follow-up-v2";
    private static string FollowPath(Guid sid)=>$"v1/scopes/{sid:D}/follow-ups/v2";

    public async Task<FollowPage> FollowPageAsync(Guid sid,CancellationToken stop)
    {
        var page=await session.SendAsync<FollowPage>(HttpMethod.Get,FollowPath(sid),null,stop).ConfigureAwait(false);
        Check(page.Protocol==FollowVersion && page.Items is {Length:<=100} && page.Decisions is {Length:<=20});
        return page;
    }

    public async Task<ModePanel> FollowPresenceAsync(ModePanel m,bool ownSpace,CancellationToken stop)=>
        CheckMode(await session.SendAsync<ModePanel>(HttpMethod.Post,$"v1/scopes/{m.ScopeId:D}/outreach/presence",
            new {ExpectedEpoch=m.Epoch,ExpectedRevision=m.Revision,Foreground=true,Unlocked=true,SafeRoute=ownSpace,
                PrivateSpace=ownSpace,Guests=false,Shared=false,Call=false,Focus=false},stop).ConfigureAwait(false),m.ScopeId);

    public async Task<ModePanel> OutreachAsync(ModePanel m,bool enabled,bool speech,string zone,CancellationToken stop)=>
        CheckMode(await session.SendAsync<ModePanel>(HttpMethod.Put,$"v1/scopes/{m.ScopeId:D}/outreach/mode",
            new ModeChange(Guid.NewGuid(),m.Epoch,m.Revision,m.Selected,zone,m.QuietStart,m.QuietEnd,
                enabled,!enabled,speech,enabled),stop).ConfigureAwait(false),m.ScopeId);

    public async Task<Invitation> FollowAsync(FeatureState consent,ModePanel mode,string action,CancellationToken stop,
        Guid? item=null,Guid? lease=null,Guid? op=null,FollowSignals? signals=null,bool speech=false,
        bool? enabled=null,Guid? stamp=null,int? workRevision=null)
    {
        Check(mode.ScopeId==consent.ScopeId && consent.Epoch==mode.Epoch);
        var body=new {Protocol=FollowVersion,OperationId=op??Guid.NewGuid(),ExpectedRevision=consent.Revision,consent.Epoch,
            ModeRevision=mode.Revision,Action=action,ItemId=item,LeaseId=lease,Signals=signals,Enabled=enabled,Stamp=stamp,
            WorkRevision=workRevision,Channel=speech?"speech":"notice"};
        var result=await session.SendAsync<Invitation>(HttpMethod.Post,FollowPath(mode.ScopeId),body,stop).ConfigureAwait(false);
        Check(result.Protocol==FollowVersion && (result.State is "held" or "claimed" or "invited" or "open" or "updated")
            && (string.IsNullOrEmpty(result.Question) || action=="yes" && result.State=="open" && result.ItemId==item));
        return result;
    }
}
