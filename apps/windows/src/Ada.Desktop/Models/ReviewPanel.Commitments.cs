using Ada.Client;
using System.Windows.Threading;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Owed(ReviewSession c,PromisePage? updated=null)
    {
        var page=updated??await c.Api.OwedAsync(c.State,c.Scope,c.Stop);
        if(!Live(c))return;
        var items=new List<PanelItem>();
        foreach(var group in page.Items.GroupBy(r=>r.State switch
            {"missed"=>"Overdue","completed"=>"Completed","unsupported" or "changed"=>"Needs attention",_=>"Open"}))
        {
            items.Add(new(group.Key,group.Count()==1?"1 commitment":group.Count()+" commitments"));
            foreach(var row in group)
            {
                async Task Act(string action,Guid? target=null)
                {
                    var result=await c.Api.OwedAsync(c.State,c.Scope,c.Stop,action,row,target);
                    if(Live(c))await Owed(c,result);
                }
                var buttons=new List<PanelButton>();
                if(row.Capability=="reminder" && row.CanAccept)
                    buttons.Add(Button(c,"Accept offer only",()=>Act("accept")));
                if(row.Capability=="reminder" && row.State=="accepted")
                    buttons.Add(Button(c,"Review one reminder",async()=>
                    {
                        if(!app.Mind.Enabled("scheduling",c.Scope)){app.Notice="Turn on reminder review in Mind first.";return;}
                        await app.Schedules.DraftAsync(c.Scope,"",()=>Live(c),row);
                        if(Live(c) && app.Schedules.IsOpen)Clear();
                    }));
                if(row.Capability=="followup" && row.CanAccept)
                    buttons.Add(Button(c,"Choose invitation",async()=>
                    {
                        var next=await c.Api.FollowPageAsync(c.Scope,c.Stop);
                        Show(c,"Link an invitation","Only accepting a later invitation can close this commitment.",
                            next.Items.Where(p=>p.Status=="waiting")
                            .Select(p=>new PanelItem(p.Category,Date(p.Earliest),Button(c,"Link this follow-up",()=>Act("accept",p.Id)))));
                    }));
                if(row.Capability=="study" && row.CanAccept)
                    buttons.Add(Button(c,"Choose study plan",async()=>
                    {
                        var plans=await c.Api.StudyPlansAsync(c.State,c.Scope,c.Stop);
                        Show(c,"Link a study plan","Only a future verified result on an approved plan can close this commitment. This does not run a step.",
                            plans.Items.Where(p=>!p.Paused && p.Stage is "predict" or "read" or "exam")
                            .Select(p=>new PanelItem(PlanName(p),p.Stage,Button(c,"Link this plan",()=>Act("accept",p.Id)))));
                    }));
                if(row.Capability=="memory_test" && row.CanAccept)
                    buttons.Add(Button(c,"Choose recall check",async()=>
                    {
                        var tests=await c.Api.TrialsAsync(c.State,c.Scope,c.Stop);
                        Show(c,"Link a recall check",tests.Items.Length==0?"Choose Test recall on a fact first.":
                            "The next verified result for this question can close the commitment. No test runs from this action.",
                            tests.Items.Select(x=>new PanelItem(x.Question,x.Expected,Button(c,"Link this check",()=>Act("accept",x.Id)))));
                    }));
                if(row.CanWithdraw)buttons.Add(Button(c,"You don't need to",()=>Act("withdraw")));
                string when=row.Deadline is long end?" · by "+Date(end):" · no exact deadline";
                string proof=row.Proof is Guid outcome?"\nVerified outcome · "+outcome:"";
                items.Add(new(row.State+" · "+row.Quote,Date(row.Created)+when+"\n"+row.Reason+proof,buttons.ToArray()));
            }
        }
        Show(c,"ADA owes you",page.Items.Length==0?"No open or completed offers in this space.":
            "Accepting an offer does not schedule it. Cancel active reminders in the reminder editor.",items);
    }

    internal async Task<bool> CorrectPromiseAsync(AdaApi api,FeatureState consent,Guid request,Func<bool> current,CancellationToken stop)
    {
        if(Visible || !current() || consent.ScopeId is not Guid sid || !app.Mind.Enabled("own_promises",sid))return false;
        using var timeout=CancellationTokenSource.CreateLinkedTokenSource(stop,life.Token);
        timeout.CancelAfter(TimeSpan.FromSeconds(3));
        try
        {
            var op=Guid.NewGuid();
            var correction=await api.CorrectPromiseAsync(consent,sid,request,op,timeout.Token);
            if(string.IsNullOrWhiteSpace(correction.Notice) || !current() || Visible || timeout.IsCancellationRequested)return false;
            await Start("own_promises",sid,async c=>
            {
                var decision=await api.DeliveryAsync(sid,request,op,c.Stop);
                if(!Live(c) || !current()){if(Live(c))Clear();return;}
                Show(c,"A correction",correction.Notice,[new("Review the original offer","See ADA owes you in Today.")]);
                await Dispatcher.Yield(DispatcherPriority.Render);
                if(Live(c) && current())await api.DecisionActionAsync(sid,decision,"rendered",consent,c.Stop);
            });
            return true;
        }
        catch(OperationCanceledException){return false;}
        catch(AdaException e){if(e.Failure==Failure.SignedOut && current())app.Failed(e);return false;}
    }
}
