using Ada.Desktop.Shell;
using System.IO;

namespace Ada.Desktop.Models;

internal sealed record Deadline(Guid Id,string Name,long Until,int Length,string? Target);
internal sealed record TimerState(int Version,Deadline[] Timers,Guid[] Receipts);
internal sealed record Countdown(Deadline Timer,int Seconds);

/// <summary>Monotonic while alive, persisted UTC deadline after a process restart.</summary>
internal sealed class Deadlines
{
    private readonly Vault<TimerState> box;
    private readonly Dictionary<Guid,long> ends=[];
    private TimerState state;
    internal Deadlines(Vault<TimerState> box)
    {
        this.box=box;
        state=box.Load()??new(1,[],[]);
        if(state is not {Version:1,Timers.Length:<=128,Receipts.Length:<=512} ||
            state.Timers.Any(t=>t==null || t.Id==Guid.Empty || t.Name is not {Length:<=40} || t.Length is <=0 or >432000) ||
            state.Timers.DistinctBy(t=>t.Id).Count()!=state.Timers.Length)throw new InvalidDataException();
    }
    internal bool Add(Guid id,string name,long now,long tick,int seconds,string? target=null)
    {
        if(state.Receipts.Contains(id) || state.Timers.Any(t=>t.Id==id))return false;
        if(state.Timers.Length>=128 || name.Length>40 || id==Guid.Empty || seconds is <=0 or >432000)throw new InvalidDataException();
        var ms=seconds*1000L;
        var next=new Deadline(id,name,checked(now+ms),seconds,target);
        Save(state with{Timers=[..state.Timers,next],Receipts=state.Receipts.Append(id).TakeLast(512).ToArray()});
        ends[id]=tick+ms;
        return true;
    }

    private void Save(TimerState next) {box.Save(next);state=next;}
    internal Countdown[] List(long now,long tick)=>state.Timers.Select(t=>
    {
        if(!ends.TryGetValue(t.Id,out long expires))
            ends[t.Id]=expires=tick+Math.Clamp(t.Until-now,0,t.Length*1000L);
        return new Countdown(t,(int)Math.Max(0,Math.Ceiling((expires-tick)/1000d)));
    }).OrderBy(t=>t.Seconds).ToArray();
    internal bool Remove(Guid id)
    {
        if(!state.Timers.Any(t=>t.Id==id))return false;
        Save(state with{Timers=state.Timers.Where(x=>x.Id!=id).ToArray()});
        ends.Remove(id);
        return true;
    }
    internal Deadline[] Due(long now,long tick)
    {
        var elapsed=List(now,tick).Where(x=>x.Seconds==0).Select(x=>x.Timer).ToArray();
        if(elapsed.Length>0)
        {
            Save(state with{Timers=state.Timers.Except(elapsed).ToArray()});
            foreach(var t in elapsed)ends.Remove(t.Id);
        }
        return elapsed;
    }
}
