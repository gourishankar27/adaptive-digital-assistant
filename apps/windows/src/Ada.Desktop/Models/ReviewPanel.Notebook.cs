using Ada.Client;
using System.Globalization;
using System.Text.RegularExpressions;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private static string Verdict(ExperimentView x)=>x.Outcome switch
    {
        "conflict"=>"Conflicting results · keep both accounts",
        "one"=>"One interval fits all observations so far",
        "none"=>"None of these predictions fits",
        _=>"Insufficient evidence"
    };
    private static string WhenMeasured(long at)=>DateTimeOffset.FromUnixTimeMilliseconds(at).ToString("u",CultureInfo.InvariantCulture);
    private async Task Notebook(ReviewSession c,NotebookPage? snapshot=null)
    {
        var page=snapshot??await c.Api.NotebookAsync(c.State,c.Scope,c.Stop);
        var rows=new List<PanelItem>{new("Compare explanations",
            "ADA will lock a prediction before you report a measurement. You decide whether to perform any test.",
            Button(c,"Make predictions",async ()=>{
                var question=Input.Trim();
                if(question.Length is <5 or >200){app.Notice="Ask a question with 5–200 characters.";return;}
                var changed=await c.Api.NotebookAsync(c.State,c.Scope,c.Stop,"predict",question:question);
                await ExperimentPage(c,changed.Items.First(x=>x.Current && x.Question==question && !x.Study));
            }))};
        rows.AddRange(page.Items.Select(v=>new PanelItem(v.Question,$"v{v.Edition} · {WhenMeasured(v.PredictedAt)} · "+
            (v.Automatic?"independent study · ":v.Study?"from study · ":"")+(v.Current?"":"earlier conditions · ")+Verdict(v),
            Button(c,"Inspect predictions",()=>ExperimentPage(c,v)))));
        Show(c,"Notebook",SpaceName(c)+" · One independent report counts once. Simulations are kept separate.",rows,"What might explain this?");
        Watch(c,async ()=>(await c.Api.NotebookAsync(c.State,c.Scope,c.Stop)).Items.Select(x=>x.Stamp)
            .SequenceEqual(page.Items.Select(x=>x.Stamp)));
    }

    private Task FromNote(ReviewSession c,StudyEntry note)
    {
        Show(c,"Investigate a reading","The study note suggests a question. It cannot confirm a prediction.",[
            new(note.Question,note.Quote,Button(c,"Compare explanations",async ()=>{
                var page=await c.Api.NotebookAsync(c.State,c.Scope,c.Stop,"predict",note:note.Id);
                await ExperimentPage(c,page.Items.First(v=>v.Study && v.Question==note.Question && v.Current));
            }))]);
        return Task.CompletedTask;
    }

    private Task ExperimentPage(ReviewSession c,ExperimentView x)
    {
        Task Return()=>ExperimentPage(c,x);
        Task Update(NotebookPage p)=>ExperimentPage(c,p.Items.Single(t=>t.Id==x.Id));
        var actions=new List<PanelButton>{Button(c,"All questions",()=>Notebook(c))};
        if(app.Mind.Enabled("look_up",c.Scope))
            actions.Add(Button(c,"Review a public lookup",()=>Start("look_up",c.Scope,next=>Lookup(next,subject:x.Metric))));
        if(x.Current)
        {
            actions.Add(Button(c,"Record a result",()=>LogMeasurement(c,x)));
            actions.Add(Button(c,"Change conditions",()=>
            {
                Show(c,"New prediction",x.Question,[new("Previous conditions",x.Conditions,
                    Button(c,"Create new version",async ()=>{
                        string next=Input.Trim();
                        if(next.Length is <4 or >140 || next.Equals(x.Conditions,StringComparison.OrdinalIgnoreCase))
                        {app.Notice="Enter different conditions in 4–140 characters.";return;}
                        var result=await c.Api.NotebookAsync(c.State,c.Scope,c.Stop,"version",x,conditions:next);
                        await ExperimentPage(c,result.Items.First(v=>v.Current && v.Question==x.Question && v.Conditions==next));
                    }),Button(c,"Cancel changes",Return))],"Changed conditions for a new test");
                return Task.CompletedTask;
            }));
        }
        var rows=new List<PanelItem>{new(x.Question,$"v{x.Edition} · {WhenMeasured(x.PredictedAt)}\n{x.Conditions}\nStop rule · {x.Stop}",actions.ToArray())};
        foreach(var r in x.Rivals)
            rows.Add(new(r.Explanation,$"Predicts {x.Metric} from {r.Low} to {r.High} {x.Unit}. A measurement outside this interval counts against it.\n"+
                $"{r.Support} supporting · {r.Contrary} contrary"));
        rows.Add(new(Verdict(x),$"{x.Independent} independent observations. A match does not establish the cause."+
            (x.Obsolete?" Earlier conclusions affected by withdrawals are obsolete. Counts have been recomputed.":"")));
        foreach(var e in x.Entries.Reverse())
        {
            var buttons=new List<PanelButton>();
            if(!e.Withdrawn && x.Current)
            {
                buttons.Add(Button(c,"Link a copy",()=>
                {
                    async Task Link(string type)
                    {
                        string label=Input.Trim();
                        if(label.Length is 0 or >96){app.Notice="Name the copy in 1–96 characters.";return;}
                        await Update(await c.Api.NotebookAsync(c.State,c.Scope,c.Stop,"cite",x,parent:e.Id,kind:type,origin:label));
                    }
                    Show(c,"Shared source","A derivative inherits its original value and adds no vote.",[
                        new(e.Origin,e.Value+" "+e.Unit,Button(c,"Quotation",()=>Link("quotation")),Button(c,"Summary",()=>Link("summary")),
                            Button(c,"Reference",()=>Link("reference")),Button(c,"Cancel link",Return))],"Name of the copy");
                    return Task.CompletedTask;
                }));
                if(e.Root==e.Id)
                    buttons.Add(Button(c,"Withdraw source",()=>
                    {
                        Show(c,"Withdraw source?",e.Origin,[new("Reassess predictions",
                            $"Keep the record but exclude this source and {x.Entries.Count(v=>v.Root==e.Id)-1} linked copies. Record a correction as a new result.",
                            Button(c,"Confirm withdrawal",async ()=>await Update(await c.Api.NotebookAsync(c.State,c.Scope,c.Stop,"withdraw",x,parent:e.Id))),
                            Button(c,"Keep source",Return))]);
                        return Task.CompletedTask;
                    }));
                if(e.Kind=="observed" && app.Mind.Enabled("opinions",c.Scope))
                    buttons.Add(Button(c,"Review this argument",()=>Start("opinions",c.Scope,next=>Consider(next,e.Id,"notebook"))));
            }
            var root=x.Entries.First(v=>v.Id==e.Root);
            rows.Add(new((e.Withdrawn?"Withdrawn · ":"")+e.Origin,$"{e.Kind} · {e.Value} {e.Unit} · {WhenMeasured(e.At)}"+
                (e.Id==e.Root?"":" · derived from "+root.Origin),buttons.ToArray()));
        }
        if(x.Current)rows.Add(new("Remove investigation","Covers every version and linked result.",Button(c,"Review investigation removal",()=>
        {
            Show(c,"Remove investigation?",x.Question,[new($"{x.Related} version(s)","Permanently remove these predictions, measurements, copies and dependent interpretations.",
                Button(c,"Confirm investigation removal",async ()=>await Notebook(c,await c.Api.NotebookAsync(c.State,c.Scope,c.Stop,"remove",x))),
                Button(c,"Keep investigation",Return))]);
            return Task.CompletedTask;
        })));
        Show(c,"Locked predictions",Verdict(x),rows);
        Watch(c,async ()=>(await c.Api.NotebookAsync(c.State,c.Scope,c.Stop)).Items.Any(t=>t.Stamp==x.Stamp));
        return Task.CompletedTask;
    }

    private Task LogMeasurement(ReviewSession c,ExperimentView x)
    {
        Task Cancel()=>ExperimentPage(c,x);
        Task Next(string kind)
        {
            string[] pieces=Input.Trim().Split(' ',StringSplitOptions.RemoveEmptyEntries);
            if(pieces.Length!=2 || !Regex.IsMatch(pieces[0],@"^-?[0-9]{1,10}(\.[0-9]{1,9})?$"))
            {
                app.Notice="Use a number, a space and the measurement unit.";
                return Task.CompletedTask;
            }
            Show(c,"Name the source",x.Conditions,[new(kind=="observed"?"Direct observation":"Simulator only",
                $"{x.Metric} · {pieces[0]} {pieces[1]}. Use Link a copy for a quotation, summary or reference to a prior result.",
                Button(c,"Confirm result",async ()=>{
                    var origin=Input.Trim();
                    if(origin.Length is 0 or >96){app.Notice="Enter the source name in 1–96 characters.";return;}
                    var page=await c.Api.NotebookAsync(c.State,c.Scope,c.Stop,"observe",x,kind:kind,origin:origin,value:pieces[0],unit:pieces[1],conditions:x.Conditions);
                    await ExperimentPage(c,page.Items.Single(v=>v.Id==x.Id));
                }),Button(c,"Cancel result",Cancel))],"Unique report or run name");
            return Task.CompletedTask;
        }
        Show(c,"New measurement","If the conditions changed, create a new prediction first.",[new(x.Metric,x.Conditions,
            Button(c,"Observed",()=>Next("observed")),Button(c,"Simulated",()=>Next("simulator")),Button(c,"Cancel result",Cancel))],
            $"Value and unit · for example 20 {x.Unit}");
        return Task.CompletedTask;
    }
}
