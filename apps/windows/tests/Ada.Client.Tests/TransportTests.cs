using Ada.Desktop.Shell;
using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class TransportTests
{
    internal static Playing Sample(string source="Synthetic",string name="Lecture")=>new(source,"one",name,"Speaker",1800,600,true,true);
    internal sealed class Player : IPlayer
    {
        public Playing[] Now=[Sample()];
        public bool Ignore;
        public int Calls;
        public Task<Playing[]> Snapshot(CancellationToken stop)=>Task.FromResult(Now);
        public Task<bool> Change(Playing target,string action,int seconds,CancellationToken stop)
        {
            stop.ThrowIfCancellationRequested();
            Calls++;
            if(!Ignore && Now.Length==1 && Now[0].Key==target.Key)
                Now=[target with{Position=action=="seek"?seconds:target.Position,Running=action=="seek"?target.Running:action=="play"}];
            return Task.FromResult(true);
        }
    }
    [Fact]
    public async Task Require_unique_live_identity_and_verify_the_effect()
    {
        var p=new Player();
        var hub=new Transport(p){Wait=TimeSpan.FromMilliseconds(10)};
        var item=Sample();
        p.Now=[item,Sample("Other")];
        Assert.Null(await hub.Single(default));
        p.Now=[Sample(name:"Next item")];
        Assert.False(await hub.Apply(item,"seek",40,default));
        Assert.Equal(0,p.Calls);
        p.Now=[item];
        Assert.True(await hub.Apply(item,"seek",45,default));
        Assert.Equal(45,p.Now[0].Position);
        p.Ignore=true;
        Assert.False(await hub.Apply(item,"pause",0,default));
        Assert.False(await hub.Apply(item,"seek",140,default));
        p.Now=[item with{CanSeek=false}];
        Assert.False(await hub.Apply(item,"seek",320,default));
    }

    [Fact]
    public void User_volume_change_invalidates_a_stale_preview()
    {
        var output=new StubOutput();
        var before=output.Read();
        output.Current=new("local",20,false);
        Assert.False(SoundControl.Change(output,before,50,false));
        Assert.Equal(20,output.Current.Level);
        Assert.True(SoundControl.Change(output,output.Read(),20,true));
        Assert.True(output.Current.Muted);
    }

    internal sealed class StubOutput:ISound
    {
        public Sound Current=new("local",10,false);
        public Sound Read()=>Current;
        public void Set(Sound was,int level,bool muted)=>Current=was with{Level=level,Muted=muted};
    }
}
