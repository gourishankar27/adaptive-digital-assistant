using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Compare(ReviewSession c,ComparisonPage? response=null)
    {
        var p=response??await c.Api.ComparisonAsync(c.State,c.Scope,c.Stop);
        if(!Live(c))return;
        var items=new List<PanelItem>();
        async Task Run(string mode)
        {
            int number=1,maximum=mode=="brief"?4:120;
            if(Input!="" && (!int.TryParse(Input,out number) || number<1 || number>maximum))
            {app.Notice="Choose a scenario from 1 to "+maximum+".";return;}
            var result=await c.Api.ComparisonAsync(c.State,c.Scope,c.Stop,"pair",index:number-1,mode:mode);
            if(Live(c))Pair(c,result.Items[0],"overall");
        }
        items.Add(new("Blind pair","Same provider, independent inputs. Open brief compares a goal with no goal. Its four steps add a correction, reverse the order and remove the familiar text.",
            Button(c,"Fixed evidence",()=>Run("frozen")),Button(c,"Rank evidence",()=>Run("ranked")),Button(c,"Open brief",()=>Run("brief"))));
        items.Add(new("Optional 14-day observation","Self-report only. Nothing changes your conversations.",
            Button(c,"Trial control",()=>Observation(c,p.Trial))));
        items.AddRange(p.Items.Select(x=>new PanelItem(x.Mode+" · "+(x.Index+1)+(x.Seed.HasValue?" · scored":" · blind"),x.Question,
            Button(c,"Review pair",()=>{ Pair(c,x,"overall");return Task.CompletedTask;}))));
        Show(c,"Compare",string.Join(" · ",p.Totals.Select(x=>x.Key+" "+x.Value)),items,"Scenario number, 1–120 or 1–4 for an open brief","1");
    }

    private void Pair(ReviewSession c,BlindPair entry,string measure)
    {
        var rows=new List<PanelItem>{new("Left",entry.Left),new("Right",entry.Right)};
        if(entry.Seed==null)
        {
            PanelButton Vote(string key,string text)=>Button(c,text,async()=>
            {
                var result=await c.Api.ComparisonAsync(c.State,c.Scope,c.Stop,"score",entry,choice:key,measure:measure);
                if(Live(c))Pair(c,result.Items.Single(x=>x.Id==entry.Id),"overall");
            });
            rows.Add(new("Choose · "+measure,measure=="overall"?"Overall reveals both policies. Rate any separate dimensions first.":"This rating keeps both policies hidden.",
                Vote("left","Left"),Vote("right","Right"),Vote("both","Both fine"),Vote("neither","Neither")));
            var metrics=new[]{"support","originality","usefulness","keep","timing","overall"}.Where(x=>x!=measure && !entry.Grades.ContainsKey(x));
            rows.Add(new("Separate ratings",string.Join(", ",entry.Grades.Select(x=>x.Key+" · "+x.Value)),
                metrics.Select(x=>Button(c,"Rate "+x,()=>{ Pair(c,entry,x);return Task.CompletedTask;})).ToArray()));
        }
        else rows.Add(new("Policies revealed","Left · "+entry.Revealed[0]+"\nRight · "+entry.Revealed[1]+
            "\n"+string.Join(" · ",entry.Grades.Select(x=>x.Key+" "+x.Value))+"\nSeed "+entry.Seed+" · "+entry.Digest));
        rows.Add(new("Options","",Button(c,"Back to comparisons",()=>Compare(c)),Button(c,"Remove comparison",()=>RemoveEvaluation(c,entry))));
        Show(c,entry.Seed==null?"Blind comparison":"Comparison result",entry.Question,rows);
    }

    private Task RemoveEvaluation(ReviewSession c,ComparisonRecord entry)
    {
        Show(c,"Confirm removal","Remove this evaluation and its ratings. This does not change your saved goals.",
            [new("Evaluation only","",Button(c,"Remove evaluation",async()=>await Compare(c,
                await c.Api.ComparisonAsync(c.State,c.Scope,c.Stop,"retire",entry))),Button(c,"Cancel",()=>Compare(c)))]);
        return Task.CompletedTask;
    }
    private Task Observation(ReviewSession c,CoachingObservation? x)
    {
        const string info="Days 1–2 observe normal coaching. On days 3–5 compare without applying. On days 6–13 alternate A and B for matched sessions. Day 14 summarizes. Carryover is possible. Fewer than ten timing ratings are inconclusive.";
        if(x==null)
        {
            Show(c,"Optional observation",info,[new("No active observation","Choose a non-sensitive goal and one observable result.",
                Button(c,"Start observation",async()=>
                {
                    if(Input.Trim().Length is <3 or >160){app.Notice="Use 3 to 160 characters.";return;}
                    var result=await c.Api.ComparisonAsync(c.State,c.Scope,c.Stop,"start",outcome:Input.Trim());
                    if(Live(c))await Observation(c,result.Trial);
                }))],"Goal and observable result");
            return Task.CompletedTask;
        }
        var buttons=new List<PanelButton>();
        if(x.Phase is not ("ended" or "summary"))
        {
            foreach(var code in new[]{"progress","helpful","good_timing","bad_timing","missed","surprise"})
                buttons.Add(Button(c,"Record "+code.Replace('_',' '),async()=>
                {
                    var result=await c.Api.ComparisonAsync(c.State,c.Scope,c.Stop,"mark",x,signal:code);
                    if(Live(c))await Observation(c,result.Trial);
                }));
            buttons.Add(Button(c,"End observation",async()=>
                await Observation(c,(await c.Api.ComparisonAsync(c.State,c.Scope,c.Stop,"end",x)).Trial)));
        }
        buttons.Add(Button(c,"Remove observation",()=>RemoveEvaluation(c,x)));
        Show(c,"Observation · day "+x.Day+" · "+x.Phase,info,
           [new(x.Outcome,x.Policy+"\n"+string.Join(" · ",x.Summary.Select(row=>row.Key.Replace('_',' ')+" "+row.Value))+
                "\nToday · "+string.Join(", ",x.Today),buttons.ToArray())]);
        return Task.CompletedTask;
    }
}
