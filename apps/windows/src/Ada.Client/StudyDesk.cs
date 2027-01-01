namespace Ada.Client;

public record StudyEntry(Guid Id,Guid Version,int Ordinal,int Start,int End,string Quote,string Kind,string Question,
    string Prediction,string Inference,string Uncertainty,string Verdict,int Score,int Tested,int Recall,Guid? Corrects,bool Argument);
public record ReadingPlan(Guid Id,Guid Stamp,string? Topic,Guid[] Versions,string[] Filenames,int[] Cursors,bool Paused,string Stage,
    long Due,bool Ready,bool Slower,bool ReviewDue,string Prediction,string Question,string Method,StudyEntry[] Notes,int Affected);
public record StudyPlans(ReadingPlan[] Items,bool Background);
public sealed partial class AdaApi
{
    public async Task<StudyPlans> StudyPlansAsync(FeatureState state,Guid sid,CancellationToken ct,string? action=null,
        ReadingPlan? plan=null,Guid[]? versions=null,string? topic=null)
    {
        CheckAccess(state,sid);
        var url=$"v1/scopes/{sid:D}/study-plans";
        var result=action==null?await session.SendAsync<StudyPlans>(HttpMethod.Get,url,null,ct):
            await session.SendAsync<StudyPlans>(HttpMethod.Post,url,new{operationId=Guid.NewGuid(),expectedRevision=state.Revision,
                state.Epoch,action,planId=plan?.Id,stamp=plan?.Stamp,versions=versions??[],topic},ct,TimeSpan.FromSeconds(60));
        if(result.Items.Length>3 || result.Items.Any(x=>x.Versions.Length is <1 or >100 || x.Versions.Length!=x.Cursors.Length ||
            x.Stage!="stale" && x.Versions.Length!=x.Filenames.Length || x.Notes.Any(n=>n.Score is <0 or >3 || n.Quote.Length>160 || n.Start>=n.End)))
            throw new AdaException(Failure.Changed);
        return result;
    }
}
