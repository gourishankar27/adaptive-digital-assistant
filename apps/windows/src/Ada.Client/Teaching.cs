namespace Ada.Client;

public record MethodEntry(Guid Id,Guid Stamp,string Setting);
public record MethodCue(Guid Id,Guid Stamp,string Setting,string Origin):MethodEntry(Id,Stamp,Setting);
public record MethodVote(Guid Id,Guid Stamp,string Setting,Guid Request,Guid? Trial,string Signal,string Date,bool Progress):MethodEntry(Id,Stamp,Setting);
public record Experiment(Guid Id,Guid Stamp,string Setting,string Method,string Expectation,string State,string Reason,
    long Review,bool Recommend,string? Decision,string[] History,bool CanUndo,string Cue):MethodEntry(Id,Stamp,Setting);
public record MethodPage(Guid ScopeId,MethodVote? Feedback,MethodVote[] Votes,Experiment[] Items,MethodCue[] Suggestions);

public sealed partial class AdaApi
{
    public async Task<MethodPage> MethodsAsync(FeatureState state,Guid scope,CancellationToken stop,
        Guid? request=null,MethodEntry? target=null,string? action=null,string? signal=null)
    {
        CheckAccess(state,scope);
        var path=$"v1/scopes/{scope:D}/methods";
        var result=action is null
            ?await session.SendAsync<MethodPage>(HttpMethod.Get,path+(request.HasValue?$"?request={request:D}":""),null,stop)
            :await session.SendAsync<MethodPage>(HttpMethod.Post,path,new {operationId=Guid.NewGuid(),epoch=state.Epoch,
                expectedRevision=state.Revision,action,target=target!.Id,target.Stamp,signal},stop);
        if(result.ScopeId!=scope || result.Feedback?.Request!=request ||
           result.Items is null || result.Votes is null || result.Suggestions is null ||
           result.Items.Cast<MethodEntry>().Concat(result.Votes).Concat(result.Suggestions).Any(x=>
               x==null || x.Id==Guid.Empty || x.Stamp==Guid.Empty || x.Setting is not ("learn" or "plan" or "debug")) ||
           result.Items.Any(x=>x.History==null || x.Review is <1 or >253402300799999L || string.IsNullOrWhiteSpace(x.Method)) ||
           result.Votes.Any(x=>x.Id!=x.Request))throw new AdaException(Failure.Changed);
        return result;
    }
}
