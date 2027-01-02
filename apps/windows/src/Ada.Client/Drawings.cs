using System.Text.Json.Serialization;

namespace Ada.Client;

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
public sealed record ShapeMark(string Kind,string Color,int X,int Y,int X2,int Y2,string Text)
{
    public bool Valid=>Kind is "line" or "circle" or "box" or "label" &&
        Color is "violet" or "lilac" or "gold" or "mint" or "ink" &&
        X is >=0 and <=100 && Y is >=0 and <=100 && X2 is >=0 and <=100 && Y2 is >=0 and <=100 &&
        Text is { Length: <=24 } && Illustration.Plain(Text) && (Kind!="label" || !string.IsNullOrWhiteSpace(Text));
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
public sealed record Illustration(string Label,ShapeMark[] Shapes)
{
    internal static bool Plain(string text)=>text.All(c=>char.IsLetterOrDigit(c) || " .,+()!?-".Contains(c));
    public bool Valid=>Label is { Length: >=2 and <=80 } && Plain(Label) &&
        Shapes is { Length: >0 and <=24 } && Shapes.All(v=>v!=null && v.Valid);
}

[JsonUnmappedMemberHandling(JsonUnmappedMemberHandling.Disallow)]
public sealed record ExampleGraph(int Version,Guid Target,string Kind,Guid Stamp,bool Saved,string Function,int Level,
    string Unit,string Alternative, Illustration? Picture=null)
{
    public bool Valid=>(Picture==null || Picture.Valid) && Version==1 && Kind is "note" or "answer" or "piece" && Stamp!=Guid.Empty && Target!=Guid.Empty &&
        Function is "line" or "step" or "sine" or "delay" or "growth" or "decay" or "sum" &&
        Level is >=0 and <=1000 && Unit==(Function=="delay"?"ms":"‰") &&
        Alternative is {Length:>10 and <=150} && Alternative.StartsWith("Example · ",StringComparison.Ordinal) &&
        !Alternative.Any(v=>char.IsControl(v) || v is '<' or '>' or ':' or '/' or '\\' || char.GetUnicodeCategory(v)==System.Globalization.UnicodeCategory.Format);
}

public sealed partial class AdaApi
{
    public async Task<Illustration> IllustrateAsync(FeatureState state,Guid scope,ExampleGraph source,CancellationToken ct)
    {
        Check(state.ScopeId==scope && source.Valid);
        var body=new {OperationId=Guid.NewGuid(),ExpectedRevision=state.Revision,state.Epoch,source.Kind,
            source.Target,Action="preview",source.Stamp};
        var picture=await session.SendAsync<Illustration>(HttpMethod.Post,$"v1/scopes/{scope:D}/illustrate",body,ct,TimeSpan.FromSeconds(50));
        Check(picture.Valid);
        return picture;
    }

    public async Task<ExampleGraph> DrawingAsync(FeatureState state,Guid scope,string kind,Guid target,CancellationToken ct,
        string action="preview",Guid? stamp=null,string function="delay",int level=0,Illustration? picture=null)
    {
        Check(state.ScopeId==scope);
        var body=new {OperationId=Guid.NewGuid(),ExpectedRevision=state.Revision,state.Epoch,Kind=kind,Target=target,
            Action=action,Stamp=stamp,Function=function,Level=level,Picture=picture};
        var diagram=await session.SendAsync<ExampleGraph>(HttpMethod.Post,$"v1/scopes/{scope:D}/drawings",body,ct).ConfigureAwait(false);
        Check(diagram.Valid && diagram.Kind==kind && diagram.Target==target);
        return diagram;
    }
}
