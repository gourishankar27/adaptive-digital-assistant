using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Changes(ReviewSession c,DateOnly? date,int offset)
    {
        var chat=opened==Page.Chat ? app.Chat.Selected?.Id : null;
        if(opened==Page.Chat && chat==null){ Clear();app.Notice="Open a saved conversation first.";return; }
        var page=await c.Api.ChangesAsync(c.State,c.Scope,chat,date,offset,c.Stop);
        if(!Live(c) || chat!=null && chat!=app.Chat.Selected?.Id)return;
        var day=DateOnly.ParseExact(page.Day,"yyyy-MM-dd",System.Globalization.CultureInfo.InvariantCulture);
        var items=new List<PanelItem>();
        List<PanelButton> nav=[];
        if(chat==null)
        {
            if(day.Year>1970)nav.Add(Button(c,"Previous day",()=>Changes(c,day.AddDays(-1),0)));
            nav.Add(Button(c,"Today",()=>Changes(c,null,0)));
            if(day.Year<9998)nav.Add(Button(c,"Next day",()=>Changes(c,day.AddDays(1),0)));
        }
        if(offset>0)nav.Add(Button(c,"Previous page",()=>Changes(c,day,offset-40)));
        if(offset+page.Items.Length<page.Total)nav.Add(Button(c,"Next page",()=>Changes(c,day,offset+40)));
        items.Add(new(chat==null ? page.Day+" · "+page.Zone:"From this conversation",page.Total==0?"No changes recorded.":
            $"{offset+1}–{offset+page.Items.Length} of {page.Total} changes",nav.ToArray()));
        foreach(var item in page.Items)
        {
            var title=Date(item.At)+" · "+item.Actor+" · "+item.Cause+" · "+item.TargetKind.Replace('_',' ');
            if(item.Previous!=null)title+=$" · revision {item.Previous} → {item.Following}";
            PanelButton[] options=item.Reversible ? [Button(c,"Review undo",()=>PreviewUndo(c,item,day,offset))] : [];
            items.Add(new(title,item.Detail,options));
        }
        Show(c,chat==null?"What changed":"Review this chat","Changes recorded since you enabled history. Later edits and unavailable sources are protected.",items);
    }

    private async Task PreviewUndo(ReviewSession c,MutationRow item,DateOnly day,int offset)
    {
        var op=Guid.NewGuid();
        var preview=await c.Api.UndoChangeAsync(c.State,c.Scope,item.Id,op,null,c.Stop);
        var affected=string.Join(" · ",preview.Affects.Select(kv=>kv.Value+" "+kv.Key.Replace('_',' ')));
        Show(c,"Undo this change?",preview.Reason,[new(item.Detail,affected,Button(c,"Back",()=>Changes(c,day,offset)),Button(c,"Confirm undo",async()=>
        {
            var after=await c.Api.UndoChangeAsync(c.State,c.Scope,item.Id,op,preview,c.Stop);
            if(!Live(c))return;
            Clear();
            app.Memory.Facts.Clear();
            app.Memory.ClearOrigin();
            app.Finder.Close(restore:false);
            app.Notice=after.Reason;
            await app.Chat.SyncRemovedAsync(c.Api);
            if(!app.Locked && app.Api==c.Api && app.Page==Page.Memory)await app.Memory.LoadAsync();
        }))]);
    }
}
