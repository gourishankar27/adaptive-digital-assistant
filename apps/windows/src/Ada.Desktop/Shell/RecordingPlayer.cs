using System.IO;
using System.Windows.Media;

namespace Ada.Desktop.Shell;

internal interface IRecordingPlayer:IPlayer
{
    Task<Playing?> Begin(Track track,CancellationToken stop);
    void Silence();
    void Close();
    bool Active {get;}
    event Action? Ended;
}

internal sealed class RecordingPlayer:IRecordingPlayer
{
    private FileStream? pin;
    private MediaPlayer? player;
    private Track? current;
    private bool active;
    public bool Active=>active;
    public event Action? Ended;
    private readonly string identity=Guid.NewGuid().ToString("N");

    public void Close()
    {
        var old=player;
        player=null;
        active=false;
        current=null;
        try { old?.Close(); }
        finally {pin?.Dispose();pin=null;}
    }

    public void Silence()
    {
        if(!active)return;
        active=false;
        try { player?.Pause(); }
        catch(InvalidOperationException){Close();}
    }

    public async Task<Playing?> Begin(Track track,CancellationToken stop)
    {
        stop.ThrowIfCancellationRequested();
        Close();
        var song=new MediaPlayer();
        player=song;
        var opened=new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
        song.MediaOpened+=(_,_)=>opened.TrySetResult(true);
        song.MediaFailed+=(_,_)=>{opened.TrySetResult(false); if(player==song)Close();};
        song.MediaEnded+=(_,_)=>{if(player==song){active=false;Ended?.Invoke();}};
        using var max=CancellationTokenSource.CreateLinkedTokenSource(stop);
        max.CancelAfter(8000);
        var verified=false;
        try
        {
            pin=LocalRecordings.Hold(track);
            current=track;
            song.Open(new Uri(pin.Name,UriKind.Absolute));
            if(!await opened.Task.WaitAsync(max.Token) || player!=song || !song.HasAudio)return null;
            max.Token.ThrowIfCancellationRequested();
            var baseline=song.Position;
            active=true;
            song.Play();
            while(player==song && active)
            {
                await Task.Delay(100,max.Token);
                if(player==song && active && song.Position>baseline+TimeSpan.FromMilliseconds(75))
                {
                    verified=true;
                    return Observe();
                }
            }
            return null;
        }
        finally { if(!verified && player==song)Close(); }
    }

    private Playing? Observe()
    {
        if(current is not {} song || player==null || pin==null)return null;
        var length=player.NaturalDuration.HasTimeSpan?(int)player.NaturalDuration.TimeSpan.TotalSeconds:song.Duration;
        return new("ADA local",identity,song.Title,song.Artist,length>0?length:null,
            (int)player.Position.TotalSeconds,active,player.CanPause && length>0,pin.Name,true,song.Id);
    }

    public Task<Playing[]> Snapshot(CancellationToken stop)
    {
        stop.ThrowIfCancellationRequested();
        return Task.FromResult<Playing[]>(Observe() is {} state?[state]:[]);
    }
    public async Task<bool> Change(Playing target,string action,int seconds,CancellationToken stop)
    {
        stop.ThrowIfCancellationRequested();
        if(Observe()?.Key!=target.Key || player is not {} song)return false;
        var before=song.Position;
        switch(action)
        {
            case "play":
                song.Play();
                active=true;
                await Task.Delay(400,stop);
                return player==song && active && song.Position>before;
            case "stop":song.Stop();active=false;break;
            case "pause":Silence();break;
            case "seek":
                if(!target.CanSeek || seconds<0 || target.Duration<seconds)return false;
                song.Position=TimeSpan.FromSeconds(seconds);
                return true;
            default:return false;
        }
        var position=song.Position;
        await Task.Delay(250,stop);
        return player==song && !active && Math.Abs((song.Position-position).TotalMilliseconds)<100;
    }
}
