using Ada.Client;
using System.Windows.Threading;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    public Command Recall {get;}
    public bool CanRecall=>Available("recall");

    private async Task RecallFact(ReviewSession c,Guid k,RecallDetail? saved=null)
    {
        var current=saved??await c.Api.RecallAsync(c.State,c.Scope,k,c.Stop);
        var proof=await c.Api.SourceAgeAsync(c.State,c.Scope,k,c.Stop);
        if(!Live(c))return;
        PanelButton Action(string label,string action)=>Button(c,label,async()=>
        {
            var next=await c.Api.RecallAsync(c.State,c.Scope,k,c.Stop,current,action);
            if(Live(c))await RecallFact(c,k,next);
        });
        List<PanelButton> options=[];
        if(current.Pinned)options.Add(Action("Unpin","unpin"));
        else if(current.Sleeping)options.Add(Action("Wake","wake"));
        else
        {
            if(current.CanPin)options.Add(Action("Pin","pin"));
            if(app.Mind.Enabled("recall_sleep",c.Scope))options.Add(Action("Lower priority","sleep"));
        }
        var state=current.Pinned?"Pinned":current.Sleeping?"Lower priority":"Ordinary priority";
        Show(c,"Recall",$"{current.Count} of 12 pins · {current.Size} of 400 UTF-8 bytes. Direct questions keep their usual order.",
            [new(state+" · "+Heading(proof),Wording(proof),options.ToArray()),
             new("Independent uses",app.Mind.Enabled("recall_sleep",c.Scope)
               ? $"{current.Uses} verified references in 180 days, up to 100 shown. Model repetition does not count."
               : "Enable lower priority in Mind to track direct uses.")]);
    }

    internal async Task ConnectAfterAsync(AdaApi api,FeatureState consent,Guid rid,Func<bool> current,CancellationToken stop)
    {
        if(Visible || !current() || consent.ScopeId is not Guid sid || !app.Mind.Enabled("recall_link",sid))return;
        using var timeout=CancellationTokenSource.CreateLinkedTokenSource(stop,life.Token);
        timeout.CancelAfter(TimeSpan.FromSeconds(3));
        try
        {
            var op=Guid.NewGuid();
            var source=await api.RelatedAsync(consent,sid,rid,op,timeout.Token);
            if(source==null || !current() || Visible || timeout.IsCancellationRequested)return;
            await Start("recall_link",sid,async c=>
            {
                var key=await api.DeliveryAsync(sid,rid,op,c.Stop);
                if(!current() || !Live(c)){if(Live(c))Clear();return;}
                Show(c,"A possible connection","This separate memory shares a topic with your message.",
                    [new(Heading(source),Wording(source),Button(c,"Stop this topic",async()=>
                    {
                        await api.DecisionActionAsync(sid,key,"stop_topic",consent,c.Stop);
                        if(Live(c))Clear();
                    }))]);
                await Dispatcher.Yield(DispatcherPriority.Render);
                if(current() && Live(c))
                    await api.DecisionActionAsync(sid,key,"rendered",consent,c.Stop);
            });
        }
        catch(OperationCanceledException){}
        catch(AdaException e){if(e.Failure==Failure.SignedOut && current())app.Failed(e);}
    }
}
