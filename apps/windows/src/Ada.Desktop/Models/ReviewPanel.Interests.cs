using Ada.Client;
using System.Windows.Threading;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Questions(ReviewSession c)
    {
        var p=await c.Api.QuestionPolicyAsync(c.Stop);
        var settings=p.Settings;
        var board=await c.Api.InterestsAsync(c.State,c.Scope,c.Stop);
        var entries=new List<PanelItem>();
        PanelButton Setting(string label,QuestionSettings next)=>Button(c,label,()=>
        {
            string Describe(QuestionSettings s)=>$"Questions {(s.Enabled?"on":"off")} · chat {s.ChatEnabled} · inbox {s.InboxEnabled} · {s.Frequency} · {s.Depth} · "+
                string.Join(", ",s.Topics.Select(x=>x.Key+" "+x.Value));
            Show(c,"Review question policy","Applies across devices. Changing this policy withdraws active drafts and pauses question schedules. No notifications.",[
                new("Current",Describe(settings)),new("After confirmation",Describe(next),Button(c,"Confirm question policy",async ()=>
                {await c.Api.SetQuestionsAsync(p,next,c.Stop);await Questions(c);}))]);
            return Task.CompletedTask;
        });
        var controls=new List<PanelButton>{Setting(settings.Enabled?"Disable questions":"Allow questions",settings with{Enabled=!settings.Enabled})};
        if(settings.Enabled)
        {
            controls.Add(Setting(settings.ChatEnabled?"Pause chat questions":"Allow chat questions",settings with{ChatEnabled=!settings.ChatEnabled}));
            foreach(var value in new[]{"rare","occasional","every_reply"}.Where(v=>v!=settings.Frequency))
                controls.Add(Setting("Consider "+value.Replace('_',' '),settings with{Frequency=value}));
            foreach(var topic in new[]{"interests","work","routines"})
            {
                var on=settings.Topics.GetValueOrDefault(topic)=="enabled";
                var values=new Dictionary<string,string>(settings.Topics){[topic]=on?"paused":"enabled"};
                controls.Add(Setting((on?"Pause ":"Allow ")+topic,settings with{Topics=values}));
            }
        }
        entries.AddRange(board.Items.Select(i=>InterestRow(c,i)));
        entries.Add(new("Existing question policy",settings.Enabled?"Current cadence · "+settings.Frequency.Replace('_',' '):"Off across devices",controls.ToArray()));
        Show(c,"Things I am curious about",board.Items.Length==0?"No current questions here. ADA can keep a question private or choose none.":
            "Quiet wins over a pin. Leaving a question unanswered never changes its weight.",entries);
        Watch(c,async ()=>(await c.Api.QuestionPolicyAsync(c.Stop)).Revision==p.Revision &&
            (await c.Api.InterestsAsync(c.State,c.Scope,c.Stop)).Items.SequenceEqual(board.Items));
    }
    private PanelItem InterestRow(ReviewSession c,Interest i)
    {
        PanelButton Choice(string label,string action)=>Button(c,label,async ()=>
        {
            await c.Api.InterestsAsync(c.State,c.Scope,c.Stop,action,i);
            if(app.Page==Page.Chat){if(Live(c))Clear();}
            else await Questions(c);
        });
        return new(i.Question,$"{i.Subject} · {i.Area} · {i.Why} · weight {i.Weight:0.###} · "+
            (i.Quiet?"quiet":i.AskedAt is long at?"offered "+Date(at):"private"),
            Choice("More","more"),Choice("Less","less"),Choice(i.Quiet?"Resume topic":"Quiet",i.Quiet?"resume":"quiet"),
            Choice(i.Pinned?"Unpin topic":"Pin topic",i.Pinned?"unpin":"pin"));
    }

    internal async Task AskAfterAsync(AdaApi api,FeatureState consent,Guid rid,Func<bool> current,CancellationToken stop)
    {
        if(Visible || !current() || consent.ScopeId is not Guid sid || !app.Mind.Enabled("curiosity_open",sid))return;
        using var timer=CancellationTokenSource.CreateLinkedTokenSource(stop,life.Token);
        timer.CancelAfter(TimeSpan.FromSeconds(6));
        try
        {
            var op=Guid.NewGuid();
            var result=await api.InterestsAsync(consent,sid,timer.Token,"consider",request:rid,op:op);
            if(!current() || Visible || timer.IsCancellationRequested || result.Asked is not Guid id)return;
            await Start("curiosity_open",sid,async c=>
            {
                var key=await api.DeliveryAsync(sid,rid,op,c.Stop);
                var fresh=await api.InterestsAsync(c.State,c.Scope,c.Stop);
                var question=fresh.Items.FirstOrDefault(x=>x.Id==id && !x.Quiet);
                if(!current()||!Live(c)||question==null){if(Live(c))Clear();return;}
                Show(c,"Something I wondered","Optional. Close to leave it unanswered.",[InterestRow(c,question)]);
                Watch(c,async ()=>current() && (await api.InterestsAsync(c.State,c.Scope,c.Stop)).Items.Contains(question));
                await Dispatcher.Yield(DispatcherPriority.Render);
                if(current() && Live(c))await api.DecisionActionAsync(sid,key,"rendered",consent,c.Stop);
            });
        }
        catch(OperationCanceledException){}
        catch(AdaException e){if(e.Failure==Failure.SignedOut && current())app.Failed(e);}
    }
}
