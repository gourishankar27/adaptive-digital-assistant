namespace Ada.Client;

public record TrialDraft(Guid Claim, Guid Stamp, string Question, string Expected, string Quote);
public sealed record TrialRow(Guid Claim,Guid Stamp,string Question,string Expected,string Quote,
    Guid Id,string[] Nights,string[] Attempts,bool Regression): TrialDraft(Claim,Stamp,Question,Expected,Quote);
public sealed record TrialList(Guid ScopeId,int Day,TrialRow[] Items,TrialDraft? Draft);

public sealed partial class AdaApi
{
    public async Task<TrialList> TrialsAsync(FeatureState state,Guid sid,CancellationToken cancel,
        string? action=null,Guid? target=null,TrialDraft? draft=null,string question="",Guid? claim=null)
    {
        CheckAccess(state,sid);
        string path=$"v1/scopes/{sid:D}/memory/tests";
        var result=action is null
            ? await session.SendAsync<TrialList>(HttpMethod.Get,path+(claim.HasValue?$"?claim={claim:D}":""),null,cancel)
            : await session.SendAsync<TrialList>(HttpMethod.Post,path,new {action,target,stamp=draft?.Stamp,
                expected=action=="approve"?draft?.Expected:"",question,epoch=state.Epoch,expectedRevision=state.Revision,
                operationId=Guid.NewGuid()},cancel,TimeSpan.FromSeconds(65));
        static bool Invalid(TrialDraft r)=>r.Stamp==Guid.Empty || r.Claim==Guid.Empty ||
            string.IsNullOrWhiteSpace(r.Expected) || string.IsNullOrWhiteSpace(r.Quote) || string.IsNullOrWhiteSpace(r.Question);
        if(result.ScopeId!=sid || result.Day is <14 or >2932896 || result.Items==null || result.Items.Length>24 ||
            claim!=result.Draft?.Claim || result.Draft is {} proposed && Invalid(proposed) ||
            result.Items.Any(x=>x==null || Invalid(x) || x.Id==Guid.Empty || x.Nights?.Length!=14 ||
                x.Attempts==null || x.Attempts.Length>2 ||
                x.Nights.Concat(x.Attempts).Any(s=>s is not ("gap" or "pass" or "retrieval" or "selection" or "citation" or "answer"))))
            throw new AdaException(Failure.Changed);
        return result;
    }
}
