using System.Text.Json;

namespace Ada.Client;

public record ComparisonRecord(Guid Id,Guid Stamp);
public record BlindPair(Guid Id,Guid Stamp,string Mode,int Index,string Question,string Left,string Right,
    Dictionary<string,string> Grades,string[] Revealed,int? Seed,string Digest):ComparisonRecord(Id,Stamp);
public record CoachingObservation(Guid Id,Guid Stamp,int Day,string Phase,string Policy,string Outcome,
    Dictionary<string,JsonElement> Summary,string[] Today):ComparisonRecord(Id,Stamp);
public record ComparisonPage(Guid ScopeId,BlindPair[] Items,CoachingObservation? Trial,Dictionary<string,int> Totals);

public sealed partial class AdaApi
{
    public async Task<ComparisonPage> ComparisonAsync(FeatureState state,Guid sid,CancellationToken stop,
        string? action=null,ComparisonRecord? entry=null,int index=0,string mode="frozen",string? outcome=null,
        string? signal=null,string? choice=null,string measure="overall")
    {
        CheckAccess(state,sid);
        var path=$"v1/scopes/{sid:D}/workshop/comparisons";
        var value=action==null
            ?await session.SendAsync<ComparisonPage>(HttpMethod.Get,path,null,stop)
            :await session.SendAsync<ComparisonPage>(HttpMethod.Post,path,
                new {operationId=Guid.NewGuid(),epoch=state.Epoch,expectedRevision=state.Revision,action,target=entry?.Id,
                  stamp=entry?.Stamp,index,mode,outcome,signal,choice,measure},stop,TimeSpan.FromSeconds(70));
        if(value.ScopeId!=sid || value.Items is null || value.Totals==null || value.Items.Length>256 ||
            value.Items.Any(x=>x==null || x.Stamp==Guid.Empty || x.Id==Guid.Empty || x.Grades==null || x.Revealed==null ||
                x.Revealed.Length!=(x.Grades.ContainsKey("overall")?2:0) || x.Seed.HasValue!=(x.Revealed.Length>0) ||
                x.Digest?.Length!=64 || x.Mode is not ("ranked" or "frozen" or "brief")) ||
            value.Trial is { } t && (t.Day is <1 or >14 || t.Summary==null || t.Today==null || t.Id==Guid.Empty))
            throw new AdaException(Failure.Changed);
        return value;
    }
}
