using System.Windows.Threading;
using Ada.Desktop.Shell;
using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>One volatile, time-limited permission. No ambient sound, text or device name crosses the API.</summary>
public sealed class WakeModel : Observable
{
    private readonly AppModel app;
    private readonly IInputTools? tools;
    private readonly WakeProbe probe=new();
    private readonly DispatcherTimer watch=new(){Interval=TimeSpan.FromSeconds(1)};
    private readonly Queue<long> triggers=new();
    private CancellationTokenSource? capture;
    private bool checking,armed,review;
    private string state="Off",challenge="",question="";
    private Guid scope,conversation;
    private long until,verified,serial,lastOpen;

    internal Func<WakeSignals>? FixtureProbe {get;set;}
    internal Func<bool>? Open {get;set;}
    internal Func<bool>? SafeWindow {get;set;}
    internal Func<bool>? FixtureMode {get;set;}
    internal WakeModel(AppModel app,IInputTools? tools)
    {
        this.app=app;this.tools=tools;
        Arm=new Command(Start,()=>CanArm);
        Pause=new Command(PauseHour,()=>Requested);
        Off=new Command(Clear);
        Review=new Command(Ask,()=>CanReview);
        watch.Tick+=async (_,_)=>await Tick();
    }

    // This exact pinned decoder and gate passed the silent qualification in WakeBenchmark.
    // Qualify changes again before making them available outside a fixture.
    internal static bool Qualified=>true;
    public bool Enabled=>app.Mind.Enabled("desktop_wake",app.Mind.State?.ScopeId);
    public bool Available=>Enabled && (app.Fixture==null?Qualified:FixtureProbe!=null) &&
        tools!=null && app.Listener.Installed;
    public bool CanArm=>Available && !Requested && app.Chat.Selected is {} row && row.ScopeId==app.Mind.State?.ScopeId &&
        app.Chat.Draft.Length==0 && !app.Chat.Loading && !app.Busy;
    public bool Requested=>armed;
    public bool Active=>capture!=null;
    public string Status=>state;
    public string Readiness=>!Available?"Unavailable. Check the pinned local decoder and wake qualification.":
        !CanArm && !Requested?"Select an existing chat in this space and clear its draft.":"Say Hey Ada or Hello Ada. A match opens an editable draft.";
    public bool AllowReview {get=>review;set {if(!Requested)Set(ref review,value);}}
    public bool CanReview=>Requested && review && question!="" && challenge=="" && !Active && app.Page==Page.Chat &&
        app.Chat.Draft==question && WakePolicy.Ordinary(question) && !app.Chat.UseMemory &&
        !app.Preferences.ReadAloud && app.Chat.CanSend && !app.Chat.CheckDuplicate;
    public Command Arm {get;}
    public Command Pause {get;}
    public Command Off {get;}
    public Command Review {get;}

    private void Notify()
    {
        foreach(var name in new[]{nameof(Enabled),nameof(Available),nameof(Requested),nameof(Active),nameof(Status),
            nameof(CanArm),nameof(CanReview),nameof(Readiness),nameof(AllowReview)})Raise(name);
    }
    private void StatusOf(string message)
    {
        if(message==state)return;
        state=message;Raise(nameof(Status));
    }

    internal void ChatChanged()
    {
        if(armed && app.Chat.Selected?.Id!=conversation){Clear();return;}
        if(challenge!="" && app.Chat.UseMemory)Interrupt();
        if(armed && app.Chat.Draft!=question)
        {
            question="";
            if(Active)Interrupt();
        }
        Raise(nameof(CanReview));Raise(nameof(Readiness));
    }

    internal void Options()
    {
        if(!Enabled || armed && app.Mind.State?.ScopeId!=scope)Clear();
        else Notify();
    }

    private void Start()
    {
        if(!CanArm)return;
        scope=app.Chat.ScopeId!.Value;
        conversation=app.Chat.Selected!.Id;
        armed=true;
        state="Checking this session…";
        Notify();
        watch.Start();
        _=Tick();
    }

    internal void Clear()
    {
        watch.Stop();
        triggers.Clear();
        armed=review=false;
        question="";
        scope=conversation=Guid.Empty;
        until=0;
        Release("Off");
    }

    private void PauseHour()
    {
        until=Environment.TickCount64+3600000;
        Release("Paused for one hour");
    }

    internal void Release(string reason)
    {
        ++serial;
        var old=capture;
        capture=null;
        challenge="";
        verified=0;
        old?.Cancel();
        state=reason;
        Notify();
    }

    internal void Suspend()
    {
        if(armed)PauseHour();
    }

    internal void Interrupt()
    {
        if(!armed)return;
        lastOpen=Environment.TickCount64;
        Release("Paused during another audio activity");
    }

    private bool Safe()=>armed && Available && app.Chat.Selected?.Id==conversation && app.Chat.ScopeId==scope &&
        !app.Recordings.Active &&
        app.Mind.State?.ScopeId==scope && app.Page is Page.Chat or Page.Laptop && !app.Locked && app.Link==Link.Online &&
        !app.Chat.Loading && !app.Reader.Playing && !app.Listener.On && !app.Input.Busy && !app.Busy &&
        !app.Panel.Visible && !app.Schedules.Pending && !app.Schedules.IsOpen && !app.Review.Support &&
        !app.Follow.Visible && !app.Finder.IsOpen && SafeWindow?.Invoke()==true &&
        (challenge==""?app.Chat.Draft=="":app.Chat.Draft==question && app.Follow.Foreground?.Invoke()==true) &&
        Environment.TickCount64>=until && Environment.TickCount64-lastOpen>1800;

    private async Task<bool> Check(long version,bool force)
    {
        if(!Safe() || app.Api is not {} api || version!=serial)return false;
        using var timeout=new CancellationTokenSource(TimeSpan.FromSeconds(3));
        var stop=timeout.Token;
        if(force || Environment.TickCount64>=verified)
        {
            var current=await api.FeaturesAsync(scope,stop);
            if(version!=serial || current.ScopeId!=scope || current.Revision!=app.Mind.State?.Revision ||
                !current.Features.Any(f=>f.Feature=="desktop_wake" && f.Effective))return false;
            if(app.Fixture!=null)
            {
                if(FixtureMode?.Invoke()!=true)return false;
            }
            else if(!WakePolicy.Allows(await api.ModeAsync(scope,stop),DateTimeOffset.UtcNow))return false;
            if(version!=serial)return false;
            verified=Environment.TickCount64+5000;
        }
        var own=Active;
        var signal=app.Fixture!=null ? FixtureProbe?.Invoke()??default :
            await Task.Run(()=>probe.Read(app.Notices.Screen?.Accepting()==true,own),stop).WaitAsync(stop);
        return version==serial && signal.Good && app.Api==api && Safe();
    }

    internal async Task Tick()
    {
        if(checking || !armed || until>Environment.TickCount64)return;
        checking=true;
        var version=serial;
        try
        {
            if(!await Check(version,false))
            {
                if(serial==version && Active)Release("Paused · safety conditions changed");
                else if(serial==version && question=="")StatusOf("Paused · check power, mode, activity and sound");
                return;
            }
            if(capture is {} ongoing)ongoing.CancelAfter(5000);
            else _=Listen(version);
        }
        catch(Exception e) when(e is not OutOfMemoryException)
        {
            if(serial==version)Release("Paused · cannot verify this session");
        }
        finally {checking=false;}
    }

    private void Ask()
    {
        if(!CanReview || app.Follow.Foreground?.Invoke()!=true)return;
        string[] colors=["amber","red","green","blue","orange","gray","purple","pink","silver","gold"];
        string[] nouns=["garden","lantern","paper","window","forest","planet","river","apple","winter","table"];
        challenge="send "+colors[System.Security.Cryptography.RandomNumberGenerator.GetInt32(colors.Length)]+" "+
            nouns[System.Security.Cryptography.RandomNumberGenerator.GetInt32(nouns.Length)];
        Notify();
        _=Tick();
    }

    private async Task Listen(long version)
    {
        if(version!=serial || !Safe() || tools==null || Active)return;
        var verify=challenge!="";
        var expected=challenge;
        var preferred=tools.Preferred;
        using var mine=capture=new CancellationTokenSource(TimeSpan.FromSeconds(5));
        state=verify?"Mic on · say "+challenge:"Mic on · listening for Hey Ada or Hello Ada";
        Notify();
        IProgress<int> matched=new Progress<int>(_=>
        {
            if(mine==capture && !verify)StatusOf("Mic on · finish your question");
        });
        try
        {
            var result=await Task.Run(()=>WakeCapture.Run(tools,preferred,()=>matched.Report(1),mine.Token,verify));
            mine.Token.ThrowIfCancellationRequested();
            if(!await Check(version,true) || capture!=mine || tools.Preferred!=preferred || mine.IsCancellationRequested)return;
            capture=null;
            if(verify)
            {
                challenge="";
                if(CanReview && app.Follow.Foreground?.Invoke()==true && WakePolicy.Confirmed(result,expected))
                {
                    question="";
                    Clear();
                    app.Chat.Send.Execute(null);
                    return;
                }
                StatusOf("Review the draft and use Send");
                Notify();
                return;
            }
            long now=Environment.TickCount64;
            while(triggers.TryPeek(out var time) && now-time>120000)triggers.Dequeue();
            triggers.Enqueue(now);
            if(triggers.Count>=3) {PauseHour();return;}
            if(Open?.Invoke()!=true || app.Locked || !armed || app.Chat.Selected?.Id!=conversation || app.Chat.Draft!="")
            {
                Release("Paused · unlock and open the chat");
                return;
            }
            app.Page=Page.Chat;
            lastOpen=now;
            if(result.Length>0 && result.Length<=Ada.Client.AdaApi.MaxMessage && TalkFlow.Words(result))
            {
                app.Chat.WakeDraft(result);
                question=result;
            }
            state="Wake heard · review the draft or press the microphone";
            Notify();
        }
        catch(Exception e) when(e is not OutOfMemoryException)
        {
            if(version==serial)
            {
                PauseHour();
                StatusOf("Paused for one hour · input, decoder or load changed");
            }
        }
        finally
        {
            if(capture==mine)Release("Paused · check wake conditions");
        }
    }
}
