using System.IO;
using Ada.Client;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private RoutineRun? running;
    public string CloseText=>running!=null?"Stop routine":"Close";
    private Vault<RoutineBook> Routines(Guid sid)=>app.Store<RoutineBook>("routines-v1",sid);
    private RoutineBook ReadRoutines(Guid sid)=>(Routines(sid).Load()??RoutineBook.Empty).Reviewed();
    internal void RegisterRoutines()=>app.Actions.Register("routines",MatchRoutine,
        (sid,intent)=>Start("routines",sid,c=>RoutineHome(c,intent.Text)));

    private LocalIntent? MatchRoutine(string text)
    {
        if(app.Mind.State?.ScopeId is not Guid sid || !Routine.Trigger(text))return null;
        try
        {
            var book=ReadRoutines(sid);
            var matches=book.Entries.Where(x=>x.Acceptable(book.Entries) && x.Keys.Contains(MusicQuery.Fold(text))).ToArray();
            return matches is [var only]?new("routines","review",only.Id.ToString("D")):null;
        }
        catch(Exception error) when(error is not OutOfMemoryException)
        {
            // Do not send a possible local trigger to chat if the stored vocabulary is unreadable.
            return new("routines","repair");
        }
    }

    private Task RoutineHome(ReviewSession c,string? choose=null)
    {
        RoutineBook book;
        try {book=ReadRoutines(c.Scope);}
        catch(Exception e) when(e is not OutOfMemoryException)
        {
            Show(c,"Routine storage unreadable","No steps can run. Recover the profile or explicitly reset this local store.",
                [new("Protected routines and receipts","Unknown versions stay disabled.",Button(c,"Review reset",()=>
                {
                    Show(c,"Reset routine storage?","Deletes all local routines and their receipts for this space.",
                        [new("Cannot be undone","",Button(c,"Erase routine storage",async ()=>
                        {
                            if(!await CurrentGrant(c,"routines"))return;
                            Routines(c.Scope).Clear();
                            await RoutineHome(c);
                        }))]);
                    return Task.CompletedTask;
                }))]);
            return Task.CompletedTask;
        }
        if(choose!=null && book.Entries.SingleOrDefault(x=>x.Id.ToString("D")==choose) is {} picked)
            return RoutinePage(c,picked);
        var rows=new List<PanelItem>();
        if(book.Entries.Length<50)rows.Add(new("Create a routine","Use a distinct name that can also be a phrase in ordinary Chat.",
            Button(c,"Start a draft",()=>
            {
                if(!Routine.Trigger(Input.Trim()))return RoutineHome(c);
                return BuildRoutine(c,new(Guid.NewGuid(),1,Input.Trim(),[],[]));
            })));
        rows.AddRange(book.Entries.Select(x=>new PanelItem(x.Name,x.Acceptable(book.Entries)?$"{x.Steps.Length} steps":"Disabled · check version and triggers",
            Button(c,"Review routine",()=>RoutinePage(c,x)))));
        foreach(var log in book.Logs.Take(8))
            rows.Add(new(log.Frozen.Name+" · "+log.Started.ToLocalTime().ToString("g"),Outcome(log),Button(c,"Open receipt",()=>Receipt(c,log))));
        Show(c,"Routines","Up to 50 on this PC. Every run starts from a review. Stored securely in this profile.",rows,
            book.Entries.Length<50?"Routine name":"");
        return Task.CompletedTask;
    }
    private static string Outcome(RoutineRun run)=>run.Cursor<0?"Completed":$"{run.Cursor} completed · step {run.Cursor+1} {run.Results[run.Cursor].State}";
    private Task Receipt(ReviewSession c,RoutineRun run)
    {
        Show(c,"Routine receipt",run.Frozen.Name+" · "+Outcome(run)+" · No step will repeat automatically.",
            run.Results.Select((r,i)=>new PanelItem($"{i+1} · {r.State}",run.Frozen.Steps[i].Caption))
                .Append(new("Review before a new run","Unknown means the action might have happened.",Button(c,"All routines",()=>RoutineHome(c)))));
        return Task.CompletedTask;
    }

    private Task RoutinePage(ReviewSession c,Routine item)
    {
        var book=ReadRoutines(c.Scope);
        var buttons=new List<PanelButton>();
        if(item.Acceptable(book.Entries))
        {
            buttons.Add(Button(c,"Try it",()=>BeginRoutine(c,item)));
            buttons.Add(Button(c,"Edit steps",()=>BuildRoutine(c,item)));
        }
        buttons.Add(Button(c,"Delete routine",()=>
        {
            Show(c,"Delete this routine?",item.Name,[new("Remove all its local receipts","External actions are unaffected.",
                Button(c,"Delete routine and receipts",async ()=>
                {
                    if(!await CurrentGrant(c,"routines"))return;
                    var current=ReadRoutines(c.Scope);
                    if(!current.Entries.Any(item.Same)){Result(c,"Routine changed.");return;}
                    Routines(c.Scope).Save(current.Remove(item.Id));
                    await RoutineHome(c);
                }))]);
            return Task.CompletedTask;
        }));
        List<PanelItem> rows=[new(item.Name,string.Join(" · ",item.Phrases),buttons.ToArray())];
        rows.AddRange(item.Steps.Select((step,index)=>new PanelItem($"Step {index+1}",step.Caption)));
        rows.AddRange(book.Logs.Where(x=>x.Frozen.Id==item.Id).Select(r=>new PanelItem(r.Started.ToLocalTime().ToString("g"),
            Outcome(r),Button(c,"Inspect receipt",()=>Receipt(c,r)))));
        Show(c,"Review routine","Try it reviews each action. Stopping preserves what already happened.",rows);
        return Task.CompletedTask;
    }

    private Task BuildRoutine(ReviewSession c,Routine draft,int replace=-1,string warning="")
    {
        var rows=new List<PanelItem>();
        var editing=replace>=0;
        var canAdd=editing || draft.Steps.Length<20;
        Task Insert(RoutineStep step)
        {
            if(!step.Valid)return BuildRoutine(c,draft,replace,"Unsupported value. Check the step type and range.");
            if(!editing)return BuildRoutine(c,draft with{Steps=[..draft.Steps,step]});
            var steps=draft.Steps.ToArray();
            steps[replace]=step;
            Show(c,"Review replacement","Only this step changes.",[
                new("Before",draft.Steps[replace].Caption),new("After",step.Caption,Button(c,"Use replacement",()=>BuildRoutine(c,draft with{Steps=steps}))),
                new("Keep original","",Button(c,"Keep previous step",()=>BuildRoutine(c,draft)))]);
            return Task.CompletedTask;
        }
        if(!editing)
        {
            rows.Add(new(draft.Name,"Also respond to "+(draft.Phrases.Length==0?"the routine name":string.Join(" · ",draft.Phrases)),
                Button(c,"Add phrase",()=>
                {
                    var value=Input.Trim();
                    if(draft.Phrases.Length>=8 || !Routine.Trigger(value) || draft.Keys.Contains(MusicQuery.Fold(value)))
                        return BuildRoutine(c,draft,-1,"Use a distinct phrase, up to eight.");
                    return BuildRoutine(c,draft with{Phrases=[..draft.Phrases,value]});
                }),Button(c,"Clear phrases",()=>BuildRoutine(c,draft with{Phrases=[]}))));
            if(draft.Steps.Length==0)rows.Add(new("Draft from a sentence","Send only this sentence to the configured model. Leave out addresses, names of apps and credentials.",
                Button(c,"Suggest steps",async ()=>
                {
                    var sentence=Input.Trim();
                    if(!RoutineStep.Text(sentence)){await BuildRoutine(c,draft,-1,"Use a short sentence without credentials.");return;}
                    var proposal=await c.Api.RoutineDraftAsync(c.Scope,c.State,sentence,c.Stop);
                    var steps=proposal.Select(x=>new RoutineStep(x.Kind,x.Value)).ToArray();
                    if(!Live(c))return;
                    if(steps.Any(x=>!x.Valid && !(x.Kind is "app" or "web" && x.Value=="")))
                    {await BuildRoutine(c,draft,-1,"Unsupported suggestion. Add steps manually.");return;}
                    await BuildRoutine(c,draft with{Steps=steps},-1,"Review model suggestions. Replace each blank target before saving.");
                })));
        }
        if(canAdd)
        {
            rows.Add(new(editing?"Replace step "+(replace+1):"Add a step","Enter seconds (1–600), a question, spoken text or a time, date, mode or focus command.",
                Button(c,"Wait seconds",()=>Insert(new("wait",Input.Trim()))),
                Button(c,"Ask ADA",()=>Insert(new("question",Input.Trim()))),
                Button(c,"Speak text",()=>Insert(new("speech",Input.Trim()))),
                Button(c,"Use command",()=>Insert(new("command",Input.Trim()))),
                Button(c,"Show memory list",()=>Insert(new("memory","")))));
            rows.Add(new("Exact destinations","Choose a currently enrolled target or enter a plain HTTPS address with no credentials or query.",
                Button(c,"Use HTTPS address",()=>Insert(new("web",Input.Trim()))),
                Button(c,"Choose enrolled app",async ()=>
                {
                    var grant=await c.Api.EnrolledAsync(c.Scope,c.Stop);
                    var options=new List<PanelItem>();
                    if(grant is {Online:true,GrantId:Guid id})
                        foreach(var key in grant.Actions.Where(x=>x=="calculator" || x=="workspace" && grant.PrivateDisplay))
                            options.Add(new(key,"Recheck this enrollment before every step.",
                                Button(c,key=="calculator"?"Choose Calculator":"Choose workspace",()=>Insert(new("app",key,id)))));
                    options.Add(new("Return","",Button(c,"Back to draft",()=>BuildRoutine(c,draft,replace))));
                    Show(c,"Choose an app",options.Count==1?"No eligible helper is online. Enroll it separately.":"Only currently granted actions.",options);
                })));
        }
        if(!editing)
        {
            for(int i=0;i<draft.Steps.Length;i++)
            {
                int at=i;
                rows.Add(new($"Step {i+1}",draft.Steps[i].Caption,
                    Button(c,"Replace step",()=>BuildRoutine(c,draft,at)),
                    Button(c,"Remove step",()=>BuildRoutine(c,draft with{Steps=draft.Steps.Where((_,index)=>index!=at).ToArray()}))));
            }
            rows.Add(new("Confirm the list","Save in this local profile. No steps will run.",Button(c,"Save routine",async ()=>
            {
                if(!await CurrentGrant(c,"routines"))return;
                var book=ReadRoutines(c.Scope);
                if(!draft.Acceptable(book.Entries))
                {await BuildRoutine(c,draft,-1,"Check for duplicate phrases, missing targets or an empty list.");return;}
                if(!await AppsCurrent(c,draft)){await BuildRoutine(c,draft,-1,"Replace stale app choices.");return;}
                if(!Live(c))return;
                Routines(c.Scope).Save(book.Put(draft));
                await RoutinePage(c,draft);
            })));
        }
        else rows.Add(new("Cancel replacement","",Button(c,"Return to draft",()=>BuildRoutine(c,draft))));
        Show(c,"Routine draft",warning!=""?warning:"Up to 20 steps. Review before saving. No script, file handler or arbitrary executable.",
            rows,"Phrase, sentence or step value");
        return Task.CompletedTask;
    }

    private static async Task<bool> AppsCurrent(ReviewSession c,Routine draft)
    {
        var steps=draft.Steps.Where(x=>x.Kind=="app").ToArray();
        if(steps.Length==0)return true;
        var grant=await c.Api.EnrolledAsync(c.Scope,c.Stop);
        return grant.Online && steps.All(s=>s.Available(grant.GrantId,grant.Actions) &&
            (s.Value!="workspace" || grant.PrivateDisplay));
    }
}
