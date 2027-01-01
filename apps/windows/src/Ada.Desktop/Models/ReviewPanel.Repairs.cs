using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Repairs(ReviewSession c,int offset=0, Guid? focus=null,RepairList? after=null)
    {
        var list=after??await c.Api.RepairsAsync(c.State,c.Scope,c.Stop,offset);
        if(!Live(c))return;
        while(focus.HasValue && list.Items.All(x=>x.Id!=focus) && list.Offset+25<list.Total && Live(c))
            list=await c.Api.RepairsAsync(c.State,c.Scope,c.Stop,list.Offset+25);
        List<PanelButton> controls=[Button(c,list.Cursor==null?"Check memories":"Check next 100",async()=>
        {
            var next=await c.Api.RepairsAsync(c.State,c.Scope,c.Stop,action:"scan",cursor:list.Cursor);
            if(Live(c))await Repairs(c,after:next);
        })];
        if(list.Offset>0)controls.Add(Button(c,"Previous findings",()=>Repairs(c,list.Offset-25)));
        if(list.Offset+25<list.Total)controls.Add(Button(c,"More findings",()=>Repairs(c,list.Offset+25)));
        List<PanelItem> items=[new($"{list.Checked} checked · {list.Total} to review","One batch checks up to 100 memories.",controls.ToArray())];
        foreach(var entry in list.Items.OrderByDescending(x=>x.Id==focus))
        {
            var detail=string.Join("\n\n",entry.Facts.Select((fact,i)=>$"{i+1}. {fact.Detail} · {Date(fact.Date)}\n{fact.Quote}"));
            var actions=new List<PanelButton>();
            foreach(var pair in entry.Facts.Select((fact,i)=>(fact,i)))
                if(pair.fact.CanHide)actions.Add(Button(c,$"Review hiding {pair.i+1}",()=>Repair(c,entry,pair.fact)));
            actions.Add(Button(c,"Dismiss finding",async ()=>
            {
                var page=await c.Api.RepairsAsync(c.State,c.Scope,c.Stop,action:"dismiss",finding:entry.Id);
                if(Live(c))await Repairs(c,after:page);
            }));
            items.Add(new(entry.Title,detail,actions.ToArray()));
        }
        Show(c,"Small repairs","Possible issues only. Compare the originals. Dismissing keeps the facts. Names and shared sources require separate review.",items);
    }
    private async Task Repair(ReviewSession c,Finding finding,CheckFact fact)
    {
        var op=Guid.NewGuid();
        Task<RepairList> Hide(MemoryImpact? review)=>c.Api.RepairsAsync(c.State,c.Scope,c.Stop,
            action:"hide",finding:finding.Id,target:fact.Id,operation:op,preview:review);
        var impact=(await Hide(null)).Impact!;
        Show(c,"Hide this fact?",$"{impact.Related} related records or turns excluded. The original chat stays. Restore within 30 days. After that ADA erases the fact if safe. A block prevents relearning.",
            [new(impact.Label,fact.Quote,Button(c,"Back",()=>Repairs(c,focus:finding.Id)),Button(c,"Confirm repair and 30-day erasure",async ()=>
            {
                await Hide(impact);
                if(!Live(c))return;
                Clear();
                app.Memory.Facts.Clear();
                app.Memory.ClearOrigin();
                app.Finder.Close(restore:false);
                app.Checkup.Clear();
                await app.Chat.SyncRemovedAsync(c.Api);
                if(app.Api!=c.Api || app.Locked)return;
                if(app.Page==Page.Memory)await app.Memory.LoadAsync();
                if(app.Page==Page.Today)await app.Moves.RefreshAsync();
                app.Notice="Fact hidden. Undo in What changed or Recently forgotten.";
            }))]);
    }
}
