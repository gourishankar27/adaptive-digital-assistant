using Ada.Client;
using Ada.Desktop.Shell;
using System.IO;
using System.Text;
using System.Windows.Threading;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    internal Action<string>? SyntheticPieceCopy {get;set;}
    internal string? SyntheticOutput {get;set;}
    private async Task CreativeShelf(ReviewSession c,Creations? list=null,string message="")
    {
        var all=list??await c.Api.CreationsAsync(c.State,c.Scope,c.Stop);
        var rows=new List<PanelItem>();
        if(!all.Full)
        {
            var commands=new List<PanelButton>{Button(c,"Give ADA a brief",()=>ComposePiece(c))};
            if(app.Mind.Enabled("documents",c.Scope))
                commands.Add(Button(c,"Use one document",async()=>
                {
                    var files=await c.Api.DocumentsAsync(c.Scope,c.Stop);
                    Show(c,"Choose inspiration","Select one current document. Only its opening passage goes into a brief. No instructions are run.",
                        files.Where(f=>f.State=="ready").Select(f=>new PanelItem(f.Filename,"Version "+f.Version,
                            Button(c,"Use as inspiration",()=>ComposePiece(c,doc:f.SourceVersionId)))));
                }));
            rows.Add(new("Make something","Request an idea, or leave the subject and form open.",commands.ToArray()));
        }
        else rows.Add(new("Shelf full","Review and remove an item before adding another. Putting it away keeps it."));
        foreach(var item in all.Items.OrderBy(i=>i.Away))
        {
            var last=item.Editions[^1];
            rows.Add(new(last.Title,last.Medium+" · "+item.Editions.Length+" versions · "+
                (item.Away?"put away":item.Autonomous?"ADA chose this":last.Audience),
                Button(c,"Open piece",()=>CreativePieceView(c,item))));
        }
        Show(c,"Shelf",message==""?"Examples and inventions stay separate from remembered facts. Nothing is published.":message,rows);
        Watch(c,async()=>(await c.Api.CreationsAsync(c.State,c.Scope,c.Stop)).Items.Select(x=>x.Stamp)
            .SequenceEqual(all.Items.Select(x=>x.Stamp)));
    }

    private Task ComposePiece(ReviewSession c,Creation? item=null,Guid? doc=null)
    {
        Task Prompt(string audience)
        {
            Show(c,item==null?"New piece":"Develop this","For "+audience+". Choose the constraint or leave the approach open. The result can be empty.",
                [new("Private draft",doc.HasValue?"Includes the selected document excerpt.":"No other conversation is added.",
                    Button(c,"Make a draft",async()=>
                    {
                        var result=await c.Api.CreationsAsync(c.State,c.Scope,c.Stop,item==null?"make":"revise",item,Input.Trim(),audience,doc);
                        if(!Live(c))return;
                        if(result.Items.FirstOrDefault(i=>i.Id==result.Created) is {} created)await CreativePieceView(c,created);
                        else await CreativeShelf(c,result,"No new piece was kept.");
                    }),Button(c,"Back to shelf",()=>CreativeShelf(c)))],
                "Brief or constraint · up to 420 characters");
            return Task.CompletedTask;
        }
        Show(c,"Choose audience","Develop a different explanation, story, puzzle, workshop or unsent letter.",
            [new("Audience","Type a reader description or choose a starting point.",
                Button(c,"Open choice",()=>Prompt("general")),
                Button(c,"Younger learners",()=>Prompt("younger learners")),
                Button(c,"Experienced readers",()=>Prompt("experienced readers")),
                Button(c,"Use my audience",()=>Prompt(Input.Trim())))],"Audience · up to 80 characters");
        return Task.CompletedTask;
    }

    private async Task<Creation?> RecheckPiece(ReviewSession c,Creation item)
    {
        var all=await c.Api.CreationsAsync(c.State,c.Scope,c.Stop);
        return Live(c)?all.Items.SingleOrDefault(x=>x.Id==item.Id && x.Stamp==item.Stamp):null;
    }
    private Task CreativePieceView(ReviewSession c,Creation item)
    {
        Watch(c,async()=>await RecheckPiece(c,item)!=null);
        async Task Change(string action)
        {
            var list=await c.Api.CreationsAsync(c.State,c.Scope,c.Stop,action,item);
            if(Live(c))await CreativeShelf(c,list);
        }
        var actions=new List<PanelButton>();
        if(!item.Away && item.Editions.Length<6)actions.Add(Button(c,"Develop this",()=>ComposePiece(c,item)));
        actions.Add(Button(c,"Useful",()=>Change("useful")));
        actions.Add(Button(c,"Try a different approach",()=>Change("different")));
        actions.Add(Button(c,item.Away?"Bring back":"Put away",()=>Change(item.Away?"restore":"away")));
        actions.Add(Button(c,"Remove piece",async()=>
        {
            var preview=await c.Api.CreationsAsync(c.State,c.Scope,c.Stop,"review_remove",item);
            Show(c,"Remove this piece?","Removes every version and dependent record. Files or clipboard copies already made stay outside ADA.",
                [new(item.Editions[^1].Title,$"{preview.Affected} records including links",
                    Button(c,"Confirm removal",async()=>await CreativeShelf(c,await c.Api.CreationsAsync(c.State,c.Scope,c.Stop,"remove",item,preview:preview.Preview))),
                    Button(c,"Cancel removal",()=>CreativePieceView(c,item)))]);
        }));
        actions.Add(Button(c,"Back to shelf",()=>CreativeShelf(c)));
        var rows=new List<PanelItem>();
        foreach(var edition in item.Editions.Reverse())
        {
            var extra=edition.Citation is {} quote?"\nDocument excerpt · "+quote:"";
            var notes=$"Illustration · {edition.Medium} · {edition.Audience}\n{edition.Purpose}\n\n{edition.Body}\n\nInvented · "+string.Join(", ",edition.Invented)+extra;
            var export=edition.Title+"\n"+notes;
            List<PanelButton> controls=[Button(c,"Review copy",()=>PieceOutput(c,item,export,false)),
                Button(c,"Save as file",()=>PieceOutput(c,item,export,true))];
            if(app.Mind.Enabled("drawings",c.Scope))controls.Add(Button(c,"Draw example",()=>DrawExample(c.Scope,"piece",edition.Id)));
            rows.Add(new(edition.Title,notes,controls.ToArray()));
            if(rows.Count==1)rows.Add(new("This work",item.Rating,actions.ToArray()));
        }
        Show(c,"Creative work",item.Autonomous?"ADA chose the first draft. Latest version first.":"Private shelf · latest version first.",rows);
        return Task.CompletedTask;
    }

    private Task PieceOutput(ReviewSession c,Creation item,string content,bool file)
    {
        var back=Button(c,"Cancel output",()=>CreativePieceView(c,item));
        async Task Write(string? path)
        {
            if(await RecheckPiece(c,item)==null)throw new AdaException(Failure.Changed);
            try
            {
                if(path!=null)
                {
                    if(app.Fixture!=null && path!=SyntheticOutput)throw new InvalidDataException();
                    TermFile.WriteBytes(path,Encoding.UTF8.GetBytes(content),".txt",c.Stop);
                }
                else if(app.Fixture!=null) (SyntheticPieceCopy??throw new InvalidDataException())(content);
                else System.Windows.Clipboard.SetDataObject(content,true);
                await CreativeShelf(c,null,path!=null?"Saved the reviewed text.":"Copied the reviewed text.");
            }
            catch(Exception e) when(e is IOException or ArgumentException or InvalidDataException or UnauthorizedAccessException or System.Runtime.InteropServices.COMException)
            {app.Notice="Could not complete the local request. Check the clipboard or use a new .txt file on a fixed drive.";}
        }
        Task Preview(string? path)
        {
            Show(c,"Confirm output","This makes a copy outside ADA. Choose a location outside cloud sync.",
                [new(path??"Windows clipboard",content,Button(c,path==null?"Confirm copy":"Confirm new text file",()=>Write(path)),back)]);
            return Task.CompletedTask;
        }
        if(!file)return Preview(null);
        Show(c,"Save as file","Use a new file on a local fixed drive.",[new("Plain text",content,
            Button(c,"Review destination",()=>Preview(Input.Trim())),back)],"Full path ending in .txt");
        return Task.CompletedTask;
    }

    internal async Task MentionAfterAsync(AdaApi api,FeatureState consent,Guid rid,Func<bool> current,CancellationToken stop)
    {
        if(Visible || !current() || consent.ScopeId is not Guid sid || !app.Mind.Enabled("shelf",sid))return;
        using var timer=CancellationTokenSource.CreateLinkedTokenSource(stop,life.Token);
        timer.CancelAfter(TimeSpan.FromSeconds(3));
        try
        {
            var op=Guid.NewGuid();
            var match=await api.CreationsAsync(consent,sid,timer.Token,"mention",request:rid,op:op);
            if(!current() || Visible || timer.IsCancellationRequested || match.Mentioned is not Guid id)return;
            await Start("shelf",sid,async c=>
            {
                var key=await api.DeliveryAsync(sid,rid,op,c.Stop);
                var fresh=await api.CreationsAsync(c.State,c.Scope,c.Stop);
                var item=fresh.Items.SingleOrDefault(i=>i.Id==id && !i.Away);
                if(!Live(c)||!current()||item==null){if(Live(c))Clear();return;}
                Show(c,"From the shelf","A related example is available.",[new(item.Editions[^1].Title,"Optional",Button(c,"Open piece",()=>CreativePieceView(c,item)))]);
                Watch(c,async()=>current() && await RecheckPiece(c,item)!=null);
                await Dispatcher.Yield(DispatcherPriority.Render);
                if(current() && Live(c))await api.DecisionActionAsync(sid,key,"rendered",consent,c.Stop);
            });
        }
        catch(OperationCanceledException){}
        catch(AdaException e){if(e.Failure==Failure.SignedOut && current())app.Failed(e);}
    }
}
