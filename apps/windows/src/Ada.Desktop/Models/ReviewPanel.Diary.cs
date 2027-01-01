using Ada.Client;
using System.Globalization;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Days(ReviewSession c,string? when=null)
    {
        var api=c.Api;
        var page=await api.DayAsync(c.Scope,c.Stop,when);
        if(!Live(c))return;
        var date=DateOnly.ParseExact(page.Day,"yyyy-MM-dd",CultureInfo.InvariantCulture);
        string Offset(int n)=>date.AddDays(n).ToString("yyyy-MM-dd",CultureInfo.InvariantCulture);
        var today=page.Day==page.Today;
        var back=Button(c,"Back to day",()=>Days(c,page.Day));
        Watch(c,async()=>(await api.DayAsync(c.Scope,c.Stop,page.Day)).Stamp==page.Stamp);
        Task<DiaryDay> Act(string action,DiaryDay? from=null,Guid? source=null,string text="")=>
            api.DayActionAsync(c.Scope,c.State,from??page,action,c.Stop,source,text);
        async Task Commit(string action,DiaryDay preview)
        {
            await Act(action,preview);
            if(Live(c))await Days(c,page.Day);
        }
        Task Browse()
        {
            Show(c,"Choose day","Recent dates and saved pages. Type a local date for any earlier day.",
                new[]{new PanelItem("Open by date","Use year-month-day.",Button(c,"Open date",()=>Days(c,Input.Trim())))}
                    .Concat(page.Dates.Select(d=>new PanelItem(d,"",Button(c,"Show date",()=>Days(c,d))))),
                "Local date",page.Day);
            return Task.CompletedTask;
        }
        var nav=new List<PanelButton>{Button(c,"Previous day",()=>Days(c,Offset(-1))),Button(c,"Choose day",Browse)};
        if(!today)nav.Add(Button(c,"Next day",()=>Days(c,Offset(1))));
        var rows=new List<PanelItem>{new(date.ToString("dddd, d MMMM yyyy",CultureInfo.CurrentCulture),page.Zone,nav.ToArray())};
        if(page.State=="removed")
        {
            Show(c,"Days","Removed. Automatic writing skips this date.",rows);
            return;
        }
        Task EditNote()
        {
            Show(c,"Edit day","Your own text becomes the account. The dated evidence stays separate. A rewrite cannot replace your edit.",
                [new("Owner text only","Enter a note in your own words, up to 4,000 characters.",Button(c,"Save my text",async()=>
                {
                    await Act("edit",text:Input);
                    if(Live(c))await Days(c,page.Day);
                }),back)],"Your day",page.Note);
            return Task.CompletedTask;
        }
        async Task Propose()
        {
            var draft=await Act("rewrite");
            var options=new List<PanelButton>{back};
            if(!page.Edited)options.Insert(0,Button(c,"Use this version",()=>Commit("accept",draft)));
            Show(c,"Proposed account",page.Edited?"Your edited account remains in place.":"Compare this selection before accepting. Valid for ten minutes.",
                draft.Proposal.Select(i=>new PanelItem(i.Text,i.Kind)).Append(new PanelItem("Review","No file will be created.",options.ToArray())));
        }
        async Task PreviewFile()
        {
            var proposal=await Act("preview_file");
            if(proposal.File is not {} offer)throw new AdaException(Failure.Unexpected);
            void Receipt(string state)
            {
                Show(c,"Journal receipt",state=="completed"?"Saved a readable file.":"The result is uncertain. Check this receipt before retrying.",
                    [new(offer.Destination,state,Button(c,"Check receipt",async()=>
                    {
                        var result=await api.JournalReceiptAsync(c.Scope,offer.Change.OperationId,c.Stop);
                        if(Live(c))Receipt(result.State);
                    }),back)]);
            }
            Show(c,"Confirm journal file",offer.Warning+" A separate readable file will remain if you remove the day.",
                [new(offer.Destination,offer.Content,Button(c,"Confirm new file",async()=>
                {
                    try
                    {
                        var result=await Act("save_file",proposal);
                        if(!Live(c))return;
                        Receipt(result.Saved);
                        if(result.Saved=="completed")await app.Journal.LoadAsync();
                    }
                    catch(AdaException e) when(e.Failure is Failure.Uncertain or Failure.Offline){Receipt("unknown");}
                }),back)]);
        }
        async Task ReviewRemoval()
        {
            var review=await Act("review_remove");
            Show(c,"Remove this day?","Delete this account, owner edits and pending proposals. Skip this date in future runs.",
                [new(page.Day,"Original sources and separately confirmed journal files stay in place.",
                    Button(c,"Confirm day removal",()=>Commit("remove",review)),back)]);
        }
        var actions=new List<PanelButton>{Button(c,"Edit day",EditNote)};
        if(page.State!="waiting" && !today && page.Count>=3)actions.Add(Button(c,"Review rewrite",Propose));
        if(app.Journal.IsOn && !page.Changed && (page.Edited || page.Count>0))
            actions.Add(Button(c,"Review journal file",PreviewFile));
        actions.Add(Button(c,"Remove day",ReviewRemoval));
        rows.Add(new(page.Edited?"Your account":page.State switch
        {
            "live"=>"Today so far","waiting"=>"Available after 03:00","written"=>"Daily account",_=>"Factual list"
        },page.Edited?page.Note:page.Count==0?"No eligible material in this space.":page.Sampled?"Sampled across this day.":$"{page.Count} eligible items",actions.ToArray()));
        if(page.Changed)rows.Add(new("Sources changed","Some support or dates have changed. Check the current evidence before saving again."));
        foreach(var line in page.Lines)
        {
            rows.Add(new(line.Text,line.Kind,Button(c,"Open original",async()=>
            {
                var source=await Act("source",source:line.Source);
                Show(c,"Original source",line.Kind+" · "+page.Day,[new("Source in this space",source.Original,back)]);
            })));
        }
        Show(c,"Days","Only this space. Select a line to verify the source.",rows);
    }
}
