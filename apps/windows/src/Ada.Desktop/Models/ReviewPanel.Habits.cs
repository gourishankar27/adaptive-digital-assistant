using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Habits(ReviewSession c)
    {
        if(await Permission(c,"life",Habits) is not {} a)return;
        var habits=await Desk(c).Habits();
        var choices=new List<PanelButton>{DisableConsent(c,a)};
        if(Desk(c).Removal)choices.Insert(0,Button(c,"Plan an experiment",()=>PlanHabit(c,a)));
        if(c.Api.Session.Capabilities.ObservationProtocol=="ada-observations-v1")
        {
            choices.Add(Button(c,"Weekdays",()=>HabitPattern(c,"weekdays")));
            choices.Add(Button(c,"Weekends",()=>HabitPattern(c,"weekends")));
        }
        var items=new List<PanelItem>{new("Compare records","Last 28 days · compare your own ratings after shorter or longer recorded sleep intervals using a seven hour split. Requires both sources.",choices.ToArray())};
        foreach(var h in habits.Items)
        {
            var buttons=new List<PanelButton>{Button(c,"Open trial",()=>ShowHabit(c,a,h))};
            if(Desk(c).Removal)buttons.Add(Button(c,"Remove trial",()=>RemoveHistory(c,a,"trials",h.RecordId)));
            items.Add(new(h.Plan.Question,h.Summary+" "+(h.Stopped?"Stopped":h.ReviewDue?"Ready to review":"Open"),buttons.ToArray()));
        }
        Show(c,"Habit comparisons","Observations cannot establish a cause. "+(Desk(c).Removal?"":"Safe removal is unavailable. Changes are off."),items);
    }
    private async Task HabitPattern(ReviewSession c,string group)
    {
        var end=Iso(LocalDay);
        var start=Iso(LocalDay.AddDays(-27));
        try
        {
            var p=await Desk(c).Pattern(CalendarZone,start,end,group);
            Show(c,"Compare "+group,$"{start} to {end} · {CalendarZone} · {p.Pairs.Length} of {p.Eligible} paired · {p.MissingNights} missing nights",
                new[]{new PanelItem(p.Summary,p.Caution+" "+p.Proposal,Button(c,"All trials",()=>Habits(c)))}
                .Concat(p.Pairs.Select(x=>new PanelItem(x.Day,$"{x.Minutes} minutes · your rating {x.Rating}"))));
        }
        catch(AdaException e)when(e.Code=="source_disabled")
        {
            Show(c,"Missing sources","Both sleep and reviewed notes need consent. Missing observations are unknown.",[new("No comparison made","",Button(c,"All trials",()=>Habits(c)))]);
        }
    }
    private Task PlanHabit(ReviewSession c,SourceConsent a)
    {
        Show(c,"Plan an experiment","Use four short parts separated by |. Your baseline is today. Start tomorrow and review after seven days.",
            [new("Example","Does preparation help? | Set out a book | Opened the book | Stop if inconvenient",Button(c,"Review trial",()=>
            {
                var parts=Input.Split('|',StringSplitOptions.TrimEntries);
                if(parts.Length!=4 || parts.Any(s=>s.Length is <1 or >100)){app.Notice="Enter all four parts, each up to 100 characters.";return Task.CompletedTask;}
                var today=LocalDay;
                var p=new HabitPlan(parts[0],CalendarZone,Iso(today),Iso(today.AddDays(1)),Iso(today.AddDays(7)),parts[1],parts[2],parts[3],Iso(today.AddDays(8)));
                var id=Guid.NewGuid();
                Show(c,"Review trial",p.Question,[
                    new("Change",p.Change),new("Outcome",p.Outcome),new("Stop rule",p.StopRule),
                    new("Dates",$"{p.Timezone} · baseline {p.Baseline} · {p.Start} to {p.End} · review {p.ReviewDay}",
                        Button(c,"Start trial",async ()=>{var saved=await Desk(c).Update(a,id,0,"accept",p);await ShowHabit(c,a,saved);}))]);
                return Task.CompletedTask;
            }))],"Question | Change | Outcome | Stop rule");
        return Task.CompletedTask;
    }
    private Task ShowHabit(ReviewSession c,SourceConsent a,Habit h)
    {
        var p=h.Plan;
        var day=Iso(LocalDay);
        var actions=new List<PanelButton>{Button(c,"All trials",()=>Habits(c))};
        if(!h.Stopped && Desk(c).Removal)
        {
            if(p.Timezone==CalendarZone && day.CompareTo(p.Baseline)>=0 && day.CompareTo(p.End)<=0)
                foreach(var outcome in new[]{"met","missed","unchanged","worse"})
                    actions.Add(Button(c,"Record "+outcome,async ()=>await ShowHabit(c,a,await Desk(c).Update(a,h.RecordId,h.Revision,"record",day:day,result:outcome))));
            actions.Add(Button(c,"Stop trial",async ()=>await ShowHabit(c,a,await Desk(c).Update(a,h.RecordId,h.Revision,"stop"))));
        }
        Show(c,"Trial observations",p.Question+" · "+(h.Stopped?"Stopped":h.ReviewDue?"Review due":day),[
            new(p.Change,p.Outcome+" · "+p.StopRule),
            new($"{p.Baseline} baseline · {p.Start} through {p.End} · review {p.ReviewDay} · {p.Timezone}",h.Summary),
            new("Your observations",string.Join(" · ",h.Log.OrderBy(x=>x.Key).Select(x=>x.Key+" "+x.Value)),actions.ToArray())]);
        return Task.CompletedTask;
    }

    private Task Observations(ReviewSession c)
    {
        if(c.Api.Session.Capabilities.ObservationProtocol!="ada-observations-v1")return Absent(c,"Sensor history unavailable");
        Show(c,"Sensor history","Read existing imports only. Permissions and collection stay on your phone. Missing periods are unknown.",
            new[]{"sleep","steps","heart","listening"}.Select(src=>new PanelItem(src,"Last seven days",
                Button(c,"Inspect "+src,()=>SensorTimeline(c,src,DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(),0)))));
        return Task.CompletedTask;
    }
    private async Task SensorTimeline(ReviewSession c,string source,long end,int offset)
    {
        var access=await Desk(c).Access(source);
        Watch(c,async ()=>await Desk(c).Access(source)==access);
        var back=Button(c,"All sensors",()=>Observations(c));
        if(!access.Enabled)
        {
            Show(c,"No "+source+" access","No readings requested. "+access.Warning,[new("Phone source","Off or unavailable",back)]);
            return;
        }
        var start=end-7L*86400000;
        var data=await Desk(c).Timeline(access,start,end,offset);
        var actions=new List<PanelButton>{back};
        if(data.NextOffset is int next && next>offset)actions.Add(Button(c,"Next readings",()=>SensorTimeline(c,source,end,next)));
        var rows=new List<PanelItem>{new(source+" · "+(access.Origin??"unknown origin"),
            $"Last sync {(access.LastSync.HasValue?Date(access.LastSync.Value):"unknown")} · {data.MissingDays} missing days · "+
            (data.Stale?"stale":data.Matched==0?"no observations":data.Matched+" records"),actions.ToArray())};
        foreach(var entry in data.Items)
        {
            var x=entry.Item;
            var value=x.Title!=null?x.Title+" "+x.Artist:x.Value?.ToString()??"Recorded interval";
            string At(long? t)=>t.HasValue?Date(t.Value):"unknown";
            rows.Add(new($"{At(x.Start)} to {At(x.End)} · {entry.Origin}",$"{value} · {x.Quality} · received {Date(entry.ReceivedAt)} · "+
                (entry.Automatic?"automatic":"reviewed")+(entry.Correction!=null?" · original, correction on file":"")));
        }
        Show(c,"Imported "+source,$"{Date(start)} to {Date(end)} · estimates only",rows);
    }
}
