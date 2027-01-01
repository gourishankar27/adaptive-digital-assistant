using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Lookup(ReviewSession c,Guid? note=null,string? subject=null)
    {
        if(app.Chat.Selected is not {} chat || chat.ScopeId!=c.Scope)
        {
            Show(c,"Study lookup","Open a normal conversation in this space first.",[new("Work offline","Compare a second observation under the same conditions.")]);
            return;
        }
        var page=await c.Api.LookupAsync(c.State,c.Scope,chat.Id,c.Stop);
        string host=page.Destination;
        string[] topics=page.Choices;
        string suggestion=subject==null?"":topics.Where(t=>subject.Contains(t,StringComparison.OrdinalIgnoreCase)).OrderBy(t=>t.Length).FirstOrDefault()??"";
        Task Reload()=>Lookup(c,note);
        async Task Record(LookupPage result)
        {
            if(result.Run is not {} run)throw new AdaException(Failure.Changed);
            var rows=new List<PanelItem>{new(host+" · "+run.Question,run.State+" · "+result.Remaining+" optional requests left today.",
                Button(c,"Inspect request",()=>Display(c,run)),Button(c,"New review",Reload))};
            foreach(var hit in run.Calls.SelectMany(v=>v.Receipt?.Snippets??[]))
                rows.Add(new("Untrusted search snippet · "+hit.Title,hit.Url+"\n"+hit.Snippet));
            if(rows.Count==1)rows.Add(new("Try this offline",result.Alternative));
            Show(c,"Lookup receipt","Snippets are leads. Each page needs a separate review. No automatic retry.",rows);
            await Task.CompletedTask;
        }
        async Task Send(string query,Guid? stamp)
        {
            if(app.Chat.Selected?.Id!=chat.Id){Clear();return;}
            try
            {
                await Record(await c.Api.LookupAsync(c.State,c.Scope,chat.Id,c.Stop,stamp.HasValue?"send":"study",
                    query,stamp,revision:page.RuleRevision,note:stamp.HasValue?null:note));
            }
            catch(AdaException error) when(error.Failure is Failure.Uncertain or Failure.Server)
            {
                Show(c,"Check the research record","The outcome is uncertain. No automatic retry.",[
                    new("Try this offline",page.Alternative,Button(c,"View research history",()=>Research(c)))]);
            }
        }
        void Compose(string seed)
        {
            async Task Prepare()
            {
                string terms=Input.Trim().ToLowerInvariant();
                if(!topics.Contains(terms))
                {
                    app.Notice="Select an exact public topic from the list. No request was sent.";
                    return;
                }
                var draft=(await c.Api.LookupAsync(c.State,c.Scope,chat.Id,c.Stop,"prepare",terms)).Preview??throw new AdaException(Failure.Changed);
                var r=draft.Request;
                async Task Decline(bool edit)
                {
                    var result=await c.Api.LookupAsync(c.State,c.Scope,chat.Id,c.Stop,"decline",stamp:draft.Stamp);
                    if(edit){Compose(draft.Query);return;}
                    Show(c,"No lookup sent",SpaceName(c),[new("Try this offline",result.Alternative,Button(c,"Start again",Reload))]);
                }
                Show(c,"Review lookup",host+" · "+draft.Query,[
                    new(r.Method+" "+r.Url,r.Disclosure+"\n"+string.Join("\n",r.Headers.Select(p=>p.Key+" = "+p.Value))+
                        $"\nExpires {WhenMeasured(r.ExpiresAt)} · {r.MaxBytes:N0} bytes · {r.DeadlineSeconds}s · no automatic redirects.",
                        Button(c,"Send",()=>Send(terms,draft.Stamp)),Button(c,"Edit",()=>Decline(true)),Button(c,"No",()=>Decline(false)))]);
            }
            var controls=new List<PanelButton>();
            if(page.Available && page.Remaining>0)controls.Add(Button(c,"Review lookup",Prepare));
            controls.Add(Button(c,"View research history",()=>Research(c)));
            var rows=new List<PanelItem>{new("One public topic",
                "Review a search for this exact topic. Your conversation and source material stay out of the request.",controls.ToArray())};
            if(page.Project)
            {
                var permissions=new List<PanelButton>();
                if(page.Available)permissions.Add(Button(c,"Set study permission",()=>GrantLookup(c,page,chat.Id,Reload)));
                if(page.Terms.Length>0)permissions.Add(Button(c,"Revoke study permission",async ()=>{
                    await c.Api.LookupAsync(c.State,c.Scope,chat.Id,c.Stop,"revoke",revision:page.RuleRevision);
                    await Reload();
                }));
                rows.Add(new("Project permission",page.Terms.Length==0?"Off. No automatic search.":string.Join(", ",page.Terms)+
                    $" · through {WhenMeasured(page.Until)} · up to {page.Budget} per local day. Revocation cannot undo a prior transmission.",permissions.ToArray()));
                if(note!=null && page.Available && page.Remaining>0)
                    foreach(string topic in page.Terms)
                        rows.Add(new(topic,"One approved study search on "+host,Button(c,"Use approved topic",()=>Send(topic,null))));
            }
            rows.Add(new("Try this offline",page.Alternative));
            rows.Add(new("Available public topics",string.Join("  ·  ",topics)));
            string status=page.Reason switch
            {
                "zone_required"=>"Confirm local time in Mind before sending.",
                "broker_unavailable"=>"The isolated web service or contact is unavailable.",
                _=>page.Remaining+" optional requests left today."
            };
            Show(c,"Study lookup",SpaceName(c)+" · "+host+" · "+status,rows,"Exact topic from the list",seed);
        }
        Compose(suggestion);
        Watch(c,async ()=>app.Chat.Selected?.Id==chat.Id &&
            (await c.Api.LookupAsync(c.State,c.Scope,chat.Id,c.Stop)).RuleRevision==page.RuleRevision);
    }

    private Task GrantLookup(ReviewSession c,LookupPage page,Guid chat,Func<Task> reload)
    {
        Show(c,"Choose public vocabulary",SpaceName(c)+" · "+page.Destination,[
            new("Up to eight exact topics",string.Join(" · ",page.Choices),Button(c,"Review topics",()=>
            {
                string[] list=Input.Split(',',StringSplitOptions.TrimEntries|StringSplitOptions.RemoveEmptyEntries).Select(x=>x.ToLowerInvariant()).Distinct().ToArray();
                if(list.Length is <1 or >8 || list.Except(page.Choices).Any()){app.Notice="Use one to eight listed topics, separated by commas.";return Task.CompletedTask;}
                Show(c,"Approve study topics",SpaceName(c)+" · "+page.Destination,[
                    new(string.Join(", ",list),"For seven days, selected study notes may use these exact searches without a second preview. "+
                        "No search runs in the background. The destination receives the query, network address and client identification. "+
                        "Revoking cannot undo prior transmissions. Budget is shared with other optional searches.",
                        Button(c,"Confirm study permission",async ()=>{
                            if(!int.TryParse(Input,out int n) || n is <1 or >10){app.Notice="Enter a daily budget from 1 to 10.";return;}
                            await c.Api.LookupAsync(c.State,c.Scope,chat,c.Stop,"authorize",revision:page.RuleRevision,terms:list,budget:n);
                            await reload();
                        }),Button(c,"Cancel permission",reload))],"Daily request budget · 1 to 10","2");
                return Task.CompletedTask;
            }))],"Comma-separated topics",string.Join(", ",page.Terms));
        return Task.CompletedTask;
    }
}
