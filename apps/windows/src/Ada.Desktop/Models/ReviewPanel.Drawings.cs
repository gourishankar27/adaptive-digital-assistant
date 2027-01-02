using System.IO;
using Ada.Client;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    public Command Draw {get;}
    private ExamplePlot? plot;
    public ExamplePlot? Plot {get=>plot;private set=>Set(ref plot,value,nameof(Plot),nameof(HasPlot));}
    public bool HasPlot=>Plot!=null;
    internal Action<byte[]>? SyntheticImageCopy {get;set;}

    private Task DrawAnswer(MessageRow row)=>!row.Mine && row.State==RowState.Settled && app.Chat.Messages.Contains(row)
        && app.Chat.Selected is {} chat?DrawExample(chat.ScopeId,"answer",row.RequestId):Task.CompletedTask;

    private Task DrawExample(Guid? sid,string kind,Guid target)=>Start("drawings",sid,async c=>
    {
        var reply=await c.Api.DrawingAsync(c.State,c.Scope,kind,target,c.Stop);
        await CompareExample(c,reply);
    });

    private async Task<bool> SameAttachment(ReviewSession c,ExampleGraph item)
    {
        var fresh=await c.Api.DrawingAsync(c.State,c.Scope,item.Kind,item.Target,c.Stop);
        return Live(c) && fresh.Stamp==item.Stamp && fresh.Target==item.Target && fresh.Kind==item.Kind;
    }

    private Task CompareExample(ReviewSession c,ExampleGraph item,ExamplePlot? adjusted=null)
    {
        if(!Live(c))return Task.CompletedTask;
        var example=adjusted??new ExamplePlot(item);
        async Task Save(bool remove)
        {
            var next=await c.Api.DrawingAsync(c.State,c.Scope,item.Kind,item.Target,c.Stop,remove?"remove":"keep",
                item.Stamp,example.Function,example.Level,example.Scene);
            await CompareExample(c,next);
        }
        var actions=new List<PanelButton>
        {
            Button(c,"Ask ADA to sketch",async ()=>
            {
                var picture=await c.Api.IllustrateAsync(c.State,c.Scope,item,c.Stop);
                if(await SameAttachment(c,item))await CompareExample(c,item,new ExamplePlot(item with {Picture=picture}));
            }),
            Button(c,item.Saved?"Replace kept example":"Keep example",()=>Save(false)),
            Button(c,"Review image copy",()=>ImageOutput(c,item,example,false)),
            Button(c,"Save PNG",()=>ImageOutput(c,item,example,true))
        };
        if(item.Saved)actions.Add(Button(c,"Remove diagram",()=>
        {
            Show(c,"Remove diagram?","Only this example will be removed. The source will stay.",
                [new(item.Function,$"{item.Level} {item.Unit}",Button(c,"Confirm removal",()=>Save(true)),
                Button(c,"Back to graph",()=>CompareExample(c,item,example)))]);
            return Task.CompletedTask;
        }));
        string[] choices=["delay","line","sine","growth","decay","step","sum"];
        var buttons=choices.Select(key=>Button(c,char.ToUpperInvariant(key[0])+key[1..],
            ()=>CompareExample(c,item,new ExamplePlot(item,key)))).ToArray();
        Show(c,"Draw example",item.Saved?$"Kept · {item.Function} · {item.Level} {item.Unit}":"Local experiment · no changes to the source.",
            [new("Compare","",buttons),new("This example",example.Scene?.Label??"The slider changes a hypothetical view.",actions.ToArray())]);
        Plot=example;
        Watch(c,()=>SameAttachment(c,item));
        return Task.CompletedTask;
    }

    private Task ImageOutput(ReviewSession c,ExampleGraph item,ExamplePlot plot,bool file)
    {
        if(plot.Picture==null || !Live(c))return Task.CompletedTask;
        var review=new ExamplePlot(item with {Function=plot.Function,Unit=plot.Unit,Level=plot.Level,Picture=plot.Scene},movable:false);
        var image=review.Raster();
        var back=Button(c,"Back to graph",()=>CompareExample(c,item,plot));
        async Task Output(string? path)
        {
            if(!await SameAttachment(c,item) || !ReferenceEquals(Plot,review))throw new AdaException(Failure.Changed);
            try
            {
                if(path!=null)
                {
                    if(app.Fixture!=null && path!=SyntheticOutput)throw new InvalidDataException();
                    TermFile.WriteBytes(path,ExamplePlot.Encode(image),".png",c.Stop);
                }
                else if(app.Fixture!=null)(SyntheticImageCopy??throw new InvalidDataException())(ExamplePlot.Encode(image));
                else System.Windows.Clipboard.SetImage(image);
                await CompareExample(c,item,plot);
                app.Notice=path==null?"Copied this example.":"Saved this example.";
            }
            catch(Exception e) when(e is IOException or UnauthorizedAccessException or ArgumentException or InvalidDataException or System.Runtime.InteropServices.COMException)
            {app.Notice="Unable to finish. Check the clipboard or use a new local .png path.";}
        }
        Task Preview(string? path)
        {
            Show(c,"Review PNG","This reviewed frame will leave ADA.",
                [new(path??"Windows clipboard",review.Caption,Button(c,path==null?"Confirm image copy":"Confirm PNG",()=>Output(path)),back)]);
            Plot=review;
            return Task.CompletedTask;
        }
        if(!file)return Preview(null);
        Show(c,"Save PNG","Use a new file outside cloud sync.",
            [new("Local file","",Button(c,"Review PNG",()=>Preview(Input.Trim())),back)],"Full path ending in .png");
        Plot=review;
        return Task.CompletedTask;
    }
}
