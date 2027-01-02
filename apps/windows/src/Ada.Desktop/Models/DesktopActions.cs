using System.IO;
using System.Windows.Threading;
using Ada.Desktop.Shell;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class AppModel
{
    internal string? TestStorage {get;set;}
    internal Vault<T> Store<T>(string purpose,Guid scope) where T:class
    {
        if(Link!=Link.Online || Locked || Api?.Session.Owner is not {} owner || Server==null)
            throw new InvalidOperationException();
        var folder=Fixture==null && !file.Transient ? file.Folder:TestStorage??throw new InvalidOperationException();
        return new Vault<T>(folder,purpose,Server.Text,owner.Id,scope);
    }
    internal DesktopActions Actions {get;}
}

internal sealed partial class DesktopActions
{
    private readonly AppModel app;
    private readonly DispatcherTimer clock=new(){Interval=TimeSpan.FromSeconds(1)};
    private Guid? space;
    private Deadlines? stored;
    private bool ticking;
    private long nextPermission;
    private CancellationTokenSource life=new();
    private readonly List<(string Key,Func<string,LocalIntent?> Read,Func<Guid,LocalIntent,Task> Run)> handlers=[];
    internal void Register(string key,Func<string,LocalIntent?> read,Func<Guid,LocalIntent,Task> run)=>handlers.Add((key,read,run));
    internal Transport Players {get;set;}
    internal ISound Output {get;set;}
    internal static long Now=>DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
    internal static long Tick=>Environment.TickCount64;
    internal bool Allowed(Guid sid)=>app.Mind.Enabled("commands",sid);

    internal DesktopActions(AppModel app)
    {
        this.app=app;
        var fixture=app.Fixture!=null;
        Players=new(fixture?new Unsupported():new WindowsPlayer());
        Output=fixture?new Unsupported():new WindowsSound();
        clock.Tick+=async (_,_)=>await Reconcile();
    }

    private sealed class Unsupported:IPlayer,ISound
    {
        public Sound Read()=>throw new InvalidOperationException();
        public void Set(Sound expected,int level,bool muted)=>throw new InvalidOperationException();
        public Task<Playing[]> Snapshot(CancellationToken stop)=>Task.FromResult<Playing[]>([]);
        public Task<bool> Change(Playing target,string action,int seconds,CancellationToken stop)=>Task.FromResult(false);
    }

    internal void Options()
    {
        var sid=app.Mind.State?.ScopeId;
        if(space!=sid || sid==null || !Allowed(sid.Value))Clear();
        if(sid is Guid scope && Allowed(scope))
        {
            space=scope;
            clock.Start();
        }
    }

    internal void Clear()
    {
        clock.Stop();
        life.Cancel();
        life.Dispose();
        life=new();
        nextPermission=0;
        space=null;
        stored=null;
        app.Edge.Timer="";
    }
    internal Deadlines Book(Guid scope)
    {
        if(!Allowed(scope) || scope!=space)throw new InvalidOperationException();
        return stored??=new Deadlines(app.Store<TimerState>("timers",scope));
    }
    internal async Task Reconcile()
    {
        if(space is not Guid id || !Allowed(id) || ticking || app.Api is not {} api)return;
        var cancel=life.Token;
        ticking=true;
        try
        {
            var items=Book(id);
            var list=items.List(Now,Tick);
            if(list.Length==0){app.Edge.Timer="";return;}
            var due=list[0].Seconds==0;
            if(nextPermission<=Tick || due)
            {
                var live=await api.FeaturesAsync(id,cancel);
                if(cancel.IsCancellationRequested || !Allowed(id))return;
                if(!live.Features.Any(x=>x.Feature=="commands" && x.Effective)){Clear();return;}
                nextPermission=Tick+15000;
            }
            app.Edge.Timer=app.Edge.Eligible && id==app.Chat.ScopeId?"Timer · "+TimeSpan.FromSeconds(list[0].Seconds).ToString("c"):"";
            if(!due)return;
            var expired=items.Due(Now,Tick);
            if(expired.Length==0)return;
            // Commit consumption first. An uncertain playback outcome is never reissued.
            app.Tell("ADA timer","A timer has finished.",Page.Today);
            app.Notice="Timer finished.";
            foreach(var item in expired)
            {
                if(item.Target==null)continue;
                var current=await Players.Items(cancel);
                cancel.ThrowIfCancellationRequested();
                var verified=current.Where(x=>x.Key==item.Target).ToArray() is [var exact] && exact.Running &&
                    await Players.Apply(exact,"pause",0,cancel);
                if(!cancel.IsCancellationRequested)app.Notice=verified?"Playback paused.":"Timer ended. Playback could not be verified.";
            }
        }
        catch(OperationCanceledException){}
        catch(Exception ex) when(ex is not OutOfMemoryException)
        {
            if(!cancel.IsCancellationRequested)
            {
                app.Notice="Check timers and playback. The last result is uncertain.";
                if(ex is IOException or UnauthorizedAccessException or InvalidDataException)clock.Stop();
            }
        }
        finally {ticking=false;}
    }

    internal async Task<bool> Submit(DraftOrigins input,Guid? scope)
    {
        if(app.Page!=Page.Chat || scope is not Guid id || app.Api?.Session.Owner==null || app.Locked ||
            app.Link!=Link.Online || input.Text!=app.Chat.Draft || app.Schedules.Pending ||
            app.Schedules.IsOpen || app.Chat.Loading || app.Chat.Composing || app.Listener.On ||
            LocalIntent.Body(input) is not {} body)return false;
        var intent=Allowed(id)?LocalIntent.Read(input):null;
        var extra=handlers.Where(x=>app.Mind.Enabled(x.Key,id)).Select(x=>(Action:x.Read(body),x.Run))
            .FirstOrDefault(x=>x.Action!=null);
        if(intent==null && extra.Action==null)return false;
        app.Chat.Draft="";
        app.Panel.Clear();
        app.Notice="";
        try
        {
            if(intent==null)await extra.Run(id,extra.Action!);
            else await Run(id,intent);
        }
        catch(OperationCanceledException){}
        catch(Exception ex) when(ex is not OutOfMemoryException)
        {
            if(!app.Locked && app.Mind.State?.ScopeId==id)app.Notice="No verified result. Check the target before trying again.";
        }
        return true;
    }

    private async Task Run(Guid id,LocalIntent cmd)
    {
        switch(cmd)
        {
            case {Family:"clock"}:
                app.Notice=cmd.Action switch {
                    "date"=>DateTime.Now.ToLongDateString(),
                    "weekday"=>DateTime.Now.ToString("dddd"),
                    _=>DateTime.Now.ToShortTimeString()
                };
                break;
            case {Family:"navigate",Action:"new"}:
                if(app.Chat.New.CanExecute(null))app.Chat.New.Execute(null);
                break;
            case {Family:"navigate",Action:"processes"}:
                if(app.Panel.CanInspect){app.Page=Page.Laptop;app.Panel.Open.Execute("free_memory");}
                else app.Notice="Enable laptop memory in Mind first.";
                break;
            case {Family:"navigate"}:
                var destination=Enum.Parse<Page>(cmd.Action,true);
                if(app.CanOpen(destination))app.Page=destination;
                else app.Notice="That page is unavailable.";
                break;
            case {Action:"silence"}:app.Reader.Stop();app.Notice="Reading stopped.";break;
            case {Action:"speak"}:
                if(app.Chat.Messages.LastOrDefault(x=>!x.Mine && x.State==RowState.Settled) is {} answer && app.Reader.Installed)
                    _=app.Reader.ReadAsync(answer);
                else app.Notice="No readable answer or speech engine.";
                break;
            case {Action:"free"}:
                if(app.Panel.CanYield)await app.Panel.ReleaseReview(id);
                else app.Notice="Heavy work isn’t paused here.";
                break;
            case {Action:"busy"}:
                if(app.Panel.CanYield){app.Page=Page.Laptop;app.Panel.Open.Execute("step_aside");}
                else app.Notice="Enable the laptop pause switch first.";
                break;
            case {Action:"memories"}:app.Page=Page.Memory;break;
            case {Action:"search"}:
                if(!app.Finder.Available){app.Notice="Enable search first.";break;}
                if(!app.Finder.IsOpen)app.Finder.Toggle.Execute(null);
                app.Finder.Query=cmd.Text;
                break;
            default:await app.Panel.Direct(id,cmd);break;
        }
    }
}
