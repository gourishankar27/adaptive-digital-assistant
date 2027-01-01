namespace Ada.Client;

public record Rival(string Explanation,double Low,double High,int Support,int Contrary);
public record Report(Guid Id,Guid Root,Guid? Parent,long At,string Kind,string Origin,string Value,string Unit,bool Withdrawn);
public record ExperimentView(Guid Id,Guid Stamp,string Question,int Edition,bool Current,bool Study,bool Automatic,
    string Metric,long PredictedAt,string Unit,string Conditions,string Stop,Rival[] Rivals,int Independent,string Outcome,
    bool Obsolete,Report[] Entries,int Related);
public record NotebookPage(ExperimentView[] Items);

public sealed partial class AdaApi
{
    public async Task<NotebookPage> NotebookAsync(FeatureState state,Guid sid,CancellationToken ct,string? action=null,
        ExperimentView? item=null,string? question=null,Guid? note=null,string? conditions=null,Guid? parent=null,
        string? kind=null,string? origin=null,string? value=null,string? unit=null)
    {
        CheckAccess(state,sid);
        string path=$"v1/scopes/{sid:D}/notebook";
        var result=action==null?await session.SendAsync<NotebookPage>(HttpMethod.Get,path,null,ct):
            await session.SendAsync<NotebookPage>(HttpMethod.Post,path,new{operationId=Guid.NewGuid(),expectedRevision=state.Revision,
                state.Epoch,action,bookId=item?.Id,stamp=item?.Stamp,question,noteId=note,conditions,parent,kind,origin,value,unit},ct,TimeSpan.FromSeconds(60));
        if(result.Items.Length>50 || result.Items.Any(x=>x.Rivals.Length is <2 or >3 || x.Entries.Length>100 ||
                x.Rivals.Any(r=>r.Low>=r.High || r.Support+r.Contrary!=x.Independent) ||
                x.Independent!=x.Entries.Count(r=>r.Kind=="observed" && !r.Withdrawn) ||
                x.Entries.Any(r=>r.At<x.PredictedAt || !x.Entries.Any(e=>e.Id==r.Root)) ||
                x.Outcome is not ("insufficient" or "one" or "none" or "conflict")))
            throw new AdaException(Failure.Changed);
        return result;
    }
}
