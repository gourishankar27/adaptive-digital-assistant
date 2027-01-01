using Ada.Desktop.Shell;
using System.Windows.Threading;
using System.IO;

namespace Ada.Desktop.Models;

internal sealed partial class RecordingModel
{
    private readonly DispatcherTimer sample=new(){Interval=TimeSpan.FromSeconds(10)};
    private string? suppressed;
    private bool capturing,resuming;
    internal Vault<Places> Marks(Guid id)=>app.Store<Places>("recording-places",id);
    internal void ResetMarks(Guid id)
    {
        sample.Stop();
        suppressed=null;
        Marks(id).Clear();
    }
    private void CheckCollection()
    {
        if(selected is not Guid id || !app.Mind.Enabled("resume",id))sample.Stop();
        if(app.Mind.State is {ScopeId:Guid sid} state && !app.Locked && app.Link==Link.Online &&
            state.Features.Any(x=>x.Feature is "music" or "resume" && !x.Enabled))
        {
            try {ResetMarks(sid);}
            catch(Exception ex) when(ex is not OutOfMemoryException){app.Notice="Could not clear saved places. Check local storage.";}
        }
    }
    internal Places? Recent(Guid id)
    {
        var vault=Marks(id);
        if(vault.Load() is not {} places)return null;
        var valid=places.Recent(DateTimeOffset.UtcNow);
        if(valid.Rows.Length!=places.Rows.Length)vault.Save(valid);
        return valid;
    }
    internal void MonitorPlaces()
    {
        sample.Stop();
        if(selected is Guid sid && app.Mind.Enabled("resume",sid) && Player?.Active==true && Last is {} last &&
            last.Matches[last.Index].Id!=suppressed)
        {
            try {if(Recent(sid)!=null)sample.Start();}
            catch(Exception ex) when(ex is not OutOfMemoryException){app.Notice="Collection is off. Reset saved places to use it again.";}
        }
    }
    internal void ForgetMarks(Guid sid,string? id)
    {
        if(Recent(sid) is not {} saved)return;
        if(Last is {} selectedTrack && (id==null || selectedTrack.Matches[selectedTrack.Index].Id==id))
        {
            suppressed=selectedTrack.Matches[selectedTrack.Index].Id;
            sample.Stop();
        }
        Marks(sid).Save(saved with{Rows=saved.Rows.Where(x=>id!=null && x.Id!=id).ToArray()});
    }

    internal async Task Sample()
    {
        if(capturing || resuming)return;
        if(selected is not Guid sid || !app.Mind.Enabled("resume",sid) || !Active || Player==null || Last==null)
        {sample.Stop();return;}
        capturing=true;
        var ct=session.Token;
        try
        {
            if(await Player.Snapshot(ct) is not [var item] || item.Key!=Last?.Key ||
                Bookmark.Capture(item,DateTimeOffset.UtcNow) is not {} mark || mark.Id==suppressed ||
                mark.Resolve(Store(sid).Load())==null || Recent(sid)==null)
            {sample.Stop();return;}
            var grants=await app.Api!.FeaturesAsync(sid,ct);
            if(ct.IsCancellationRequested || !app.Mind.Enabled("resume",sid) || selected!=sid)return;
            if(!grants.Features.Any(x=>x.Feature=="resume" && x.Effective))
            {sample.Stop();if(grants.Features.Any(x=>x.Feature=="resume" && !x.Enabled))ResetMarks(sid);return;}
            if(!resuming && item.Key==Last?.Key && mark.Id!=suppressed && Active &&
                Places.Add(Recent(sid),mark,DateTimeOffset.UtcNow) is {} data) Marks(sid).Save(data);
        }
        catch(Exception ex) when(ex is not OutOfMemoryException)
        {
            if(!ct.IsCancellationRequested){sample.Stop(); app.Notice="Place collection paused. Check access and storage.";}
        }
        finally {capturing=false;}
    }

    internal async Task<bool> Resume(Guid sid,Bookmark saved,CancellationToken stop)
    {
        if(resuming || Busy || Player==null || !app.Mind.Enabled("resume",sid) ||
            Recent(sid)?.Rows.Contains(saved)!=true || saved.Resolve(Store(sid).Load()) is not {} track)return false;
        SelectionList? reopened=null;
        var verified=false;
        resuming=true;
        try
        {
            var players=app.Actions.Players;
            var live=await Player.Snapshot(stop);
            if(live.Length==0)
            {
                if(!await Start(sid,new MusicQuery(track.Title),[track],0,stop))return false;
                reopened=Last;
            }
            else if(live is not [var target] || target.StableId!=saved.Id || Last?.Key!=target.Key)return false;
            using var limit=CancellationTokenSource.CreateLinkedTokenSource(stop,session.Token);
            limit.CancelAfter(5000);
            var ct=limit.Token;
            var state=await app.Api!.FeaturesAsync(sid,ct);
            if(ct.IsCancellationRequested || !app.Mind.Enabled("resume",sid) ||
                !state.Features.Any(x=>x.Feature=="resume" && x.Effective) || Busy ||
                Recent(sid)?.Rows.Contains(saved)!=true || saved.Resolve(Store(sid).Load())!=track)return false;
            app.Wake.Interrupt();
            var result=await saved.Seek(players,ct);
            if(result){verified=true;suppressed=null;MonitorPlaces();}
            return result;
        }
        finally
        {
            resuming=false;
            if(!verified && reopened!=null && Last==reopened &&
                await Player.Snapshot(default) is [var liveItem] && liveItem.Key==reopened.Key)
                Silence();
        }
    }
}

public sealed partial class ReviewPanel
{
    private Task SavedPlaces(ReviewSession c,int offset=0)
    {
        var music=app.Recordings;
        Places? data=null;
        bool damaged=false;
        try {data=music.Recent(c.Scope);}
        catch(Exception e) when(e is InvalidDataException or IOException or UnauthorizedAccessException){damaged=true;}
        List<PanelItem> rows=[];
        if(data==null && !damaged)
        {
            rows.Add(new("ADA local only","Save title, identity, duration, position and time every 10 seconds during eligible playback. Other players may hide private browsing, so they are excluded.",
                Button(c,"Remember ADA local",async ()=>
                {
                    if(!await CurrentGrant(c,"resume") || music.Recent(c.Scope)!=null)return;
                    music.Marks(c.Scope).Save(new(1,[]));
                    music.MonitorPlaces();
                    await SavedPlaces(c);
                })));
        }
        else
        {
            if(data!=null)
            {
                foreach(var item in data.Rows.Skip(offset).Take(10))
                {
                    var at=Duration(item.Position);
                    rows.Add(new(item.Title,$"{item.Source} · {at} of {Duration(item.Duration)} · {item.Saved.ToLocalTime():g}",
                        Button(c,"Review resume",()=>
                        {
                            Show(c,"Resume this recording?","Reopen only this approved item if the local player is empty. The saved position is "+at+".",
                                [new(item.Title,item.Source,Button(c,"Play from "+at,async ()=>
                                {
                                    if(!await CurrentGrant(c,"resume"))return;
                                    var ok=false;
                                    try {ok=await music.Resume(c.Scope,item,c.Stop);}
                                    catch(Exception ex) when(ex is not OutOfMemoryException){}
                                    Result(c,ok?"Resumed within two seconds of "+at+".":"Resume unverified. Check the player. Saved at "+at+".");
                                }))]);
                            return Task.CompletedTask;
                        }),Button(c,"Forget position",()=>ConfirmPlaces(c,item,false))));
                }
                if(offset>0)rows.Add(new("Newer","",Button(c,"Newer positions",()=>SavedPlaces(c,offset-10))));
                if(data.Rows.Length>offset+10)rows.Add(new("Older","",Button(c,"Older positions",()=>SavedPlaces(c,offset+10))));
                if(data.Rows.Length>0)rows.Add(new("Clear list","Continue collecting new items.",
                    Button(c,"Clear positions",()=>ConfirmPlaces(c,null,false))));
            }
            rows.Add(new(damaged?"Unreadable list":"Tracking ADA local",damaged?"Reset to use this feature again.":"Longer than ten minutes only.",
                Button(c,"Disable and clear",()=>ConfirmPlaces(c,null,true))));
        }
        Show(c,"Remember my place","On this PC only · 200 recordings · up to 90 days. No media history goes to ADA's server.",rows);
        return Task.CompletedTask;
    }
    private Task ConfirmPlaces(ReviewSession c,Bookmark? row,bool disable)
    {
        Show(c,"Remove saved positions?",disable?"Turn collection off and clear every position.":"The current item stays forgotten until restarted.",
            [new(row?.Title??"All positions",row==null?"":Duration(row.Position),Button(c,"Confirm removal",async ()=>
            {
                if(!await CurrentGrant(c,"resume"))return;
                if(disable)app.Recordings.ResetMarks(c.Scope);else app.Recordings.ForgetMarks(c.Scope,row?.Id);
                await SavedPlaces(c);
            }))]);
        return Task.CompletedTask;
    }
}
