using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private static readonly string[] Weekdays=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
    private async Task Week(ReviewSession c,WeeklyView? data=null,DateOnly? end=null,int? edition=null)
    {
        var page=data??await c.Api.WeeklyAsync(c.State,c.Scope,c.Stop,end,edition);
        if(!Live(c))return;
        var dates=$"{page.Start:d} – {page.End.AddDays(-1):d} · {page.Zone}";
        var state=page.Removed?"This page was removed.":page.Changed?"Sources changed. Only still supported lines appear here.":
            page.Count==0?"A quiet week. No supported changes.":page.Revision==0?$"{page.Count} changes available.":
            page.Lines.Length==0?"No change was selected.":$"Edition {page.Edition} of {page.Revision}";
        var rows=new List<PanelItem>();
        foreach(var line in page.Lines)
        {
            rows.Add(new($"{line.Day:d} · {line.Kind}",line.Text,
                Button(c,"Review cause",async()=>
                {
                    var current=await c.Api.WeeklyAsync(c.State,c.Scope,c.Stop,action:"cause",source:line.Source,current:page);
                    Show(c,"Why this changed",line.Text,[new("Source · read only",current.Detail??"",
                        Button(c,"Back to week",()=>Week(c,current)))]);
                })));
        }
        async Task Change(string action,int? day=null)
        {
            var fresh=await c.Api.WeeklyAsync(c.State,c.Scope,c.Stop,action:action,current:page,weekday:day);
            await Week(c,fresh);
        }
        var controls=new List<PanelButton>();
        if(page.Latest && !page.Removed && page.Count>0 && page.Revision<8)
            controls.Add(Button(c,page.Revision==0?"Write this week":"Refresh account",()=>Change("refresh")));
        if(!page.Latest)controls.Add(Button(c,"Latest week",()=>Week(c)));
        if(page.Revision>0)
        {
            controls.Add(Button(c,"Remove week",()=>
            {
                Show(c,"Remove this week?",dates,[new($"Remove all {page.Revision} editions","Underlying records stay. This week will not be rewritten.",
                    Button(c,"Confirm removal",()=>Change("remove")),Button(c,"Back to week",()=>Week(c,page)))]);
                return Task.CompletedTask;
            }));
        }
        rows.Add(new("Week in review","These are ADA’s attempts and verified outcomes. Viewing a page does not count as feedback.",controls.ToArray()));
        if(page.Revision>1)rows.Add(new("Earlier decisions","Only current sources are available.",
            Enumerable.Range(1,page.Revision).Where(v=>v!=page.Edition)
                .Select(v=>Button(c,$"Edition {v}",()=>Week(c,end:page.End,edition:v))).ToArray()));
        rows.Add(new("Due on "+Weekdays[page.Weekday],"The previous seven days close at local midnight. Existing weeks keep their original dates.",
            Weekdays.Select((day,i)=>Button(c,day,()=>Change("weekday",i))).ToArray()));
        foreach(var other in page.Weeks.Where(x=>x!=page.End))
            rows.Add(new($"Through {other.AddDays(-1):d}","",Button(c,"Read week",()=>Week(c,end:other))));
        Show(c,"What changed my mind",dates+" · "+state,rows);
        Watch(c,async()=>(await c.Api.WeeklyAsync(c.State,c.Scope,c.Stop,page.End)).Stamp==page.Stamp);
    }
}
