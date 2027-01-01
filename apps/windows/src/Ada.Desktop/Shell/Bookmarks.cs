using System.IO;

namespace Ada.Desktop.Shell;

// A Windows session by itself cannot establish stable identity or non-private playback.
internal sealed record Bookmark(string Id,string Title,string Source,int Duration,int Position,DateTimeOffset Saved)
{
    internal bool Valid=>Id is {Length:64} && Title is {Length:>0 and <=160} && Source=="ADA local" &&
        Duration is >600 and <=604800 && Position>0 && Position<Duration;

    internal static Bookmark? Capture(Playing item,DateTimeOffset now)
    {
        if(item is not {Running:true,PublicSource:true,LocalFile:not null,StableId:{} id,
            Duration:int length,Position:int at})return null;
        var mark=new Bookmark(id,item.Title,item.Source,length,at,now);
        return mark.Valid?mark:null;
    }
    internal Track? Resolve(AudioLibrary? library)=>library!=null && library.Items.Where(x=>
        x.Id==Id && x.Root==library.Root && x.Title==Title).ToArray() is [var match]?match:null;

    private bool Accepts(Playing target)=>target is {PublicSource:true,LocalFile:not null,Position:not null,CanSeek:true} &&
        target.StableId==Id && target.Source==Source && target.Title==Title && target.Duration==Duration;

    internal async Task<bool> Seek(Transport transport,CancellationToken stop)
    {
        if(!Valid || transport.Local==null || await transport.Local.Snapshot(stop) is not [var target] ||
            !Accepts(target) || !await transport.Apply(target,"seek",Position,stop))return false;
        if(!target.Running && !await transport.Apply(target,"play",0,stop))return false;
        return await transport.Find(target,stop) is {Running:true,Position:int at} live && Accepts(live) &&
            Math.Abs((long)at-Position)<=2;
    }
}
internal sealed record Places(int Version,Bookmark[] Rows)
{
    public Places Recent(DateTimeOffset now)
    {
        if(Version!=1 || Rows==null || Rows.Length>200 || Rows.Any(x=>x==null || !x.Valid))
            throw new InvalidDataException();
        return this with{Rows=Rows.Where(x=>x.Saved<=now && x.Saved>now.AddDays(-90))
            .OrderByDescending(x=>x.Saved).DistinctBy(x=>x.Id).ToArray()};
    }
    public static Places? Add(Places? previous,Bookmark mark,DateTimeOffset now)
    {
        if(previous==null || !mark.Valid)return null;
        return new(1,[mark,..previous.Recent(now).Rows.Where(x=>x.Id!=mark.Id).Take(199)]);
    }
}
