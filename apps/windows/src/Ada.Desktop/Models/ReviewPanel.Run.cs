using Ada.Client;
using Ada.Desktop.Shell;
using Ada.Desktop.Voice;
using System.Diagnostics;
using System.IO;
using System.Windows;

namespace Ada.Desktop.Models;

public sealed partial class ReaderModel
{
    internal async Task<bool> RoutineSpeech(string text,CancellationToken stop)
    {
        if(Playing || app.Locked || app.Input.Busy || app.Listener.On || !Installed ||
            app.Fixture!=null || app.Temporary)return false;
        var words=SpokenText.From(text);
        if(string.IsNullOrWhiteSpace(words))return false;
        stop.ThrowIfCancellationRequested();
        using var mine=turn=CancellationTokenSource.CreateLinkedTokenSource(stop);
        app.Wake.Interrupt();
        app.Recordings.Silence();
        Raise(nameof(Playing));
        try
        {
            var task=PlayAfter(player,app.Breeze.Voice??voice,new SentenceReader(words,false),mine.Token);
            player=Released(task);
            await task;
            return turn==mine && !mine.IsCancellationRequested;
        }
        finally {if(turn==mine)Stop();}
    }
}

public sealed partial class ReviewPanel
{
    private Vault<RoutineBook>? activeStorage;
    private Func<Task>? withdraw;
    private bool Foreground=>!app.Locked && (app.Fixture!=null ||
        Application.Current?.Windows.OfType<Window>().Any(w=>w.IsActive && w.IsVisible)==true);

    private void StopRoutine()
    {
        var active=running;
        var storage=activeStorage;
        var dismiss=withdraw;
        running=null;activeStorage=null;withdraw=null;
        if(dismiss!=null)_=dismiss();
        if(active==null || storage==null)return;
        try
        {
            if(storage.Load() is {} data && data.Logs.Any(active.Matches))storage.Save(data.Keep(active.Interrupted()));
        }
        catch(Exception ex) when(ex is not OutOfMemoryException)
        {
            // The prior durable pending receipt is read as unknown on recovery.
        }
    }

    private async Task BeginRoutine(ReviewSession c,Routine item)
    {
        if(!await CurrentGrant(c,"routines") || !await AppsCurrent(c,item) || !Live(c))
        {if(Live(c))Result(c,"Review permissions or replace an expired enrollment.");return;}
        var book=ReadRoutines(c.Scope);
        var run=book.Begin(item);
        var storage=Routines(c.Scope);
        storage.Save(book.Keep(run));
        activeStorage=storage;
        running=run;
        await NextStep(c,run,"");
    }

    private void Persist(RoutineRun before,RoutineRun after)
    {
        if(before!=running || activeStorage is not {} store || store.Load() is not {} book ||
            !book.Logs.Any(before.Matches) || !book.Entries.Any(before.Frozen.Same))throw new InvalidDataException();
        store.Save(book.Keep(after));
        running=after;
    }

    private async Task NextStep(ReviewSession c,RoutineRun run,string message,List<PanelItem>? previous=null)
    {
        if(!Live(c) || running!=run)return;
        var index=run.Cursor;
        if(index<0 || run.Results[index].State!="next")
        {
            running=null;activeStorage=null;
            Raise(nameof(CloseText));
            if(previous==null && message==""){await Receipt(c,run);return;}
            var finalRows=previous??[];
            finalRows.Insert(0,new(Outcome(run),message,Button(c,"View receipt",()=>Receipt(c,run))));
            Show(c,"Routine result","Output stays on this screen. Inspect the receipt before a new run.",finalRows);
            return;
        }
        var step=run.Frozen.Steps[index];
        var rows=previous??[];
        ModePanel? mode=null;
        if(step.Intent?.Family=="mode")mode=await c.Api.ModeAsync(c.Scope,c.Stop);
        var effect=step.Kind switch
        {
            "web"=>"Sends this address to the default browser. The page may use your sign-in. Confirm the outcome separately.",
            "app"=>"Request this currently enrolled target from the Windows helper. It may require a separate review.",
            "speech"=>"Play these words aloud using your selected voice.",
            "question"=>"Send only the question to the configured model. Reply is display only.",
            _ when mode!=null=>"Change shared settings on all devices. Current mode · "+mode.Selected,
            _=>"No later step will run without a new click."
        };
        rows.Insert(0,new(step.Caption,effect,Button(c,"Confirm step",()=>PerformStep(c,run,mode))));
        Show(c,"Run "+run.Frozen.Name,$"Step {index+1} of {run.Results.Length}. "+message,rows);
    }

    private async Task PerformStep(ReviewSession c,RoutineRun run,ModePanel? mode)
    {
        if(!Live(c) || running!=run || !Foreground || !await CurrentGrant(c,"routines") || !Foreground)
        {if(Live(c))Result(c,"Keep the unlocked window in front and check permissions.");return;}
        int index=run.Cursor;
        var step=run.Frozen.Steps[index];
        var pending=run.Claim(index);
        Persist(run,pending);
        Show(c,"Working on step "+(index+1),step.Caption,[new("Stop routine","Completed steps stay recorded.")]);
        try
        {
            if(!step.Valid)throw new InvalidDataException();
            var detail="";
            var state="done";
            List<PanelItem>? output=null;
            switch(step.Kind)
            {
                case "app":
                    await StartStation(c,pending,step);
                    return;
                case "web":
                    if(app.Fixture!=null || app.Temporary)state="failed";
                    else
                    {
                        using var process=Process.Start(new ProcessStartInfo(step.Value){UseShellExecute=true});
                        state="unknown";
                        detail="Browser open requested. Check the destination before any new run.";
                    }
                    break;
                case "speech":
                    if(!await app.Reader.RoutineSpeech(step.Value,c.Stop))state="unknown";
                    break;
                case "wait":
                    var timer=Stopwatch.StartNew();
                    var length=TimeSpan.FromSeconds(int.Parse(step.Value));
                    while(timer.Elapsed<length)
                    {
                        await Task.Delay(Math.Clamp((int)(length-timer.Elapsed).TotalMilliseconds,1,5000),c.Stop);
                        if(!await CurrentGrant(c,"routines")){if(Live(c))Result(c,"Routine permission changed.");return;}
                    }
                    break;
                case "question":
                    output=[new("Answer · no action",await c.Api.RoutineQuestionAsync(c.Scope,c.State,step.Value,c.Stop))];
                    break;
                case "memory":
                    var facts=(await c.Api.ClaimsAsync(c.Scope,c.Stop)).Where(x=>x.Status=="active").ToArray();
                    output=facts.Select(x=>new PanelItem(x.Subject+" · "+x.Predicate,x.Value)).ToList();
                    if(output.Count==0)output.Add(new("Memory","No active memories in this space."));
                    Watch(c,async ()=>facts.Select(x=>x.Id).Order().SequenceEqual((await c.Api.ClaimsAsync(c.Scope,c.Stop))
                        .Where(x=>x.Status=="active").Select(x=>x.Id).Order()));
                    break;
                case "command" when step.Intent is {Family:"clock"} clock:
                    detail=clock.Action=="time"?DateTime.Now.ToLongTimeString():DateTime.Now.ToLongDateString();
                    break;
                case "command" when step.Intent is {Family:"mode"} cmd && mode!=null:
                    if(!await CurrentGrant(c,"commands") || !Foreground || await c.Api.ModeAsync(c.Scope,c.Stop)!=mode || !Foreground)
                        state="failed";
                    else
                    {
                        var changed=cmd.Action=="focus"?await c.Api.FocusAsync(mode,cmd.Size,c.Stop):
                            await c.Api.SetModeAsync(mode,cmd.Action,c.Stop);
                        var after=await c.Api.ModeAsync(c.Scope,c.Stop);
                        if(after.Revision!=changed.Revision || (cmd.Action=="focus"?after.FocusUntil<=DateTimeOffset.UtcNow.ToUnixTimeMilliseconds():
                            after.Selected!=cmd.Action))state="unknown";
                    }
                    break;
                default:state="failed";break;
            }
            if(!Live(c) || running!=pending)return;
            if(!await CurrentGrant(c,"routines")){if(Live(c))Result(c,"Review permissions.");return;}
            await FinishStep(c,pending,state,detail,output);
        }
        catch(Exception ex) when(ex is not OutOfMemoryException)
        {
            if(Live(c) && running==pending)
                await FinishStep(c,pending,"unknown","Stopped. Check the outcome before running anything again.");
            else if(Live(c))Result(c,"Routine stopped. Reopen the receipt.");
            if(ex is AdaException {Failure:Failure.SignedOut} signedOut)app.Failed(signedOut);
        }
    }

    private async Task FinishStep(ReviewSession c,RoutineRun pending,string state,string detail,List<PanelItem>? output=null)
    {
        if(!Live(c) || running!=pending)return;
        var completed=pending.Finish(pending.Cursor,state);
        if(state!="done")completed=completed.Interrupted();
        Persist(pending,completed);
        await NextStep(c,completed,detail,output);
    }

    private async Task StartStation(ReviewSession c,RoutineRun run,RoutineStep step)
    {
        var grant=await c.Api.EnrolledAsync(c.Scope,c.Stop);
        if(!Live(c) || !Foreground || !grant.Online || !step.Available(grant.GrantId,grant.Actions) ||
            (step.Value=="workspace" && !grant.PrivateDisplay))
        {await FinishStep(c,run,"failed","Re-enroll and review this step.");return;}
        var op=run.Results[run.Cursor].Operation;
        withdraw=async ()=>
        {
            try
            {
                using var limit=new CancellationTokenSource(TimeSpan.FromSeconds(3));
                await c.Api.DismissStationAsync(c.Scope,op,limit.Token);
            }
            catch(Exception ex) when(ex is not OutOfMemoryException){}
        };
        await c.Api.RequestStationAsync(c.Scope,op,grant,step.Value,c.Stop);
        await WaitForStation(c,run,step,op,true);
    }

    private async Task WaitForStation(ReviewSession c,RoutineRun run,RoutineStep step,Guid op,bool mayApprove)
    {
        try
        {
            var timer=Stopwatch.StartNew();
            while(timer.Elapsed<TimeSpan.FromSeconds(25))
            {
                await Task.Delay(350,c.Stop);
                if(!await CurrentGrant(c,"routines"))break;
                var status=await c.Api.CheckStationAsync(c.Scope,op,c.Stop);
                if(!Live(c) || running!=run)return;
                if(status.State is "completed" or "failed" or "declined" or "unknown")
                {
                    withdraw=null;
                    var result=status.State switch{"completed"=>"done","unknown"=>"unknown",_=>"failed"};
                    await FinishStep(c,run,result,"Station · "+status.State);
                    return;
                }
                if(status.Preview is not {} preview)continue;
                if(!mayApprove || preview.Action!=step.Value)break;
                Show(c,"Windows approval","Check this enrolled target and its current version.",
                    [new(preview.Target,preview.Effects+" · "+preview.Version,Button(c,"Approve this target",async ()=>
                    {
                        if(!Live(c) || running!=run || !Foreground || !await CurrentGrant(c,"routines") ||
                            !await AppsCurrent(c,run.Frozen) || !Foreground || !Live(c))
                        {if(Live(c))Result(c,"Approval expired.");return;}
                        try
                        {
                            await c.Api.ApproveStationAsync(c.Scope,op,step.Grant!.Value,preview,c.Stop);
                            await WaitForStation(c,run,step,op,false);
                        }
                        catch(Exception error) when(error is not OutOfMemoryException)
                        {if(Live(c))Result(c,"Approval outcome unknown. Check the receipt.");}
                    }))]);
                return;
            }
        }
        catch(Exception error) when(error is not OutOfMemoryException)
        {
            if(error is AdaException {Failure:Failure.SignedOut} signedOut)app.Failed(signedOut);
        }
        if(Live(c))Result(c,"No verified station outcome. Review the receipt.");
    }
}
