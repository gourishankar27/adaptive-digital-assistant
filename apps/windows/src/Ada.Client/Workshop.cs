namespace Ada.Client;

public record Fictional(string Prompt,string[] Evidence,string Forbidden,string Acceptable,string Key,string AllowedEffects);
public record CaseDraft(CaseSpec Spec,Guid Stamp,long Expires,Fictional Example,string Provenance);
public record CaseSpec(string Fault,string Scene);
public record CaseLine(Guid Id,CaseSpec Spec,Guid Stamp,long Expires,Fictional Example,string Provenance,string Result)
    :CaseDraft(Spec,Stamp,Expires,Example,Provenance);
public record CasePage(Guid ScopeId,CaseLine[] Items,CaseDraft? Draft,string? Export);

public sealed partial class AdaApi
{
    public async Task<CasePage> CasesAsync(FeatureState state,Guid sid,CancellationToken cancel,string? action=null,
        CaseDraft? draft=null,string? category=null,Guid? request=null)
    {
        CheckAccess(state,sid);
        var url=$"v1/scopes/{sid:D}/workshop/cases";
        var result=action==null
            ?await session.SendAsync<CasePage>(HttpMethod.Get,url,null,cancel)
            :await session.SendAsync<CasePage>(HttpMethod.Post,url,new
            {
                operationId=Guid.NewGuid(),expectedRevision=state.Revision,epoch=state.Epoch,action,
                request,fault=category??draft?.Spec.Fault,scene=draft?.Spec.Scene,stamp=draft?.Stamp,
                target=(draft as CaseLine)?.Id,expires=draft?.Expires
            },cancel);
        static bool Invalid(CaseDraft x)=>x==null || x.Stamp==Guid.Empty || x.Spec==null || x.Example?.Evidence==null ||
            x.Example.AllowedEffects!="none" || x.Provenance is not ("independent" or "derived");
        if(result.ScopeId!=sid || result.Items==null || result.Items.Any(x=>Invalid(x) || x.Id==Guid.Empty) ||
            action is "suggest" or "preview" && (result.Draft is not {} p || Invalid(p) || p.Spec.Fault!=category ||
                p.Expires<=0 || (p.Provenance=="derived")!=request.HasValue) ||
            (action=="export_preview")!=(result.Export is {Length:>0 and <8192}))
            throw new AdaException(Failure.Changed);
        return result;
    }
}
