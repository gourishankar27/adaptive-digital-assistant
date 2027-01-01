using Ada.Desktop.Shell;
using Microsoft.Win32;

namespace Ada.Desktop.Models;

internal sealed record SelectionList(MusicQuery Query,Track[] Matches,int Index,Guid Space,string Key);

internal sealed partial class RecordingModel
{
    private readonly AppModel app;
    internal IRecordingPlayer? Player {get;private set;}
    internal IMusicSource? Source {get;set;}
    internal Func<string?>? Pick {get;set;}
    internal SelectionList? Last {get;private set;}
    private Guid? selected;
    private long recheck;
    private CancellationTokenSource session=new();
    private readonly System.Windows.Threading.DispatcherTimer timer=new(){Interval=TimeSpan.FromSeconds(5)};
    internal RecordingModel(AppModel app)
    {
        this.app=app;
        if(app.Fixture==null && !app.Temporary)
        {
            Source=new LocalRecordings();
            Pick=()=>
            {
                var dialog=new OpenFolderDialog{Title="Choose an owned recording folder",Multiselect=false};
                return dialog.ShowDialog()==true?dialog.FolderName:null;
            };
            Use(new RecordingPlayer());
        }
        timer.Tick+=async (_,_)=>await Verify();
        sample.Tick+=async (_,_)=>await Sample();
        app.Actions.Register("music",Read,(id,cmd)=>app.Panel.RecordingRequest(id,cmd));
    }

    private static LocalIntent? Read(string text)
    {
        if(text.Equals("the other one",StringComparison.OrdinalIgnoreCase))return new("music","other");
        return MusicQuery.Parse(text)!=null?new("music","select",text):null;
    }
    internal void Use(IRecordingPlayer player)
    {
        if(Player!=null){Player.Ended-=Next;Player.Close();}
        app.Actions.Players.Local=Player=player;
        player.Ended+=Next;
    }
    internal bool Active=>Player?.Active==true;
    internal bool EndHere(Playing target)
    {
        if(Last is not {} queue || queue.Key!=target.Key)return false;
        Last=queue with {Query=queue.Query with {Playlist=""}};
        return true;
    }
    internal bool Busy=>app.Reader.Playing || app.Listener.On || app.Input.Busy;
    internal Vault<AudioLibrary> Store(Guid sid)=>app.Store<AudioLibrary>("recordings",sid);
    internal void Options()
    {
        CheckCollection();
        if(selected is Guid old && !app.Mind.Enabled("music",old))Clear();
        if(app.Mind.State is {ScopeId:Guid id} current && app.Link==Link.Online && !app.Locked &&
            current.Features.Any(x=>x.Feature=="music" && !x.Enabled))
        {
            try {Store(id).Clear(); ClearLookup(id);}
            catch(Exception e) when(e is not OutOfMemoryException){app.Notice="Review local recording storage.";}
        }
    }
    internal void Silence()
    {
        if(Player==null)return;
        session.Cancel();
        session.Dispose();
        session=new();
        Player.Silence();
    }
    internal void Clear()
    {
        timer.Stop();Silence();
        sample.Stop();suppressed=null;
        Last=null;selected=null;
        Player?.Close();
    }
    private async Task<bool> Authorized(Guid sid,CancellationToken stop)
    {
        if(!app.Mind.Enabled("music",sid) || app.Api is not {} api)return false;
        var grants=await api.FeaturesAsync(sid,stop);
        return !stop.IsCancellationRequested && api==app.Api && app.Mind.Enabled("music",sid) &&
            grants.Features.Any(x=>x.Feature=="music" && x.Effective);
    }

    private async Task Verify()
    {
        if(selected is not Guid sid || Environment.TickCount64<recheck)return;
        recheck=Environment.TickCount64+5000;
        var ct=session.Token;
        try
        {
            if(!await Authorized(sid,ct) && !ct.IsCancellationRequested)Clear();
        }
        catch(Exception e) when(e is not OutOfMemoryException){if(!ct.IsCancellationRequested)Clear();}
    }
    internal async Task<bool> Start(Guid sid,MusicQuery query,Track[] choices,int index,CancellationToken stop)
    {
        if(Player==null || Busy || !app.Mind.Enabled("music",sid))return false;
        using var limit=CancellationTokenSource.CreateLinkedTokenSource(stop,session.Token);
        limit.CancelAfter(8000);
        var ct=limit.Token;
        if(!await Authorized(sid,ct) || Busy)return false;
        if(Store(sid).Load() is not {} source || !source.Items.Contains(choices[index]) || source.Root!=choices[index].Root)return false;
        app.Wake.Interrupt();
        selected=sid;
        var actual=await Player.Begin(choices[index],ct);
        ct.ThrowIfCancellationRequested();
        if(actual==null || !actual.Running || actual.StableId!=choices[index].Id || Busy || !app.Mind.Enabled("music",sid))
        {Clear();return false;}
        Last=new(query,choices,index,sid,actual.Key);
        suppressed=null;
        MonitorPlaces();
        timer.Start();
        return true;
    }
    private async void Next()
    {
        if(Last is not {} previous || previous.Query.Playlist=="" || previous.Index+1>=previous.Matches.Length || Busy ||
            !app.Mind.Enabled("music",previous.Space) || Player==null)return;
        var ct=session.Token;
        try
        {
            if(await Player.Snapshot(ct) is not [var old] || old.Key!=previous.Key)return;
            await Start(previous.Space,previous.Query,previous.Matches,previous.Index+1,ct);
        }
        catch(Exception e) when(e is not OutOfMemoryException){if(!ct.IsCancellationRequested)Clear();}
    }
}
