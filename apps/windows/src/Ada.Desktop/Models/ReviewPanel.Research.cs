using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Research(ReviewSession c)
    {
        if(!c.Api.CanResearch || app.Chat.Selected is not {} chat || chat.ScopeId!=c.Scope)
        {
            Show(c,"Public research",!c.Api.CanResearch?"The server has no isolated research service. Your files remain available.":
                "Open a regular conversation in this space, then return here.",[]);
            return;
        }
        var runs=await c.Api.ResearchHistoryAsync(c.Scope,chat.Id,c.Stop);
        var items=new List<PanelItem>{new("New review","Your question stays with this conversation. Only approved public terms or a URL leave ADA.",
            Button(c,"Choose public terms",()=>
            {
                var question=Input.Trim();
                if(question.Length is <1 or >2000){app.Notice="Enter a question up to 2,000 characters.";return Task.CompletedTask;}
                return Terms(c,chat.Id,question);
            }))};
        items.AddRange(runs.Select(run=>new PanelItem(run.Question,run.State,Button(c,"Inspect run",()=>Display(c,run)))));
        Show(c,"Public research",chat.Title+" · "+SpaceName(c),items,"Question for this conversation");
    }

    private Task Terms(ReviewSession c,Guid chat,string question,ResearchRun? run=null)
    {
        var id=Guid.NewGuid();
        async Task Review(string kind)
        {
            string target=Input.Trim();
            if(target.Length is <1 or >2048){app.Notice="Enter the exact public terms or supported address.";return;}
            object body=run==null?new{id,kind,target,question}:new{id,kind,target};
            await Display(c,await c.Api.ResearchAsync(c.State,c.Scope,chat,run?.Id??id,run==null?"create":"calls",body,c.Stop));
        }
        Show(c,"Choose terms",question,[new("No network request yet","The preview will show the exact request. Do not include private information.",
            Button(c,"Preview search",()=>Review("search")),Button(c,"Preview page",()=>Review("fetch")))],"Public terms or allowed HTTPS page");
        return Task.CompletedTask;
    }

    private Task Display(ReviewSession c,ResearchRun r)
    {
        var items=new List<PanelItem>();
        var approvalId=Guid.NewGuid();
        async Task Next(string action,object? body=null)
        {
            try{await Display(c,await c.Api.ResearchAsync(c.State,c.Scope,r.ConversationId,r.Id,action,body,c.Stop));}
            catch(AdaException e) when(e.Failure is Failure.Uncertain or Failure.Server)
            {
                Show(c,"Result uncertain","Check the server record. ADA will not repeat an uncertain request.",[
                    new("Public review",r.Question,Button(c,"Check record",()=>Next("refresh")))]);
            }
        }
        if(r.State=="pending_approval" && r.Calls.LastOrDefault()?.Preview is {} preview)
        {
            var deadline=DateTimeOffset.FromUnixTimeMilliseconds(preview.ExpiresAt);
            var details=preview.Method+" "+preview.Url+"\n"+preview.Disclosure+"\n"+
                string.Join("\n",preview.Headers.Select(p=>p.Key+" = "+p.Value))+
                $"\nExpires {deadline.LocalDateTime:T} · {preview.MaxBytes:N0} bytes · {preview.DeadlineSeconds}s · no automatic redirects";
            items.Add(new(preview.Recipient,details,Button(c,"Decline",()=>Next("cancel")),
                Button(c,"Approve this request",async ()=>{
                    if(deadline<=DateTimeOffset.UtcNow){await Next("refresh");return;}
                    await Next("approve",new{id=approvalId,callId=preview.Id,preview.PreviewHash});
                })));
        }
        if(r.Response!=null)items.Add(new("Generated answer",r.Response+(r.CitationWarnings.Length>0?"\nSome references could not be verified.":"")));
        foreach(var citation in r.Citations)
            items.Add(new(citation.Label+" · "+citation.FinalUrl,citation.Evidence.Quote,
                Button(c,"View saved source",async ()=>{
                    var source=await c.Api.ResearchSourceAsync(r,citation,c.Stop);
                    Show(c,"Saved source",citation.FinalUrl,[new("Untrusted text",source.Text,Button(c,"Return to run",()=>Display(c,r)))]);
                })));
        foreach(var call in r.Calls)
        {
            if(call.Receipt is not {} receipt)continue;
            items.Add(new(call.Preview.Url,receipt.State+(receipt.RedirectUrl!=null?" · redirect not followed · "+receipt.RedirectUrl:"")));
            foreach(var h in receipt.Snippets)items.Add(new(h.Title,h.Url+"\nUntrusted search snippet · "+h.Snippet));
        }
        var actions=new List<PanelButton>{Button(c,"Refresh run",()=>Next("refresh")),Button(c,"Research history",()=>Research(c))};
        if(r.State is "ready" or "partial" or "blocked")
        {
            if(r.Citations.Length>0)actions.Add(Button(c,"Answer from sources",()=>Next("answer")));
            if(r.RemainingCalls>0)actions.Add(Button(c,"Review another lookup",()=>Terms(c,r.ConversationId,r.Question,r)));
            actions.Add(Button(c,"Cancel research",()=>Next("cancel")));
        }
        if(r.State=="completed")
        {
            actions.Add(Button(c,"Review note",()=>
            {
                var up=Guid.NewGuid();
                var source=Guid.NewGuid();
                Show(c,"Save research note",SpaceName(c)+" · Save question, generated answer and cited quotes as untrusted imported text.",
                    [new(r.Question,r.Response??"",Button(c,"Save note",async ()=>{
                        var saved=await c.Api.SaveResearchAsync(c.State,r,source,up,c.Stop);
                        await Versions(c,saved.SourceId);
                    }),Button(c,"Back",()=>Display(c,r))),..r.Citations.Select(v=>new PanelItem(v.FinalUrl,v.Evidence.Quote))]);
                return Task.CompletedTask;
            }));
        }
        items.Add(new(r.State.Replace('_',' '),"A result cannot authorize another lookup.",actions.ToArray()));
        Show(c,"Research record",r.Question+" · "+r.State.Replace('_',' '),items);
        return Task.CompletedTask;
    }
}
