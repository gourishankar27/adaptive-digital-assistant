using System.Text;
using System.Text.RegularExpressions;
using Ada.Client;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

internal sealed record MusicQuery(string Raw,string Title="",string Artist="",string Version="",string Album="",
    string Mood="",string Playlist="",bool Shuffle=false)
{
    public static string Fold(string text)=>Regex.Replace(text.Normalize(NormalizationForm.FormKC).ToLowerInvariant(),
        @"[^\p{L}\p{N}\p{M}]+"," ").Trim();
    internal static MusicQuery? Parse(string text)
    {
        if(text.Length>240 || text.Any(char.IsControl) ||
            Regex.IsMatch(text,@"(?:[/\\:;<>""“”]|(?:\b(?:and then|then|and (?:send|open|delete|run|play|upload|start|write))\b))",RegexOptions.IgnoreCase))
            return null;
        var m=Regex.Match(text,@"^(play|shuffle) (.+)$",RegexOptions.IgnoreCase);
        if(!m.Success)return null;
        var raw=m.Groups[2].Value.Trim();
        var name=Fold(raw);
        if(name is "" or "music" or "playback")return null;
        var query=new MusicQuery(raw,Shuffle:m.Groups[1].Value.Equals("shuffle",StringComparison.OrdinalIgnoreCase));
        if(name.StartsWith("playlist "))return query with{Playlist=name[9..]};
        if(name.StartsWith("album "))return query with{Album=name[6..]};
        if(name.StartsWith("artist "))return query with{Artist=name[7..]};
        if(name.StartsWith("something "))return query with{Mood=name[10..]};
        var music=Regex.Match(name,@"^(.+) music$");
        if(music.Success)return query with{Mood=music.Groups[1].Value};
        var parts=name.Split(" by ",StringSplitOptions.TrimEntries);
        if(parts.Length>2 || parts.Any(string.IsNullOrEmpty))return null;
        var type=Regex.Match(parts[0],@"(?:^| )(live|acoustic|instrumental|cover|remix|studio|loop|original)(?: version)?$");
        return query with{Title=parts[0][..(type.Success?type.Index:parts[0].Length)].Trim(),
            Artist=parts.Length==2?parts[1]:"",Version=type.Value.Trim().Split(' ')[0]};
    }

    internal MusicQuery? With(RecordingChoice parsed)
    {
        var artist=Fold(parsed.Artist);
        if(Artist.Length>0 && artist!=Artist || Version.Length>0 && Fold(parsed.Version)!=Version ||
            Album.Length>0 && Fold(parsed.Album)!=Album || Playlist.Length>0)return null;
        if(new[]{parsed.Title,parsed.Artist,parsed.Album,parsed.Version,parsed.Mood}.All(string.IsNullOrWhiteSpace))return null;
        return this with{Title=Fold(parsed.Title),Artist=artist,Album=Fold(parsed.Album),Version=Fold(parsed.Version),
            Mood=Fold(parsed.Mood),Shuffle=Shuffle||parsed.Shuffle};
    }

    private static IEnumerable<string> Related(string mood)=>mood switch
    {
        "calm" or "relaxed" or "soft"=>[mood,"quiet","ambient","chill","relax"],
        "bright" or "happy" or "energetic"=>[mood,"bright","upbeat","dance","happy"],
        "focus" or "study"=>[mood,"instrumental","quiet","focus"],
        _=>[mood]
    };

    internal static Track[] Rank(IEnumerable<Track> tracks,MusicQuery query)
    {
        var found=new List<(Track Item,int Score)>();
        foreach(var t in tracks)
        {
            var artist=Fold(t.Artist);
            var title=Fold(t.Title);
            var edition=Fold(t.Version);
            var album=Fold(t.Album);
            var playlist=Fold(t.List);
            var words=" "+string.Join(' ',title,artist,album,edition,playlist)+" ";
            if(query.Artist!="" && artist!=query.Artist || query.Version!="" && edition!=query.Version ||
                query.Album!="" && album!=query.Album || query.Playlist!="" && playlist!=query.Playlist)continue;
            if(query.Mood!="" && !Related(query.Mood).Any(x=>words.Contains(" "+x+" ")))continue;
            bool exact=query.Title==title;
            bool byArtist=query.Artist=="" && query.Title==artist;
            if(query.Title!="" && !exact && !byArtist && !(" "+title+" ").Contains(" "+query.Title+" "))continue;
            if(query.Version=="" && edition is "loop" or "cover" && query.Playlist=="")continue;
            var score=(exact?140:byArtist?90:40)+(query.Artist==artist?40:0)+
                (query.Version!=""?50:edition is "studio" or "original"?28:0)+(t.Duration is >45 and <600?15:0);
            found.Add((t,score));
        }
        var result=found.OrderByDescending(x=>x.Score).ThenBy(x=>x.Item.Title,StringComparer.Ordinal)
            .ThenBy(x=>x.Item.Artist,StringComparer.Ordinal).Select(x=>x.Item).ToArray();
        if(query.Shuffle)Random.Shared.Shuffle(result);
        return result;
    }
}
