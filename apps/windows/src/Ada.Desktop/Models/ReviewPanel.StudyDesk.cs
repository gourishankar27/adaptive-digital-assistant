using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private static string PlanName(ReadingPlan p)=>p.Topic??"ADA chooses the subject";
    private async Task StudyDesk(ReviewSession c,StudyPlans? response=null)
    {
        var data=response??await c.Api.StudyPlansAsync(c.State,c.Scope,c.Stop);
        var rows=data.Items.Select(p=>new PanelItem(PlanName(p),
            $"{p.Versions.Length} approved · {p.Stage} · {(p.Paused?"paused":p.Ready?"ready":"waiting")} · {p.Affected} notes",
            Button(c,"Open plan",()=>PlanView(c,p)))).ToList();
        rows.Add(new("Approved reading only","Two directed plans and one independent plan per space. Your own study grades remain separate.",
            data.Items.Length<3?[Button(c,"Choose documents",()=>ChooseStudy(c))]:[]));
        Show(c,"Study desk",data.Background?"Overnight work is permitted within the shared budget. Check Today for availability.":
            "Use Run next step. Automatic progress requires a separate background grant.",rows);
        Watch(c,async ()=>(await c.Api.StudyPlansAsync(c.State,c.Scope,c.Stop)).Items.Select(x=>(x.Stamp,x.Stage))
            .SequenceEqual(data.Items.Select(x=>(x.Stamp,x.Stage))));
    }
    private async Task ChooseStudy(ReviewSession c,ReadingPlan? prior=null)
    {
        var docs=(await c.Api.DocumentsAsync(c.Scope,c.Stop)).GroupBy(x=>x.SourceId)
            .Select(x=>x.MaxBy(y=>y.Version)!).Where(x=>x.State=="ready").ToArray();
        var selected=new HashSet<Guid>();
        void Pick(string value)
        {
            var rows=new List<PanelItem>{new("Approved documents · "+selected.Count,
                "Choose current versions. Changes reset reading progress. Only the versions you select may be used in future steps.",
                selected.Count>0?[Button(c,"Review collection",()=>
                {
                    var topic=string.IsNullOrWhiteSpace(Input)?null:Input.Trim();
                    if(topic?.Length>96){app.Notice="Keep the topic under 97 characters.";return Task.CompletedTask;}
                    var ordered=docs.Where(d=>selected.Contains(d.SourceVersionId)).ToArray();
                    Show(c,"Approve reading",topic??"ADA chooses what to learn within this collection.",
                        ordered.Select(d=>new PanelItem($"{d.Filename} · v{d.Version}",d.SourceVersionId.ToString()))
                        .Append(new("Separate learning","Saves checkpoints and source-linked notes. No online research or changes to your grades.",
                            Button(c,prior==null?"Start plan":"Replace collection",async ()=>
                            {
                                var result=await c.Api.StudyPlansAsync(c.State,c.Scope,c.Stop,prior==null?"create":"revise",prior,
                                    ordered.Select(d=>d.SourceVersionId).ToArray(),topic);
                                await StudyDesk(c,result);
                            }),Button(c,"Back to selection",()=>{Pick(topic??"");return Task.CompletedTask;}))));
                    return Task.CompletedTask;
                })]:[])};
            foreach(var doc in docs)
            {
                var id=doc.SourceVersionId;
                rows.Add(new($"{doc.Filename} · v{doc.Version}",$"{doc.ChunkCount} passages",
                    Button(c,selected.Contains(id)?"Exclude file":"Include file",()=>
                    {
                        if(!selected.Remove(id))selected.Add(id);
                        Pick(Input);
                        return Task.CompletedTask;
                    })));
            }
            Show(c,"Select reading",docs.Length==0?"Import a current file in Documents first.":"Only files in "+SpaceName(c)+".",rows,
                "Optional topic · leave blank for independent study",value);
        }
        Pick(prior?.Topic??"");
    }

    private Task PlanView(ReviewSession c,ReadingPlan p)
    {
        async Task Change(string action)
        {
            var data=await c.Api.StudyPlansAsync(c.State,c.Scope,c.Stop,action,p);
            if(action=="remove")await StudyDesk(c,data);
            else await PlanView(c,data.Items.Single(x=>x.Id==p.Id));
        }
        var actions=new List<PanelButton>();
        if(p.Ready)actions.Add(Button(c,"Run next step",()=>Change("advance")));
        actions.Add(Button(c,p.Paused?"Resume plan":"Pause plan",()=>Change(p.Paused?"resume":"pause")));
        actions.Add(Button(c,"Revise collection",()=>ChooseStudy(c,p)));
        if(p.ReviewDue)actions.Add(Button(c,"Keep this direction",()=>Change("direction")));
        actions.Add(Button(c,"Remove plan",()=>
        {
            Show(c,"Remove this plan?",PlanName(p),[new("Remove progress, "+p.Affected+" study notes and their dependent interpretations",
                "Original documents and your personal practice remain. This cannot be undone.",
                Button(c,"Confirm plan removal",()=>Change("remove")))]);
            return Task.CompletedTask;
        }));
        actions.Add(Button(c,"All plans",()=>StudyDesk(c)));
        var desc=p.Stage switch{
            "stale"=>"A source is no longer current. Review and approve a collection again.",
            "invalid"=>"Too little distinct text for an independent assessment. Revise the collection.",
            "finished"=>"Completed all approved passages.",
            _=>p.Paused?"Paused":p.Ready?"Ready":"Next review "+Date(p.Due)};
        var rows=new List<PanelItem>{new(PlanName(p),desc+(p.Slower?" · slower review after two unsuccessful checks":"")+
            (p.ReviewDue?" · weekly direction check available":""),actions.ToArray())};
        if(p.Question!="")rows.Add(new(p.Method+" · "+p.Question,"Prediction · "+p.Prediction));
        rows.AddRange(p.Filenames.Select((name,i)=>new PanelItem(name,$"{p.Cursors[i]-1} passages completed · {p.Versions[i]}")));
        foreach(var n in p.Notes)
        {
            var controls=new List<PanelButton>{Button(c,"Verify passage",async ()=>
            {
                var file=(await c.Api.DocumentsAsync(c.Scope,c.Stop)).SingleOrDefault(x=>x.SourceVersionId==n.Version);
                if(file==null)throw new AdaException(Failure.Changed);
                var source=(await c.Api.PassagesAsync(file,n.Ordinal-1,c.Stop)).FirstOrDefault(x=>x.Ordinal==n.Ordinal);
                if(source==null||!source.Quote.Contains(n.Quote,StringComparison.Ordinal))throw new AdaException(Failure.Changed);
                Show(c,"Verified passage",file.Filename+" · "+Locator(source),[new("Source",source.Quote,Button(c,"Return to study",()=>PlanView(c,p)))]);
            })};
            if(app.Mind.Enabled("drawings",c.Scope))controls.Add(Button(c,"Draw example",()=>DrawExample(c.Scope,"note",n.Id)));
            if(n.Argument && app.Mind.Enabled("opinions",c.Scope))controls.Add(Button(c,"Review this argument",()=>
                Start("opinions",c.Scope,next=>Consider(next,n.Id,"study"))));
                if(app.Mind.Enabled("notebook",c.Scope))controls.Add(Button(c,"Open in notebook",()=>
                Start("notebook",c.Scope,next=>FromNote(next,n))));
                if(app.Mind.Enabled("look_up",c.Scope))controls.Add(Button(c,"Check approved topics",()=>
                Start("look_up",c.Scope,next=>Lookup(next,n.Id))));
            rows.Add(new($"{n.Verdict} · {n.Question}",$"Prediction · {n.Prediction}\nSource {n.Kind} · {n.Quote}\n"+
                $"Passage {n.Ordinal} · characters {n.Start}–{n.End} · {n.Version}\nADA’s interpretation · {n.Inference}\nOpen · {n.Uncertainty}\n"+
                $"Recall {n.Recall}/{n.Tested} · source check {n.Score}/3"+(n.Corrects!=null?" · corrects an earlier error":""),controls.ToArray()));
        }
        Show(c,"Reading progress",p.Stage+" · most recent 32 notes",rows);
        Watch(c,async ()=>(await c.Api.StudyPlansAsync(c.State,c.Scope,c.Stop)).Items.Any(x=>x.Id==p.Id && x.Stamp==p.Stamp && x.Stage==p.Stage));
        return Task.CompletedTask;
    }
}
