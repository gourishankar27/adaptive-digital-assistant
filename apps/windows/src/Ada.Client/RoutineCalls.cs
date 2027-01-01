namespace Ada.Client;

public sealed record StepData(string Kind,string Value);
public sealed record RoutineProposal(StepData[] Steps);
public sealed record RoutineReply(string Answer);
public sealed record StationGrant(Guid ScopeId,long Epoch,Guid? GrantId,string[] Actions,bool Online,long ExpiresAt,bool PrivateDisplay);
public sealed record StationPreview(Guid OperationId,Guid PreviewId,string Action,string Target,string Version,string Effects,long ExpiresAt);
public sealed record StationStatus(Guid OperationId,Guid ScopeId,string State,long ExpiresAt,StationPreview? Preview);

public sealed partial class AdaApi
{
    private async Task<T> RoutineCall<T>(Guid scope,FeatureState state,string mode,string text,CancellationToken stop)
    {
        Check(state.ScopeId==scope && state.Epoch==session.Owner?.DataEpoch);
        return await session.SendAsync<T>(HttpMethod.Post,$"v1/scopes/{scope:D}/routines/{mode}",
            new{OperationId=Guid.NewGuid(),state.Epoch,ExpectedRevision=state.Revision,Text=text},stop,TimeSpan.FromSeconds(22));
    }
    public async Task<StepData[]> RoutineDraftAsync(Guid scope,FeatureState state,string text,CancellationToken stop)
    {
        var result=await RoutineCall<RoutineProposal>(scope,state,"draft",text,stop);
        Check(result.Steps is {Length:>=1 and <=20} && result.Steps.All(s=>s!=null &&
            (s.Kind is "app" or "web" or "memory"?s.Value=="":s.Kind is "command" or "speech" or "question" or "wait" &&
                !string.IsNullOrWhiteSpace(s.Value) && text.Contains(s.Value,StringComparison.Ordinal))));
        return result.Steps;
    }
    public async Task<string> RoutineQuestionAsync(Guid scope,FeatureState state,string text,CancellationToken stop)
    {
        var result=await RoutineCall<RoutineReply>(scope,state,"question",text,stop);
        Check(result.Answer is {Length:>=1 and <=1200});
        return result.Answer;
    }
    public async Task<StationGrant> EnrolledAsync(Guid scope,CancellationToken stop)
    {
        var grant=await session.SendAsync<StationGrant>(HttpMethod.Get,$"v1/scopes/{scope:D}/station/grant",null,stop);
        Check(grant.ScopeId==scope && grant.Epoch==session.Owner?.DataEpoch && grant.Actions is {Length:<=9});
        return grant;
    }
    private async Task<StationStatus> StationCall(Guid id,Guid op,string path,object? body,CancellationToken token)
    {
        var result=await session.SendAsync<StationStatus>(body==null?HttpMethod.Get:HttpMethod.Post,
            $"v1/scopes/{id:D}/station/"+path,body,token);
        Check(result.ScopeId==id && result.OperationId==op && result.State is
            "requested" or "executing" or "preview" or "approved" or "completed" or "failed" or "declined" or "unknown");
        if(result.State=="preview")Check(result.Preview is {} p && p.OperationId==op && p.PreviewId!=Guid.Empty &&
            p.Target is {Length:>0 and <=96} && p.Effects is {Length:>0 and <=400} && p.Version is {Length:64});
        return result;
    }
    public Task<StationStatus> RequestStationAsync(Guid id,Guid op,StationGrant grant,string action,CancellationToken stop)
    {
        Check(grant.ScopeId==id && grant.Online && grant.GrantId!=null && grant.Actions.Contains(action)
            && action is "calculator" or "workspace");
        return StationCall(id,op,"request",new{OperationId=op,ExpectedEpoch=grant.Epoch,grant.GrantId,Action=action},stop);
    }
    public Task<StationStatus> ApproveStationAsync(Guid id,Guid op,Guid grant,StationPreview preview,CancellationToken stop)
    {
        Check(preview.OperationId==op && preview.Action is "calculator" or "workspace");
        return StationCall(id,op,"decision",new{OperationId=op,GrantId=grant,preview.PreviewId,Decision="approve",
            Method="tap",Foreground=true,Unlocked=true},stop);
    }
    public Task<StationStatus> CheckStationAsync(Guid id,Guid op,CancellationToken stop)=>
        StationCall(id,op,$"operations/{op:D}",null,stop);
    public Task<StationStatus> DismissStationAsync(Guid id,Guid op,CancellationToken stop)=>
        StationCall(id,op,$"operations/{op:D}/dismiss",new{},stop);
}
