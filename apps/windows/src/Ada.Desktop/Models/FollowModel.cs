using Ada.Client;
using Ada.Desktop.Shell;
using System.Windows.Threading;

namespace Ada.Desktop.Models;

public sealed class FollowModel:Observable
{
    private const string Neutral="Is there time to talk?";
    private readonly AppModel app;
    private readonly DispatcherTimer expiry=new(){Interval=TimeSpan.FromSeconds(1)};
    private CancellationTokenSource life=new();
    private Guid? thread;
    private long deadline,nextCheck;
    private bool busy;
    private MessageRow? speech;
    private string question="";
    internal bool OwnSpace {get;set;}
    internal Func<bool>? Foreground {get;set;}
    internal Func<long?>? TestIdle {get;set;}
    internal bool TestQuiet {get;set;}
    public bool Visible=>thread.HasValue && !app.Locked;
    public bool Waiting=>Visible && question=="";
    public bool Opened=>Visible && !Waiting;
    public string Text=>Waiting?Neutral:question;
    public Command Choose {get;}

    internal FollowModel(AppModel app)
    {
        this.app=app;
        Choose=new Command(p=>Handle((string)p!),p=>p is string && !busy && Visible);
        app.PropertyChanged+=(_,e)=>
        {
            if(app.Locked || app.Link!=Link.Online || !app.Preferences.Notify)Clear(true);
        };
        app.Mind.PropertyChanged+=(_,e)=>
        {
            if(e.PropertyName==nameof(MindModel.Options) && !app.Mind.Enabled("followups",app.Chat.ScopeId))Clear(true);
        };
        app.Chat.PropertyChanged+=(_,e)=>
        {
            if(e.PropertyName==nameof(ChatModel.Selected))Clear(true);
            if(Visible && e.PropertyName==nameof(ChatModel.Draft) && app.Chat.Draft.Length!=0)Clear();
        };
        expiry.Tick+=async (_,_) =>
        {
            var now=Environment.TickCount64;
            if(now>=deadline || !Base())Clear(true);
            else if(now>=nextCheck && !busy)await Handle("active");
        };
    }

    private bool Base()=>!app.Locked && Foreground?.Invoke()==true && app.Link==Link.Online && app.Preferences.Notify
        && app.Notices.Screen?.Accepting()==true && app.Mind.Enabled("followups",app.Chat.ScopeId)
        && !app.Mind.Working && !app.Schedules.IsOpen && !app.Panel.Visible && !app.Listener.On
        && !app.Review.Support && !app.Review.Shown && !app.HasNotice && !app.Notices.Visible
        && !app.Chat.Loading && app.Chat.Draft.Length==0 && !app.Chat.Messages.Any(m=>m.IsWriting)
        && app.Mind.State?.PauseChoices==false;

    private async Task<FollowSignals?> Signals(CancellationToken stop)
    {
        if(!Base() || app.Reader.Playing || app.Status.Current.Active || app.Status.Current.Signal==Signal.Waiting)return null;
        bool test=app.Fixture!=null;
        var quiet=test?TestQuiet:await Task.Run(AttentionProbe.Quiet,stop).WaitAsync(TimeSpan.FromSeconds(2),stop);
        var age=test?TestIdle?.Invoke():AttentionProbe.Age();
        if(!quiet || age is not (>=0 and <=600000) || !Base() || app.Reader.Playing || app.Status.Current.Active)return null;
        return new(age.Value,true,true,true,false,false,false,false,false,false,false);
    }

    private void Notify()
    {
        Raise(nameof(Visible)); Raise(nameof(Waiting)); Raise(nameof(Opened)); Raise(nameof(Text));
    }

    internal void Clear(bool leaveRoom=false)
    {
        if(leaveRoom)OwnSpace=false;
        if(speech?.Reading==true)app.Reader.Stop();
        speech=null;
        if(!busy && !thread.HasValue)return;
        expiry.Stop();
        thread=null;question="";
        life.Cancel();life.Dispose();life=new();
        busy=false;
        Notify();
    }

    internal Task ObserveAsync(AdaApi api)=>!busy && !Visible && app.Api==api && Base()
        ? Handle("claim"):Task.CompletedTask;

    private async Task Handle(string action)
    {
        if(busy || app.Api is not {} api || app.Mind.State is not {ScopeId:Guid sid} state || sid!=app.Chat.ScopeId)return;
        if(action=="active" && speech?.Reading==true)return;
        busy=true;
        var token=life.Token;
        using var timeout=CancellationTokenSource.CreateLinkedTokenSource(token);
        timeout.CancelAfter(TimeSpan.FromSeconds(6));
        var ct=timeout.Token;
        bool Current()=>!ct.IsCancellationRequested && api==app.Api && Base() && app.Mind.State?.Revision==state.Revision;
        bool keep=false;
        try
        {
            if(speech?.Reading==true)app.Reader.Stop();
            var m=await api.ModeAsync(sid,ct);
            if(!Current() || m.Paused || !m.Enabled || !m.Notices || m.FocusUntil>0 || m.Effective is not ("home" or "work"))return;
            if(action is "later" or "not_this" or "answered")
            {
                await api.FollowAsync(state,m,action,ct,thread);
                return;
            }
            if(await Signals(ct) is not {} flags || !Current())return;
            var own=OwnSpace && m.Effective=="home";
            m=await api.FollowPresenceAsync(m,own,ct);
            if(!Current())return;
            if(action=="claim")
            {
                if(!app.Notices.CanInvite(sid))return;
                var op=Guid.NewGuid();
                var say=own && m.Speech && app.Reader.Installed && app.Fixture==null && (await api.FollowPageAsync(sid,ct)).Speak;
                var claimed=await api.FollowAsync(state,m,"claim",ct,op:op,signals:flags,speech:say);
                if(claimed.State!="claimed" || claimed.ItemId is not Guid key || !Current())return;
                if(await Signals(ct) is not {} rechecked || !Current() || !app.Notices.CanInvite(sid))return;
                var start=Environment.TickCount64;
                var result=await api.FollowAsync(state,m,"deliver",ct,key,claimed.LeaseId,op,rechecked,say);
                if(!Current() || result.State!="invited" || result.ItemId!=key || !app.Notices.CanInvite(sid)
                    || app.Listener.On || app.Reader.Playing || app.Status.Current.Active)return;
                thread=key; deadline=start+90000;
                if(say && OwnSpace && m.Effective=="home")
                    _=app.Reader.ReadAsync(speech=new MessageRow{Text=Neutral,Mine=false});
                expiry.Start();
            }
            else
            {
                var result=await api.FollowAsync(state,m,action,ct,thread,signals:flags);
                if(!Current() || result.ItemId!=thread || Environment.TickCount64>=deadline ||
                    result.State is not ("invited" or "open"))return;
                if(action=="yes")
                {
                    if(result.State!="open" || result.Question.Length==0)return;
                    question=result.Question;
                }
            }
            nextCheck=Environment.TickCount64+4000;
            keep=true;
            Notify();
        }
        catch(AdaException error)
        {
            if(!token.IsCancellationRequested && error.Failure==Failure.SignedOut)app.Failed(error);
            else if(!token.IsCancellationRequested && action is not ("claim" or "active"))
                app.Notice="I couldn't verify that choice. Check Follow-ups in Today.";
        }
        catch(Exception e) when(e is OperationCanceledException or TimeoutException){}
        finally
        {
            if(!token.IsCancellationRequested)
            {
                if(!keep)Clear();
                busy=false;
                System.Windows.Input.CommandManager.InvalidateRequerySuggested();
            }
        }
    }
}
