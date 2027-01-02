using Ada.Client;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    internal Task Direct(Guid id,LocalIntent intent)=>Start("commands",id,c=>CommandPreview(c,intent));
    private static string Duration(int seconds)=>TimeSpan.FromSeconds(seconds).ToString("c");
    private async Task<bool> CurrentGrant(ReviewSession c,string grant)
    {
        if(!Live(c))return false;
        var now=await c.Api.FeaturesAsync(c.Scope,c.Stop);
        if(Live(c) && now.Revision==c.State.Revision && now.Epoch==c.State.Epoch &&
           now.Features.Any(x=>x.Feature==grant && x.Effective))return true;
        if(Live(c))Show(c,"Review expired","Check access and issue the request again.",[]);
        return false;
    }
    private void Result(ReviewSession c,string note)
    {
        if(!Live(c))return;
        Clear();
        app.Notice=note;
    }

    private PanelButton CheckedAction(ReviewSession c,string name,Func<Task> run)
    {
        var consumed=false;
        return Button(c,name,async ()=>
        {
            if(consumed || !await CurrentGrant(c,"commands"))return;
            consumed=true;
            try {await run();}
            catch(OperationCanceledException) {if(Live(c))Result(c,"Outcome unknown. Check before repeating.");}
            catch(Exception e) when(e is not OutOfMemoryException)
            {
                if(e is AdaException {Failure:Failure.SignedOut} signedOut)app.Failed(signedOut);
                else Result(c,"No verified result. Check before repeating.");
            }
        });
    }

    private async Task CommandPreview(ReviewSession c,LocalIntent cmd)
    {
        var actions=app.Actions;
        if(cmd.Action=="notes")
        {
            var notes=await c.Api.RecentNotesAsync(c.Scope,c.Stop);
            if(Live(c))Show(c,"Your notes",notes.Length==0?"No notes in this space yet.":"Most recent in this space",
                notes.Select((n,i)=>new PanelItem($"Note {i+1}",n)).ToList());
            return;
        }
        if(cmd.Action=="note")
        {
            var id=Guid.NewGuid();
            Show(c,"Save a note?",app.Mind.Space?.Name??"Selected space",
                [new("New note",cmd.Text,CheckedAction(c,"Save this note",async ()=>
                {
                    await c.Api.SaveNoteAsync(c.Scope,id,cmd.Text,c.Stop);
                    Result(c,"Note saved in this space.");
                }))]);
            return;
        }
        if(cmd.Family=="mode")
        {
            var before=await c.Api.ModeAsync(c.Scope,c.Stop);
            if(cmd.Action is "quiet-for" or "quiet-until" or "quiet-stop")
            {
                var now=DateTimeOffset.Now;
                var due=now.AddMinutes(cmd.Size);
                if(cmd.Action=="quiet-until")
                {
                    var local=now.LocalDateTime.Date.AddMinutes(cmd.Size);
                    if(local<=now.LocalDateTime)local=local.AddDays(1);
                    if(TimeZoneInfo.Local.IsInvalidTime(local)||TimeZoneInfo.Local.IsAmbiguousTime(local))
                    {Result(c,"The clock changes then. Try a duration instead.");return;}
                    due=new DateTimeOffset(local);
                }
                var stop=cmd.Action=="quiet-stop";
                var detail=stop?"End this temporary pause. Other quiet settings stay in place.":$"Hold outreach until {due.LocalDateTime:g} on all devices.";
                Show(c,"Quiet time",detail,[new("Shared by your devices","Your usual quiet hours stay the same.",
                    CheckedAction(c,stop?"End quiet time":"Start quiet time",async ()=>
                    {
                        int minutes=stop?0:cmd.Action=="quiet-for"?cmd.Size:(int)Math.Ceiling((due-DateTimeOffset.Now).TotalMinutes);
                        if(!stop && minutes is <=0 or >1440){Result(c,"That time is no longer available.");return;}
                        var end=await c.Api.QuietWindowAsync(before,minutes,c.Stop);
                        Result(c,stop?"Temporary quiet time ended.":$"Quiet until {DateTimeOffset.FromUnixTimeMilliseconds(end).LocalDateTime:g}.");
                    }))]);
                return;
            }
            var description=cmd.Action switch
            {
                "focus"=>cmd.Size==0?"End focus":$"Focus for {cmd.Size} minutes",
                "quiet"=>"Pause outreach","unquiet"=>"Resume outreach",_=>"Switch to "+cmd.Action+" mode"
            };
            Show(c,"Change shared settings?",description+" on all devices.",
                [new("Current mode",before.Selected,CheckedAction(c,"Apply shared change",async ()=>
                {
                    var updated=cmd.Action switch
                    {
                        "focus"=>await c.Api.FocusAsync(before,cmd.Size,c.Stop),
                        "quiet" or "unquiet"=>await c.Api.QuietAsync(before,cmd.Action=="quiet",c.Stop),
                        _=>await c.Api.SetModeAsync(before,cmd.Action,c.Stop)
                    };
                    var after=await c.Api.ModeAsync(c.Scope,c.Stop);
                    var same=updated.Revision==after.Revision && (cmd.Action switch
                    {
                        "focus"=>(cmd.Size==0)==(after.FocusUntil==0),
                        "quiet" or "unquiet"=>after.Paused==(cmd.Action=="quiet"),
                        _=>after.Selected==cmd.Action
                    });
                    Result(c,same?"Verified · "+description:"The shared setting changed. Check Today.");
                }))]);
            return;
        }
        if(cmd.Family=="sound")
        {
            var sound=actions.Output;
            var old=sound.Read();
            var level=cmd.Action switch
            {
                "level"=>cmd.Size,"volume up"=>Math.Min(old.Level+5,100),
                "volume down"=>Math.Max(old.Level-5,0),_=>old.Level
            };
            var mute=cmd.Action switch{"mute"=>true,"unmute"=>false,_=>old.Muted};
            Show(c,"Windows output",$"Default speakers · {old.Level}% to {level}% · {(mute?"muted":"sound on")}",
                [new("System volume","Applies to all apps on this output.",CheckedAction(c,"Apply volume",()=>
                {
                    Result(c,SoundControl.Change(sound,old,level,mute)?"Volume verified.":"Output changed or unavailable.");
                    return Task.CompletedTask;
                }))]);
            return;
        }
        if(cmd.Family=="timer"){PlanTimer(c,cmd,null);return;}
        List<PanelItem> rows=[];
        if(cmd.Family=="remaining" || cmd.Action is "choose" or "choose-pause")
        {
            if(cmd.Action!="choose-pause") foreach(var x in actions.Book(c.Scope).List(DesktopActions.Now,DesktopActions.Tick))
            {
                var timer=x.Timer;
                if(cmd.Text!="" && timer.Name!=cmd.Text)continue;
                rows.Add(new(timer.Name==""?"Timer":timer.Name,Duration(x.Seconds),
                    CheckedAction(c,"Cancel this timer",()=>
                    {
                        Result(c,actions.Book(c.Scope).Remove(timer.Id)?"Timer cancelled.":"No longer pending.");
                        return Task.CompletedTask;
                    })));
            }
            if(cmd.Family=="remaining")
            {
                Show(c,"Timers",rows.Count>0?"Remaining on this PC":"No matching timers.",rows);
                return;
            }
            if(app.Reader.Playing)rows.Add(new("ADA reading","Speech only",Button(c,"Stop reading",()=>
            {
                app.Reader.Stop();Result(c,"Reading stopped.");return Task.CompletedTask;
            })));
            cmd=new("transport",cmd.Action=="choose-pause"?"pause":"stop");
        }
        using var deadline=CancellationTokenSource.CreateLinkedTokenSource(c.Stop);
        deadline.CancelAfter(4000);
        Playing[] playing;
        try { playing=await actions.Players.Items(deadline.Token); }
        catch(Exception e) when(e is not OutOfMemoryException){playing=[];}
        foreach(var item in playing)
        {
            var position=item.Position is int time?Duration(time):"Position unavailable";
            var details=position+(item.Running?" · playing":" · inactive");
            if(cmd.Family=="position"){rows.Add(new(item.Display,details));continue;}
            if(cmd.Family=="later")
            {
                rows.Add(new(item.Display,details,Button(c,"Choose this recording",()=>
                {
                    PlanTimer(c,cmd,item);
                    return Task.CompletedTask;
                })));
                continue;
            }
            var action=cmd.Action;
            int seconds=0;
            if(cmd.Family=="seek")
            {
                if(item.Position is not int now || item.Duration is not int end || !item.CanSeek)
                {
                    rows.Add(new(item.Display,"Seeking is unavailable."));continue;
                }
                action="seek";
                seconds=cmd.Action=="absolute"?cmd.Size:Math.Max(0,now+cmd.Size);
                if(seconds>end){rows.Add(new(item.Display,"Beyond the end of this item."));continue;}
            }
            var label=action=="seek"?"Seek to "+Duration(seconds):action[0].ToString().ToUpperInvariant()+action[1..];
            rows.Add(new(item.Display,details,CheckedAction(c,label,async ()=>
            {
                if(app.Listener.On || app.Input.Busy || app.Reader.Playing){Result(c,"Finish voice activity first.");return;}
                app.Wake.Interrupt();
                var applied=await actions.Players.Apply(item,action,seconds,c.Stop);
                if(applied && item.LocalFile!=null)app.Recordings.MonitorPlaces();
                Result(c,applied?"Playback change verified.":"Unverified. Check the player before trying again.");
            })));
        }
        Show(c,"Playback",rows.Count==0?"No verifiable player or pending timer.":"Check the target before changing it.",rows);
    }

    private void PlanTimer(ReviewSession c,LocalIntent cmd,Playing? item)
    {
        var now=DateTimeOffset.Now;
        var seconds=cmd.Size;
        if(cmd.Action=="at")
        {
            var due=now.LocalDateTime.Date.AddMinutes(cmd.Size);
            if(due<=now.LocalDateTime)due=due.AddDays(1);
            if(TimeZoneInfo.Local.IsInvalidTime(due)||TimeZoneInfo.Local.IsAmbiguousTime(due))
            {Result(c,"The clock changes then. Use an elapsed duration.");return;}
            seconds=(int)Math.Ceiling((new DateTimeOffset(due)-now).TotalSeconds);
        }
        if(cmd.Action=="end")
        {
            if(item is {LocalFile:not null} && app.Recordings.Last?.Key==item.Key)
            {
                Show(c,"Stop after this item",item.Display,[new("ADA local","End the queue after this recording.",
                    CheckedAction(c,"End queue here",async ()=>
                    {
                        if(!await CurrentGrant(c,"music"))return;
                        var same=await app.Actions.Players.Find(item,c.Stop);
                        Result(c,same!=null && app.Recordings.EndHere(item)?"Queue ends after this recording.":"The recording changed.");
                    }))]);
                return;
            }
            if(item is not {Position:int at,Duration:int end,Running:true} || end<=at+1)
            {Result(c,"The player has no reliable end time.");return;}
            seconds=end-at-1;
        }
        if(seconds is <=0 or >432000){Result(c,"Choose a shorter timer.");return;}
        var id=Guid.NewGuid();
        if(item==null)
        {
            var name=cmd.Text==""?"Timer":cmd.Text;
            var book=app.Actions.Book(c.Scope);
            if(!Live(c) || !book.Add(id,name,DesktopActions.Now,DesktopActions.Tick,seconds))
            {Result(c,"Unable to start the timer.");return;}
            Show(c,name,"Timer started · "+Duration(seconds),[
                new("Ends at "+now.AddSeconds(seconds).ToString("T"),"On this laptop",
                    CheckedAction(c,"Undo timer",()=>
                    {
                        Result(c,book.Remove(id)?"Timer cancelled.":"This timer already ended.");
                        return Task.CompletedTask;
                    }))]);
            return;
        }
        var summary="Pause this recording only · "+item.Display;
        var label=cmd.Text==""?"Sleep timer":cmd.Text;
        Show(c,label,summary,[new(Duration(seconds),cmd.Action=="at"?"Next occurrence at "+now.AddSeconds(seconds).ToString("g"):
            cmd.Action=="end"?"Near its current end. Seeking may change timing.":"From confirmation.",
            CheckedAction(c,"Start this timer",async ()=>
            {
                if(item!=null && await app.Actions.Players.Find(item,c.Stop) is not {Running:true})
                {Result(c,"The player changed. No timer started.");return;}
                if(!Live(c))return;
                int length=seconds;
                if(cmd.Action is "at" or "end")length-=(int)(DateTimeOffset.Now-now).TotalSeconds;
                if(length<=0){Result(c,"The deadline passed.");return;}
                var added=app.Actions.Book(c.Scope).Add(id,label,DesktopActions.Now,DesktopActions.Tick,length,item?.Key);
                Result(c,added?"Timer started · "+Duration(length):"Already started.");
            }))]);
    }
}
