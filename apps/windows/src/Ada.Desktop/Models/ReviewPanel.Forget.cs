using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private static string Date(long stamp)=>DateTimeOffset.FromUnixTimeMilliseconds(stamp).ToLocalTime().ToString("g");
    private async Task ShowForgotten(ReviewSession c)
    {
        var list=await c.Api.ForgottenAsync(c.Scope,c.Stop);
        if(list.Revision!=c.State.Revision)throw new AdaException(Failure.Changed);
        var items=new List<PanelItem>();
        foreach(var row in list.Items)
        {
            List<PanelButton> buttons=[];
            if(!row.Expired)buttons.Add(Button(c,"Restore",()=>ReviewFact(c,row.Id,"restore")));
            buttons.Add(Button(c,"Erase now",()=>ReviewFact(c,row.Id,"erase")));
            items.Add(new(row.Label,row.Expired?"Restore expired. Kept hidden until cleanup is safe.":"Restore until "+Date(row.Until),buttons.ToArray()));
        }
        foreach(var r in list.Blocks)
            items.Add(new("Relearning blocked · "+Date(r.Created),"Reference "+r.Id.ToString("N")[..8]+" · No retained wording.",
                Button(c,"Review release",()=>ReviewFact(c,r.Id,"release"))));
        Show(c,"Recently forgotten",items.Count==0 ? "No hidden memories or blocks in this space." :
            "Original notes or chats may still contain the words. Erased facts keep a matching block until you release it.",items);
    }

    private async Task ReviewFact(ReviewSession c,Guid id,string action)
    {
        var op=Guid.NewGuid();
        var review=await c.Api.ReviewMemoryAsync(c.State,id,op,action,null,c.Stop);
        var (title,warning,label)=action switch
        {
            "forget"=>("Forget this memory?","Hide immediately. ADA will erase this memory after 30 days if no other turns or changed dependencies need review. Surviving original chats and notes keep their own wording.","Hide now and erase after 30 days"),
            "erase"=>("Permanently erase?","Removes the fact, dependent records and each listed answer turn. The matching block remains. This cannot be undone.","Erase listed data"),
            "restore"=>("Restore this memory?","Restore the original dates and source. Other superseded facts stay superseded.","Confirm restore"),
            _=>("Allow learning again?","Remove this matching block. No deleted fact will be restored.","Release block")
        };
        string detail=string.Join("\n",review.Counts.OrderBy(x=>x.Key).Select(x=>x.Key.Replace('_',' ')+" · "+x.Value)
            .Concat(review.Affected).Concat(review.Blockers.Select(x=>"Needs review · "+x.Replace('_',' '))));
        if(action=="forget")detail=$"{review.Related} related records and turns excluded from recall. An exclusion lasts until restored or released.";
        var back=Button(c,"Recently forgotten",()=>ShowForgotten(c));
        var confirm=Button(c,label,async ()=>
        {
            var result=await c.Api.ReviewMemoryAsync(c.State,id,op,action,review,c.Stop);
            if(!Live(c))return;
            Clear();
            app.Memory.Facts.Clear();
            app.Memory.ClearOrigin();
            app.Finder.Close(restore:false);
            app.Checkup.Clear();
            app.Notice="Memory "+result.State+".";
            await app.Chat.SyncRemovedAsync(c.Api);
            if(!app.Locked && app.Api==c.Api && app.Page==Page.Memory)await app.Memory.LoadAsync();
        });
        Show(c,title,warning,[new(review.Label,detail,review.Blockers.Length>0?[back]:[confirm])]);
    }
}
