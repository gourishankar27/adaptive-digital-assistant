using Ada.Client;
using System.Globalization;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private static LifeDesk Desk(ReviewSession c)=>new(c.Api.Session,c.State,c.Scope,c.Stop);
    private static string CalendarZone=>MindModel.MapZone(TimeZoneInfo.Local.Id)??"UTC";
    private static string Iso(DateTime d)=>d.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture);
    private static DateTime LocalDay=>CalendarZone=="UTC"?DateTime.UtcNow.Date:DateTime.Today;
    private static readonly string[] ForRecap=["work","schedules","journal_index","notes","projects","people","objects",
        "energy","steps","heart","sleep","listening"];

    private Task Absent(ReviewSession c,string name)
    {
        Show(c,name,"This server has not enabled this option. Other reviews remain available.",[]);
        return Task.CompletedTask;
    }
    private async Task<SourceConsent?> Permission(ReviewSession c,string key,Func<ReviewSession,Task> retry)
    {
        var caps=c.Api.Session.Capabilities;
        if(key=="study"?caps.StudyProtocol!="ada-study-v1":caps.LifeProtocol!="ada-life-v1")
        {
            await Absent(c,key=="study"?"Study unavailable":"Life reviews unavailable");
            return null;
        }
        var a=await Desk(c).Access(key);
        Watch(c,async ()=>await Desk(c).Access(key)==a);
        if(a.Enabled)return a;
        Show(c,"Review "+key+" access",a.Warning,[
            new("Only this space","Allow "+key+" here. The underlying sources have separate permissions.",
                Button(c,"Enable "+key,async ()=>{await Desk(c).Access(key,a);await retry(c);}))]);
        return null;
    }
    private PanelButton DisableConsent(ReviewSession c,SourceConsent a)=>Button(c,"Turn off "+a.Source,()=>
    {
        Show(c,"Turn off "+a.Source+"?",a.Warning,[new("Keep saved records","This affects all devices in this space.",
            Button(c,"Confirm turn off",async ()=>{await Desk(c).Access(a.Source,a);if(Live(c))Clear();}))]);
        return Task.CompletedTask;
    });

    private async Task Recaps(ReviewSession c)
    {
        if(await Permission(c,"life",Recaps) is not {} a)return;
        var saved=await Desk(c).Reports();
        var entries=new List<PanelItem>{new("Start a review","Choose dates and sources before reading any records. "+a.Warning,
            Button(c,"Last seven days",()=>SelectPeriod(c,a,"week",LocalDay.AddDays(-6),["work","journal_index"])),
            Button(c,"Last full month",()=>SelectPeriod(c,a,"month",LocalDay.AddDays(1-LocalDay.Day).AddMonths(-1),["work","journal_index"])),
            DisableConsent(c,a))};
        foreach(var id in saved.Ids)
        {
            var actions=new List<PanelButton>{Button(c,"View recap",async ()=>
            {
                try
                {
                    var report=await Desk(c).Load(id);
                    if(report.RecordId!=id)throw new AdaException(Failure.Changed);
                    SeePeriod(c,a,null,report);
                }
                catch(AdaException e)when(e.Status==409)
                {
                    await Recaps(c);
                    if(Live(c))app.Notice="A source has changed. Create a current recap or remove the saved selection.";
                }
            })};
            if(Desk(c).Removal)actions.Add(Button(c,"Remove recap",()=>RemoveHistory(c,a,"reports",id)));
            entries.Add(new("Saved selection",id.ToString("D"),actions.ToArray()));
        }
        Show(c,"Recaps",Desk(c).Removal?$"{saved.Ids.Length} saved selections · {CalendarZone}":"This server lacks reviewed erasure. Saving and erasing are off.",entries);
    }

    private Task SelectPeriod(ReviewSession c,SourceConsent a,string kind,DateTime start,string[] selected)
    {
        var end=kind=="month"?start.AddMonths(1).AddDays(-1):start.AddDays(6);
        var q=new PeriodReview(Iso(start),Iso(end),CalendarZone,kind,selected,[]);
        var actions=ForRecap.Select(source=>
        {
            bool on=selected.Contains(source);
            return Button(c,(on?"Exclude ":"Include ")+source,()=>SelectPeriod(c,a,kind,start,
                on?selected.Where(x=>x!=source).ToArray():[..selected,source]));
        }).ToArray();
        var nav=new List<PanelButton>();
        if(selected.Length>0)nav.Add(Button(c,"Preview recap",()=>ReviewPeriod(c,a,q)));
        if(start.Year>1971)nav.Add(Button(c,"Earlier "+kind,()=>SelectPeriod(c,a,kind,kind=="week"?start.AddDays(-7):start.AddMonths(-1),selected)));
        if(end<LocalDay)nav.Add(Button(c,"Later "+kind,()=>SelectPeriod(c,a,kind,end.AddDays(1),selected)));
        Show(c,"Choose records",$"{q.Start} through {q.End} · {q.Timezone}",[
            new("Selected",selected.Length==0?"Choose at least one source.":string.Join(", ",selected),nav.ToArray()),
            new("Available categories","Disabled sources stay excluded.",actions)]);
        return Task.CompletedTask;
    }

    private async Task ReviewPeriod(ReviewSession c,SourceConsent a,PeriodReview q)
    {
        var report=await Desk(c).Review(q);
        SeePeriod(c,a,q,report);
    }
    private void SeePeriod(ReviewSession c,SourceConsent a,PeriodReview? q,PeriodReport r,PeriodWriting? generated=null)
    {
        var buttons=new List<PanelButton>{Button(c,"All recaps",()=>Recaps(c))};
        Watch(c,async ()=>await Desk(c).Access("life")==a &&
            (q==null?await Desk(c).Load(r.RecordId!.Value):await Desk(c).Review(q)).Snapshot==r.Snapshot);
        if(q!=null)
        {
            buttons.Add(Button(c,"Refresh preview",()=>ReviewPeriod(c,a,q)));
            if(r.Items.Length>0 && Desk(c).Removal)
            {
                var op=Guid.NewGuid();
                var id=Guid.NewGuid();
                buttons.Add(Button(c,"Save selection",async ()=>
                {
                    var saved=await Desk(c).Save(a,q,r.Snapshot,id,op);
                    if(saved.RecordId!=id || saved.Snapshot!=r.Snapshot)throw new AdaException(Failure.Changed);
                    SeePeriod(c,a,null,saved);
                }));
            }
            if(r.Items.Length>0 && c.Api.Session.Capabilities.RecapWriting=="ada-recap-writer-v1")
                buttons.Add(Button(c,generated==null?"Write a draft":"Regenerate draft",async ()=>
                {
                    var draft=await Desk(c).Write(a,q,r.Snapshot);
                    if(draft.Snapshot!=r.Snapshot || draft.Statements.Any(s=>s.Sources.Any(f=>!r.Items.Any(x=>x.RecordId==f.RecordId))))
                        throw new AdaException(Failure.Changed);
                    SeePeriod(c,a,q,r,draft);
                }));
        }
        if(r.RecordId is Guid rid && Desk(c).Removal)buttons.Add(Button(c,"Remove recap",()=>RemoveHistory(c,a,"reports",rid)));
        var items=new List<PanelItem>{new(q==null?"Saved selection":"Preview",
            "Saving keeps the source selection and snapshot. Generated prose is temporary and omits sensitive categories. Close to cancel.",buttons.ToArray())};
        if(generated!=null)
        {
            items.Add(new("Draft",$"{generated.Withheld} withheld · {generated.LeftOut} omitted"));
            items.AddRange(generated.Statements.Select(line=>new PanelItem(line.Text,
                string.Join(", ",line.Sources.Select(s=>s.Day+" · "+s.Label)))));
        }
        items.Add(new("Source summary",r.Text));
        foreach(var fact in r.Items)
        {
            items.Add(new($"{fact.Day} · {fact.Source} · {fact.Evidence}",fact.Label+" "+fact.Text,
                q==null?[]:[Button(c,"Omit this record",()=>ReviewPeriod(c,a,q with{Omit=[..q.Omit,fact.RecordId]}))]));
        }
        Show(c,q==null?"Saved recap":"Recap preview",
            $"{r.Items.Length} records · {r.Missing.Length} days without observations. Missing data is unknown. "+
            (r.Excluded.Length>0?"Left out · "+string.Join(", ",r.Excluded.Select(x=>x=="journal_index"?"journal entries":x.Replace('_',' '))):""),items);
    }

    private async Task RemoveHistory(ReviewSession c,SourceConsent a,string source,Guid id)
    {
        var change=new HistoryRemoval(Guid.NewGuid(),source,"record",id,a.Epoch,a.Sequence);
        var plan=await Desk(c).Preview(change);
        var entries=plan.Matches.Select(m=>new PanelItem(m.Source+" · "+m.Id,m.Title)).ToList();
        entries.AddRange(plan.Ambiguous.Select(m=>new PanelItem("Kept unless reviewed",m.Title)));
        entries.AddRange(plan.Files.Select(path=>new PanelItem("File",path)));
        entries.AddRange(plan.Exclusions.Select(text=>new PanelItem("Outside this removal",text)));
        if(plan.ReviewRequired.Length==0)
            entries.Add(new("Permanent change","Only the listed selection and its reviewed dependencies will be removed.",
                Button(c,"Confirm erasure",async ()=>
                {
                    // Retire the source preview before its record can disappear.
                    Watch(c,()=>Task.FromResult(true));
                    Show(c,"Removing selection","Waiting for the removal receipt.",[]);
                    var receipt=await Desk(c).Erase(change,plan);
                    Show(c,"Removal receipt",$"{receipt.State} · {receipt.PendingFiles} files pending · sequence {receipt.Sequence}",
                        [new("Operation",receipt.OperationId.ToString(),Button(c,"Check again",()=>source=="reports"?Recaps(c):Habits(c)))]);
                })));
        Show(c,"Review history removal",$"{plan.Affected} affected · {plan.ReviewRequired.Length} require separate review",entries);
    }

    private Task Goodnight()
    {
        Clear();
        app.Notice="Good night. Your laptop is offline. Nothing was sent or queued.";
        return Task.CompletedTask;
    }
    private Task Bedtime(ReviewSession c)
    {
        if(c.Api.Session.Capabilities.BedtimeProtocol!="ada-bedtime-v1")return Absent(c,"Bedtime unavailable");
        async Task Night(string style,bool exercise=false,bool useSleep=false)
        {
            string day=Iso(LocalDay);
            try
            {
                var r=await Desk(c).Night(CalendarZone,day,style,style=="quiet"||string.IsNullOrWhiteSpace(Input)?null:Input.Trim(),exercise,useSleep);
                if(r.ScopeId!=c.Scope||r.Day!=day)throw new AdaException(Failure.Changed);
                var lines=new List<PanelItem>();
                if(r.Observation!=null)lines.Add(new("Your evening",r.Observation));
                if(r.WindDown!=null)lines.Add(new("Optional",r.WindDown));
                if(r.Missing.Length>0)lines.Add(new("Unavailable",string.Join(", ",r.Missing)));
                lines.Add(new(r.Closing,"",Button(c,"End now",()=>{Clear();return Task.CompletedTask;})));
                Show(c,"Good night",r.Line,lines);
            }
            catch(AdaException e)when(e.Failure==Failure.Offline && !c.Stop.IsCancellationRequested){await Goodnight();}
        }
        var choices=new List<PanelButton>{Button(c,"Just good night",()=>Night("quiet")),
            Button(c,"Reflect",()=>Night("reflect")),Button(c,"Listen",()=>Night("listen")),
            Button(c,"Offer a wind-down",()=>Night("reflect",true))};
        if(c.Api.Session.Capabilities.ObservationProtocol=="ada-observations-v1")
            choices.Add(Button(c,"Include recorded sleep",()=>Night("reflect",useSleep:true)));
        Show(c,"Bedtime","Screen only. Closing ends the check-in. No transcript, reminders or chat memory.",
            [new("Choose what helps","Just good night skips your note and sleep history.",choices.ToArray())],"Optional note for tonight · up to 1,000 characters");
        return Task.CompletedTask;
    }
}
