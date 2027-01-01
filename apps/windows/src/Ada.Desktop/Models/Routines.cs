using System.IO;
using System.Text.RegularExpressions;

namespace Ada.Desktop.Models;

internal sealed record RoutineStep(string Kind,string Value,Guid? Grant=null,int Version=1)
{
    internal string Caption=>Kind switch
    {
        "app"=>"Enrolled Windows target · "+(Value==""?"choose target":Value),
        "web"=>"Open HTTPS · "+(Value==""?"choose address":Value),
        "memory"=>"Show the current space’s memory list",
        "wait"=>"Wait "+Value+(Value=="1"?" second":" seconds"),
        "command"=>"Run · "+Value,
        "question"=>"Ask ADA without memory or tools · "+Value,
        "speech"=>"Speak aloud · "+Value,
        _=>"Unsupported step"
    };
    internal static bool Text(string? text)=>text is {Length:>0 and <=400} && text.Trim()==text &&
        !text.Any(c=>char.IsControl(c) || char.GetUnicodeCategory(c)==System.Globalization.UnicodeCategory.Format) &&
        !Regex.IsMatch(text,@"secret|credential|api[ _-]?key|password|access[ _-]?token|\\|://|@|\.exe\b",RegexOptions.IgnoreCase);

    private static bool Web(string url)=>url is {Length:>0 and <=400} &&
        Regex.IsMatch(url,@"^https://[A-Za-z0-9][A-Za-z0-9.-]+\.[a-zA-Z]{2,24}(?:/[A-Za-z0-9_/-]*)?\z") &&
        Uri.TryCreate(url,UriKind.Absolute,out var dest) && dest.HostNameType==UriHostNameType.Dns &&
        !dest.IsLoopback && !dest.Host.EndsWith(".local") && !dest.Host.Contains("..") &&
        !Regex.IsMatch(url,"password|secret|token|api[_-]?key",RegexOptions.IgnoreCase);

    internal LocalIntent? Intent=>Kind=="command"?LocalIntent.Read(DraftOrigins.From(Value,'T')):null;
    internal bool Valid=>Version==1 && (Kind=="app"?Grant.HasValue && Grant!=Guid.Empty:Grant==null) &&
        Value!=null && (Kind switch
        {
            "app"=>Value is "calculator" or "workspace",
            "web"=>Web(Value),
            "wait"=>Regex.IsMatch(Value,@"^[1-9][0-9]{0,2}\z") && int.Parse(Value)<=600,
            "question" or "speech"=>Text(Value),
            "memory"=>Value=="",
            "command"=>Text(Value) && Intent is {Family:"clock"} or {Family:"mode",Action:"work" or "home" or "auto" or "public"}
                or {Family:"mode",Action:"focus",Size:>=1 and <=180},
            _=>false
        });

    internal bool Available(Guid? grant,string[] actions)=>Valid && (Kind!="app" || Grant==grant && actions.Contains(Value));
}

internal sealed record Routine(Guid Id,int Version,string Name,string[] Phrases,RoutineStep[] Steps)
{
    internal static bool Trigger(string? text)
    {
        if(text is not {Length:>1 and <=68} || !RoutineStep.Text(text) ||
            !Regex.IsMatch(text,@"^[\p{L}\p{N}][\p{L}\p{N} '-]+\z"))return false;
        var normalized=MusicQuery.Fold(text);
        var draft=DraftOrigins.From(normalized,'T');
        return LocalIntent.Body(draft)==normalized && LocalIntent.Read(draft)==null &&
            WeatherModel.Read(normalized)==null && MusicQuery.Parse(normalized)==null &&
            !Regex.IsMatch(normalized,@"^(?:the other one|open|close|end|run|execute|delete|erase|kill|stop|play|shuffle|send|write|launch|reset|forget|disable|turn|set|switch|start|exit|sign out|quit|restart|log off|shutdown)(?: |$)");
    }
    internal string[] Keys=>Phrases.Prepend(Name).Select(MusicQuery.Fold).ToArray();
    internal bool Acceptable(Routine[] all)
    {
        if(Id==Guid.Empty || Version!=1 || !Trigger(Name) || Phrases is not {Length:<=8} || !Phrases.All(Trigger)
            || Steps is not {Length:>=1 and <=20} || !Steps.All(x=>x is {Valid:true}))return false;
        var others=all.Where(r=>r.Id!=Id).ToArray();
        var keys=Keys;
        return others.Length<50 && keys.Length==keys.Distinct().Count() &&
            !others.SelectMany(x=>x.Keys).Intersect(keys).Any();
    }
    internal bool Same(Routine old)=>Id==old.Id && Version==old.Version && Name==old.Name &&
        Phrases.SequenceEqual(old.Phrases) && Steps.SequenceEqual(old.Steps);
}

internal sealed record StepReceipt(Guid Operation,string State);
internal sealed record RoutineRun(Guid RunId,DateTimeOffset Started,Routine Frozen,StepReceipt[] Results)
{
    public int Cursor=>Array.FindIndex(Results,x=>x.State!="done");
    private RoutineRun Mark(int index,string value)
    {
        if(index<0 || index>=Results.Length || Cursor!=index)throw new InvalidDataException();
        var next=Results.ToArray();
        next[index]=next[index] with{State=value};
        return this with{Results=next};
    }
    internal RoutineRun Claim(int index)=>index>=0 && index<Results.Length && Results[index].State=="next"
        ?Mark(index,"pending"):throw new InvalidDataException();
    internal RoutineRun Finish(int index,string state)=>index>=0 && index<Results.Length &&
        Results[index].State=="pending" && state is "done" or "failed" or "unknown" or "stopped"
        ?Mark(index,state):throw new InvalidDataException();
    internal RoutineRun Interrupted()=>this with{Results=Results.Select(x=>x.State switch
    {
        "pending"=>x with{State="unknown"},"next"=>x with{State="stopped"},_=>x
    }).ToArray()};
    internal bool Matches(RoutineRun old)=>RunId==old.RunId && Frozen.Same(old.Frozen) && Results.SequenceEqual(old.Results);
}

internal sealed record RoutineBook(int Version,Routine[] Entries,RoutineRun[] Logs)
{
    internal static RoutineBook Empty=>new(1,[],[]);
    internal RoutineBook Reviewed()
    {
        if(Version!=1 || Entries==null || Logs==null || Entries.Length>50 || Logs.Length>100 ||
            Entries.Any(x=>x==null || x.Phrases==null || x.Steps==null) || Entries.Select(x=>x.Id).Distinct().Count()!=Entries.Length ||
            Logs.Any(r=>r==null || r.Frozen==null || r.Frozen.Steps==null || r.Results==null ||
                r.Frozen.Steps.Length!=r.Results.Length || r.Results.Any(s=>s==null || s.Operation==Guid.Empty ||
                    s.State is not ("done" or "next" or "pending" or "stopped" or "failed" or "unknown"))))
            throw new InvalidDataException();
        return this with{Logs=Logs.Select(r=>r.Interrupted()).ToArray()};
    }
    internal RoutineBook Put(Routine entry)
    {
        if(!entry.Acceptable(Entries))throw new InvalidDataException();
        return this with{Entries=[entry,..Entries.Where(x=>x.Id!=entry.Id)]};
    }
    internal RoutineBook Remove(Guid id)=>this with{Entries=Entries.Where(x=>x.Id!=id).ToArray(),
        Logs=Logs.Where(x=>x.Frozen.Id!=id).ToArray()};
    internal RoutineRun Begin(Routine entry)
    {
        if(!entry.Acceptable(Entries) || !Entries.Any(entry.Same))throw new InvalidDataException();
        var frozen=entry with{Phrases=[..entry.Phrases],Steps=[..entry.Steps]};
        return new(Guid.NewGuid(),DateTimeOffset.UtcNow,frozen,entry.Steps.Select(_=>new StepReceipt(Guid.NewGuid(),"next")).ToArray());
    }
    internal RoutineBook Keep(RoutineRun run)=>this with{Logs=[run,..Logs.Where(r=>r.RunId!=run.RunId).Take(99)]};
}
