using Ada.Desktop.Shell;

namespace Ada.Client.Tests;

internal sealed class FakeCatalog:IMusicSource
{
    internal static readonly Track Lecture=new("fake","work/audio.wav","Bench notes","Lecturer","Studies",
        "studio","Work",2020,3600,100,12);
    public Task<AudioLibrary> Index(string root,CancellationToken stop)=>
        Task.FromResult(new AudioLibrary(root,[..RecordingTests.Catalog(),Lecture]));
}
internal sealed class ControlledRecording:IRecordingPlayer
{
    public Playing? Current {get;set;}
    public bool Active=>Current?.Running==true;
    public event Action? Ended;
    public bool Fail {get;set;}
    public bool Ignore {get;set;}
    public bool Swap {get;set;}
    public int Starts,Changes;
    public void Finish(){Silence();Ended?.Invoke();}
    public void Close()=>Current=null;
    public void Silence(){if(Current is {} p)Current=p with{Running=false};}
    public Task<Playing?> Begin(Track t,CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        Starts++;
        Current=Fail?null:State(t);
        return Task.FromResult(Current);
    }
    public static Playing State(Track t)=>new("ADA local","synthetic",t.Title,t.Artist,t.Duration,
        1,true,true,t.Root+"/"+t.Relative,true,t.Id);
    public Task<Playing[]> Snapshot(CancellationToken stop)=>Task.FromResult<Playing[]>(Current is {} p?[p]:[]);
    public Task<bool> Change(Playing target,string action,int seconds,CancellationToken token)
    {
        if(Current?.Key!=target.Key)return Task.FromResult(false);
        Changes++;
        if(!Ignore)Current=action switch
        {
            "play"=>Current with{Running=true},
            "seek"=>Current with{Position=seconds,StableId=Swap?"changed":target.StableId},
            _=>Current with{Running=false}
        };
        return Task.FromResult(true);
    }
}
