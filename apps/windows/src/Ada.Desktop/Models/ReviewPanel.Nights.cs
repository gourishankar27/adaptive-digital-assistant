using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Night(ReviewSession c,Guid? day=null,NightSummary? current=null)
    {
        if(opened==Page.Chat)
        {
            if(app.Chat.Selected is not {} chat){Clear();app.Notice="Open a saved conversation first.";return;}
            var origin=current??await c.Api.NightsAsync(c.State,c.Scope,c.Stop,chat:chat.Id);
            if(!Live(c) || app.Chat.Selected!=chat)return;
            Show(c,"Overnight review","Only attributable personal statements in this saved conversation can be reviewed. Existing and future messages are included.",
                [new(origin.Allowed?"Included":"Excluded",origin.Automatic?
                    "Clear facts may be saved automatically. Review or undo them in Memory. Excluding stops future collection. It keeps existing facts." :
                    "You review each suggestion before it becomes a fact. Excluding stops future collection.",
                    Button(c,origin.Allowed?"Exclude this chat":"Include this chat",async()=>
                    {
                        var changed=await c.Api.NightsAsync(c.State,c.Scope,c.Stop,origin.Allowed?"exclude":"allow",chat:chat.Id,stamp:origin.Stamp);
                        if(Live(c))await Night(c,current:changed);
                    }))]);
            return;
        }
        var list=current??await c.Api.NightsAsync(c.State,c.Scope,c.Stop,night:day);
        if(!Live(c))return;
        int index=day.HasValue?Array.IndexOf(list.Nights,day.Value):0;
        if(index<0){Clear();app.Notice="This night is no longer available.";return;}
        string title=list.Nights.Length>0?DateTimeOffset.FromUnixTimeMilliseconds(list.Dates[list.Nights[index]]).UtcDateTime.ToString("D")+" · UTC":"No completed reviews";
        var buttons=new List<PanelButton>{Button(c,"Review next batch",async()=>
        {
            var result=await c.Api.NightsAsync(c.State,c.Scope,c.Stop,"run");
            if(Live(c))await Night(c,current:result);
        })};
        if(index>0)buttons.Add(Button(c,"Newer",()=>Night(c,list.Nights[index-1])));
        if(index+1<list.Nights.Length)buttons.Add(Button(c,"Older",()=>Night(c,list.Nights[index+1])));
        if(list.Saved.Any(x=>x.Reason=="automatically saved"))
            buttons.Add(Button(c,"Review undo night",()=>ReviewNight(c,list.Nights[index],null)));
        if(list.Quarantined>0)buttons.Add(Button(c,"Release one held batch",async()=>
        {
            var result=await c.Api.NightsAsync(c.State,c.Scope,c.Stop,"retry");
            if(Live(c))await Night(c,current:result);
        }));
        string resultText=list.Result switch
        {
            "quiet"=>"Wait for 30 minutes without messages. ",
            "empty"=>"No eligible unread source. ",
            "limit"=>"Automatic saving reached 50 this night. Remaining facts wait. ",
            "reviewed"=>"Batch reviewed. ",
            _=>""
        };
        var items=new List<PanelItem>{new(title,resultText+$"{list.Saved.Length} current · {list.Protected} unavailable or changed · {list.Quarantined} held",buttons.ToArray())};
        foreach(var entry in list.Saved)
            items.Add(new(entry.Reason+" · "+entry.Predicate.Replace('_',' ')+" · "+entry.Value,Date(entry.Date)+"\n"+entry.Quote,
                Button(c,"Review undo fact",()=>ReviewNight(c,entry.Night,entry.Id))));
        items.Add(new("I noticed these",list.Ideas.Length==0?"No suggestions waiting.":"Review the original words before you decide."));
        foreach(var entry in list.Ideas)
        {
            PanelButton Decide(bool keep)=>Button(c,keep?"Save fact":"Dismiss",async()=>
            {
                var next=await c.Api.NightsAsync(c.State,c.Scope,c.Stop,keep?"accept":"dismiss",target:entry.Id,stamp:entry.Stamp);
                if(Live(c))await Night(c,current:next);
            });
            items.Add(new(entry.Predicate.Replace('_',' ')+" · "+entry.Value,entry.Reason+" · "+Date(entry.Date)+"\n"+entry.Quote,Decide(true),Decide(false)));
        }
        Show(c,"Saved last night",(list.Automatic?"Automatic saving enabled. ":"Review only. ")+
            "Select chats under Overnight review. Only eligible statements enter the model after quiet time.",items);
    }

    private async Task ReviewNight(ReviewSession c,Guid day,Guid? target)
    {
        var op=Guid.NewGuid();
        Task<NightSummary> Undo(NightSummary? preview)=>c.Api.NightsAsync(c.State,c.Scope,c.Stop,"undo",night:day,target:target,operation:op,preview:preview);
        var review=await Undo(null);
        var items=review.Saved.Select(x=>new PanelItem(x.Predicate+" · "+x.Value,x.Quote)).ToList();
        items.Add(new("Original conversations stay","Only the listed additions are hidden. Newer corrections and facts you accepted separately are protected when undoing a night.",
            Button(c,"Back",()=>Night(c,day)),Button(c,"Hide listed facts and erase after 30 days",async()=>
            {
                await Undo(review);
                if(!Live(c))return;
                Clear();
                app.Memory.Facts.Clear();
                app.Memory.ClearOrigin();
                app.Finder.Close(restore:false);
                app.Checkup.Clear();
                await app.Chat.SyncRemovedAsync(c.Api);
                if(!app.Locked && app.Api==c.Api && app.Page==Page.Memory)await app.Memory.LoadAsync();
                app.Notice="Undo saved. Restore in Recently forgotten during the recovery window.";
            })));
        Show(c,"Undo saved facts?", $"{review.Affected} to hide. Permanent erasure after 30 days if safe. A separate block prevents relearning.",items);
    }
}
