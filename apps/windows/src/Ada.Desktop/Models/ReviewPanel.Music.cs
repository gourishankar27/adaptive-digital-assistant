using Ada.Desktop.Shell;
using System.IO;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    internal Task RecordingRequest(Guid id,LocalIntent cmd)=>Start("music",id,async c=>
    {
        var player=app.Recordings;
        if(cmd.Action=="other")
        {
            if(player.Last is not {} previous || previous.Space!=id || player.Player==null ||
                await player.Player.Snapshot(c.Stop) is not [var playing] || playing.Key!=previous.Key ||
                previous.Matches.Length<2)
            {Result(c,"Which recording? Ask for a title or artist.");return;}
            var pick=(previous.Index+1)%previous.Matches.Length;
            var next=previous.Matches[pick];
            Show(c,"The other one","Replace "+playing.Display+" in ADA local?",
                [new(next.Name,next.Detail,Button(c,"Play instead",async ()=>
                {
                    if(player.Last!=previous || await player.Player.Snapshot(c.Stop) is not [var live] || live.Key!=previous.Key)
                    {Result(c,"The recording changed.");return;}
                    await PlayLocal(c,previous.Query,previous.Matches,pick);
                }))]);
        }
        else if(MusicQuery.Parse(cmd.Text) is {} query)ListMusic(c,query);
        else await Recordings(c);
    });

    private Task Recordings(ReviewSession c)
    {
        var recordings=app.Recordings;
        AudioLibrary? library=null;
        bool damaged=false;
        try {library=recordings.Store(c.Scope).Load();}
        catch(IOException){damaged=true;}
        List<PanelButton> buttons=[Button(c,"Choose folder",()=>
        {
            if(recordings.Source==null || recordings.Pick?.Invoke() is not {} folder)return Task.CompletedTask;
            Show(c,"Index this folder?","Only local audio metadata, up to 2,000 files. This replaces the previous folder. Audio stays on this PC.",
                [new("Use only material you may play",folder,Button(c,"Index this folder",()=>IndexMusic(c,folder)))]);
            return Task.CompletedTask;
        })];
        if(library!=null || damaged)buttons.Add(Button(c,"Remove folder",()=>
        {
            Show(c,"Remove folder?","Stops the local player and clears this catalog. Original files are untouched.",
                [new("Local catalog",library?.Root??"Unreadable",Button(c,"Forget catalog",async ()=>
                {
                    if(!await CurrentGrant(c,"music"))return;
                    recordings.Clear();
                    recordings.Store(c.Scope).Clear();
                    recordings.ResetMarks(c.Scope);
                    Result(c,"Local catalog removed.");
                }))]);
            return Task.CompletedTask;
        }));
        List<PanelItem> rows=[new(library==null?damaged?"Unreadable catalog":"No folder selected":$"{library.Items.Length} local recordings",
            library?.Root??"Select an owned folder. Each subfolder can be a playlist.",buttons.ToArray())];
        if(library!=null)rows.Add(new("By title, artist, playlist or mood","Try play something calm or play artist followed by the name.",
            Button(c,"Find recordings",()=>
            {
                var q=MusicQuery.Parse(Input.Trim());
                if(q==null){Result(c,"Begin with play or shuffle and include a title, artist, playlist or mood.");return Task.CompletedTask;}
                ListMusic(c,q);
                return Task.CompletedTask;
            })));
        if(recordings.MayOpen)
        {
            var remote=new List<PanelButton>{Button(c,"Review YouTube search",()=>
            {
                VideoSearch(c,Input.Trim());return Task.CompletedTask;
            }),Button(c,"Set search key",()=>ConfigureVideo(c))};
            remote.Add(Button(c,"Forget search key",()=>
            {
                Show(c,"Forget search key?","Only this profile and space.",
                    [new("Keep project usage counts","Revoke compromised keys at the provider.",Button(c,"Remove key",async ()=>
                    {
                        if(!await CurrentGrant(c,"music"))return;
                        recordings.ClearLookup(c.Scope);
                        Result(c,"Key removed.");
                    }))]);
                return Task.CompletedTask;
            }));
            rows.Add(new("YouTube · optional","Open a search page or use your API project for metadata. Review before sending.",remote.ToArray()));
        }
        Show(c,"Local recordings","Playback pauses for speech. Use the command pause to stop a playing item.",rows,"Recording request");
        return Task.CompletedTask;
    }

    private async Task IndexMusic(ReviewSession c,string folder)
    {
        if(app.Recordings.Source is not {} source || !await CurrentGrant(c,"music"))return;
        try
        {
            var library=await Task.Run(()=>source.Index(folder,c.Stop),c.Stop);
            if(!await CurrentGrant(c,"music"))return;
            if(library.Root!=folder || library.Items.Length is 0 or >2000 || library.Items.Any(x=>x.Root!=folder))
            {Result(c,"No supported items found. The old catalog was kept.");return;}
            app.Recordings.Clear();
            if(app.Recordings.Store(c.Scope).Load()?.Root!=folder)app.Recordings.ResetMarks(c.Scope);
            app.Recordings.Store(c.Scope).Save(library);
            await Recordings(c);
        }
        catch(Exception ex) when(ex is not OutOfMemoryException){Result(c,"Cannot read this folder or protect the catalog.");}
    }

    private void ListMusic(ReviewSession c,MusicQuery query,Track[]? matches=null,int offset=0,bool model=false)
    {
        var library=app.Recordings.Store(c.Scope).Load();
        if(library==null){_=Recordings(c);return;}
        var choices=matches??MusicQuery.Rank(library.Items,query);
        List<PanelItem> list=[];
        for(var i=offset;i<Math.Min(offset+8,choices.Length);i++)
        {
            int index=i;
            var next=choices[index];
            list.Add(new(next.Name,next.Detail+" · "+next.Relative,
                Button(c,"Play recording",()=>PlayLocal(c,query with{Playlist=""},choices,index))));
        }
        if(query.Playlist!="" && choices.Length>0)
            list.Insert(0,new("Playlist · "+choices.Length+" recordings","Start with "+choices[0].Name+" and continue through these results.",
                Button(c,"Start playlist",()=>PlayLocal(c,query,choices,0))));
        var more=new List<PanelButton>();
        foreach(var start in new[]{offset-8,offset+8})
            if(start>=0 && start<choices.Length)more.Add(Button(c,start<offset?"Earlier results":"More results",()=>
            {ListMusic(c,query,choices,start,model);return Task.CompletedTask;}));
        if(!model && query.Playlist=="")more.Add(Button(c,"Ask model to interpret",async ()=>
        {
            if(!await CurrentGrant(c,"music"))return;
            var parsed=await c.Api.DescribeRecordingAsync(c.Scope,c.State,query.Raw,c.Stop);
            if(!Live(c))return;
            if(query.With(parsed) is {} revised)ListMusic(c,revised,model:true);
            else Result(c,"No interpretation matched the requested details.");
        }));
        more.Add(Button(c,"Change request",()=>Recordings(c)));
        list.Add(new("Request · "+query.Raw,model?"Model-assisted choices. Verify the exact item.":"Only the request goes to the model if you ask. The catalog stays here.",more.ToArray()));
        Show(c,"Choose a recording",choices.Length==0?"No local match. Try a different description.":$"ADA local · {choices.Length} matches. Choose before playing.",list);
    }

    private async Task PlayLocal(ReviewSession c,MusicQuery query,Track[] choices,int index)
    {
        if(!await CurrentGrant(c,"music"))return;
        try
        {
            var started=await app.Recordings.Start(c.Scope,query,choices,index,c.Stop);
            Result(c,started?"Playing · "+choices[index].Name+" · ADA local":"Could not verify playback. Check speech and the recording.");
        }
        catch(Exception e) when(e is not OutOfMemoryException)
        {Result(c,"Playback unavailable. Recheck the approved folder.");}
    }
}
