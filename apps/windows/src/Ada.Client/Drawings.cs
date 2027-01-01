using System.Text.Json.Serialization;

namespace Ada.Client;

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
public sealed record ExampleGraph(int Version,Guid Target,string Kind,Guid Stamp,bool Saved,string Function,int Level,
    string Unit,string Alternative)
{
    public bool Valid=>Version==1 && Kind is "note" or "answer" or "piece" && Stamp!=Guid.Empty && Target!=Guid.Empty &&
        Function is "line" or "step" or "sine" or "delay" or "growth" or "decay" or "sum" &&
        Level is >=0 and <=1000 && Unit==(Function=="delay"?"ms":"‰") &&
        Alternative is {Length:>10 and <=150} && Alternative.StartsWith("Example · ",StringComparison.Ordinal) &&
        !Alternative.Any(v=>char.IsControl(v) || v is '<' or '>' or ':' or '/' or '\\' || char.GetUnicodeCategory(v)==System.Globalization.UnicodeCategory.Format);
}

public sealed partial class AdaApi
{
    public async Task<ExampleGraph> DrawingAsync(FeatureState state,Guid scope,string kind,Guid target,CancellationToken ct,
        string action="preview",Guid? stamp=null,string function="delay",int level=0)
    {
        Check(state.ScopeId==scope);
        var body=new {OperationId=Guid.NewGuid(),ExpectedRevision=state.Revision,state.Epoch,Kind=kind,Target=target,
            Action=action,Stamp=stamp,Function=function,Level=level};
        var diagram=await session.SendAsync<ExampleGraph>(HttpMethod.Post,$"v1/scopes/{scope:D}/drawings",body,ct).ConfigureAwait(false);
        Check(diagram.Valid && diagram.Kind==kind && diagram.Target==target);
        return diagram;
    }
}
