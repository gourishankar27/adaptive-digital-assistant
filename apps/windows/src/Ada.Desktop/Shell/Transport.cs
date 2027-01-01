using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using Windows.Media.Control;
using Session=Windows.Media.Control.GlobalSystemMediaTransportControlsSession;

namespace Ada.Desktop.Shell;

internal sealed record Playing(string Source,string Instance,string Title,string Artist,int? Duration,int? Position,
    bool Running,bool CanSeek,string? LocalFile=null,bool? PublicSource=null,string? StableId=null)
{
    public string Key=>Hash(Source,Instance,Title,Artist,Duration?.ToString()??"",StableId??"");
    public string Display=>string.Join(" · ",new[]{Title,Artist,Source}.Where(x=>!string.IsNullOrWhiteSpace(x)));
    internal static string Hash(params string[] parts)=>Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(
        string.Concat(parts.Select(p=>p.Length+"#"+p)))));
}

internal interface IPlayer
{
    Task<Playing[]> Snapshot(CancellationToken stop);
    Task<bool> Change(Playing target,string action,int seconds,CancellationToken stop);
}

/// <summary>Windows control calls request a change. Only a fresh observation can verify it.</summary>
internal sealed class Transport(IPlayer player)
{
    public IPlayer? Local {get;set;}
    internal TimeSpan Wait {get;init;}=TimeSpan.FromSeconds(2);
    public async Task<Playing[]> Items(CancellationToken stop)
    {
        var own=Local==null?[]:await Local.Snapshot(stop);
        try {return [..own,..await player.Snapshot(stop)];}
        catch(Exception ex) when(ex is not (OperationCanceledException or OutOfMemoryException) && own.Length>0){return own;}
    }
    public async Task<Playing?> Single(CancellationToken stop)=>
        await Items(stop) is [var only]?only:null;
    public async Task<Playing?> Find(Playing target,CancellationToken stop)
    {
        var adapter=target.LocalFile!=null?Local:player;
        if(adapter==null)return null;
        var list=await adapter.Snapshot(stop);
        return list.Where(x=>x.Key==target.Key).ToArray() is [var match]?match:null;
    }
    public async Task<bool> Apply(Playing target,string action,int seconds,CancellationToken stop)
    {
        var adapter=target.LocalFile!=null?Local:player;
        if(adapter==null || await Find(target,stop) is not {} live ||
            action=="seek" && (!live.CanSeek || seconds<0 || live.Duration is not int duration || duration<seconds))return false;
        stop.ThrowIfCancellationRequested();
        if(!await adapter.Change(live,action,seconds,stop))return false;
        var watch=Stopwatch.StartNew();
        do
        {
            stop.ThrowIfCancellationRequested();
            var list=await adapter.Snapshot(stop);
            if(list.Where(x=>x.Instance==live.Instance && x.Source==live.Source).ToArray() is not [var now])return false;
            if(action is "previous" or "next")
            {
                if(now.Key!=live.Key)return true;
            }
            else if(now.Key!=live.Key)return false;
            else if(action switch
            {
                "pause" or "stop"=>!now.Running,
                "play"=>now.Running,
                "seek"=>now.Position is int at && Math.Abs((long)at-seconds)<=2,
                _=>false
            })return true;
            if(watch.Elapsed>=Wait)break;
            await Task.Delay(100,stop);
        }while(watch.Elapsed<Wait);
        return false;
    }
}

internal sealed class WindowsPlayer : IPlayer
{
    private GlobalSystemMediaTransportControlsSessionManager? manager;
    private readonly Dictionary<Session,string> identities=[];
    private async Task<(Session,Playing)[]> Current(CancellationToken stop)
    {
        manager??=await GlobalSystemMediaTransportControlsSessionManager.RequestAsync().AsTask(stop);
        var sessions=manager.GetSessions().Take(33).ToArray();
        if(sessions.Length>32)throw new InvalidOperationException();
        foreach(var stale in identities.Keys.Except(sessions).ToList())identities.Remove(stale);
        List<(Session,Playing)> list=[];
        foreach(var session in sessions)
        {
            stop.ThrowIfCancellationRequested();
            var data=await session.TryGetMediaPropertiesAsync().AsTask(stop);
            var timeline=session.GetTimelineProperties();
            var status=session.GetPlaybackInfo();
            if(data==null || status==null || string.IsNullOrWhiteSpace(data.Title))continue;
            if(!identities.TryGetValue(session,out var id))identities[session]=id=Guid.NewGuid().ToString("N");
            bool running=status.PlaybackStatus==GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing;
            var stamp=timeline?.LastUpdatedTime;
            var secs=timeline?.EndTime.TotalSeconds;
            int? length=secs is >0 and <=604800 ? (int)secs.Value:null;
            var age=stamp==null?-1:(DateTimeOffset.UtcNow-stamp.Value).TotalSeconds;
            int? at=timeline?.Position.TotalSeconds is >=0 and <=604800 && age is >=0 and <86400 ?
                (int)(timeline.Position.TotalSeconds+(running?age*(status.PlaybackRate??1):0)):null;
            if(at>length)at=length;
            list.Add((session,new(session.SourceAppUserModelId,id,data.Title,data.Artist??"",length,at,
                running,status.Controls.IsPlaybackPositionEnabled)));
        }
        return list.ToArray();
    }
    public async Task<Playing[]> Snapshot(CancellationToken stop)=>(await Current(stop)).Select(x=>x.Item2).ToArray();
    public async Task<bool> Change(Playing target,string action,int seconds,CancellationToken stop)
    {
        if((await Current(stop)).Where(x=>x.Item2.Key==target.Key).ToArray() is not [var item])return false;
        var session=item.Item1;
        stop.ThrowIfCancellationRequested();
        var request=action switch
        {
            "pause"=>session.TryPauseAsync(),
            "play"=>session.TryPlayAsync(),
            "stop"=>session.TryStopAsync(),
            "next"=>session.TrySkipNextAsync(),
            "previous"=>session.TrySkipPreviousAsync(),
            "seek"=>session.TryChangePlaybackPositionAsync(TimeSpan.FromSeconds(seconds).Ticks),
            _=>null
        };
        return request!=null && await request.AsTask(stop);
    }
}
