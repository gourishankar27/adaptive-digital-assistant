using Ada.Client;
using System.Windows.Threading;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task CustomBoard(ReviewSession c,Customs? data=null)
    {
        var page=data??await c.Api.CustomsAsync(c.State,c.Scope,c.Stop);
        var entries=new List<PanelItem>();
        foreach(var item in page.Items)
        {
            entries.Add(new(item.Topic+" · "+item.Style,item.Phrase+
                $"\nFades {DateTimeOffset.FromUnixTimeMilliseconds(item.Expires).ToLocalTime():d}. No actions or reminders.",
                Button(c,"Still welcome",async()=>await CustomBoard(c,await c.Api.CustomsAsync(c.State,c.Scope,c.Stop,"welcome",item))),
                Button(c,"Retire",()=>RetireCustom(c,item))));
        }
        foreach(var item in page.Suggestions)
            entries.Add(new("Review "+item.Topic+" "+item.Style,item.Phrase+"\nYour typed designation. Keep for 90 days in this space?",
                Button(c,"Keep custom",async()=>await CustomBoard(c,await c.Api.CustomsAsync(c.State,c.Scope,c.Stop,"keep",item)))));
        Show(c,"Shared customs","Try typing “My build joke is tiny boats follow the lamp.” or “My project ritual is three duck cheers.” in a normal chat with memory. Lowercase topic and phrase. Keep here to allow a callback in a light moment, at most once in five days.",entries);
        Watch(c,async()=>
        {
            var current=await c.Api.CustomsAsync(c.State,c.Scope,c.Stop);
            return current.Items.SequenceEqual(page.Items) && current.Suggestions.SequenceEqual(page.Suggestions);
        });
    }

    private Task RetireCustom(ReviewSession c,Tradition row)
    {
        Show(c,"Retire this custom?","Remove the kept phrase and its timing. ADA will stop callbacks for this topic and matching phrases. The source conversation stays.",
            [new(row.Topic,row.Phrase,Button(c,"Confirm retirement",async()=>await CustomBoard(c,await c.Api.CustomsAsync(c.State,c.Scope,c.Stop,"retire",row))),
                Button(c,"Keep as is",()=>CustomBoard(c)))]);
        return Task.CompletedTask;
    }

    internal async Task CallbackAsync(AdaApi api,FeatureState consent,Guid rid,Func<bool> current,CancellationToken stop)
    {
        if(Visible || !current() || consent.ScopeId is not Guid sid || !app.Mind.Enabled("customs",sid))return;
        using var timer=CancellationTokenSource.CreateLinkedTokenSource(stop,life.Token);
        timer.CancelAfter(TimeSpan.FromSeconds(5));
        try
        {
            var op=Guid.NewGuid();
            var selection=await api.CustomsAsync(consent,sid,timer.Token,"offer",request:rid,operation:op);
            if(!current()||Visible||timer.IsCancellationRequested||selection.Shown is not Guid id)return;
            await Start("customs",sid,async c=>
            {
                var entry=await api.DeliveryAsync(sid,rid,op,c.Stop);
                var item=(await api.CustomsAsync(c.State,c.Scope,c.Stop)).Items.SingleOrDefault(x=>x.Id==id);
                if(!Live(c)||!current()||item==null){if(Live(c))Clear();return;}
                Show(c,"Shared custom",item.Topic+" · "+item.Style,[new(item.Phrase,"",
                    Button(c,"Still welcome",async()=>
                    {
                        await api.CustomsAsync(c.State,c.Scope,c.Stop,"welcome",item);
                        if(Live(c))Clear();
                    }),Button(c,"Retire",()=>RetireCustom(c,item)))]);
                Watch(c,async()=>current() && (await api.CustomsAsync(c.State,c.Scope,c.Stop)).Items.Contains(item));
                await Dispatcher.Yield(DispatcherPriority.Render);
                if(current() && Live(c))await api.DecisionActionAsync(sid,entry,"rendered",consent,c.Stop);
            });
        }
        catch(OperationCanceledException){}
        catch(AdaException e){if(e.Failure==Failure.SignedOut && current())app.Failed(e);}
    }
}
