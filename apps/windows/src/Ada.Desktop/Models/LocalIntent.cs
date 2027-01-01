using System.Globalization;
using System.Text.RegularExpressions;

namespace Ada.Desktop.Models;

internal static class CommandNumbers
{
    private static readonly string[] Units="zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".Split(' ');
    private static readonly string[] Tens="zero ten twenty thirty forty fifty sixty seventy eighty ninety".Split(' ');
    internal static string Name(int n)=>n switch
    {
        <20=>Units[n],
        <100=>Tens[n/10]+(n%10==0?"":" "+Units[n%10]),
        100=>"one hundred",
        _=>"one hundred "+Name(n-100)
    };
    private static readonly Dictionary<string,int> Values=Enumerable.Range(0,121).ToDictionary(Name,x=>x);
    internal static int? Number(string text)
    {
        text=text.Trim().ToLowerInvariant().Replace('-',' ').Replace("hundred and ","hundred ");
        if(text is "a" or "an")return 1;
        if(Values.TryGetValue(text,out var n))return n;
        if(text.Length<=3 && int.TryParse(text,NumberStyles.None,CultureInfo.InvariantCulture,out n) && n<=120)return n;
        return null;
    }

    internal static int? Duration(string text)
    {
        var parts=Regex.Match(text,@"^([\da-z -]+?)[ -](second|minute|hour)s?$");
        if(!parts.Success || Number(parts.Groups[1].Value) is not int n || n<=0)return null;
        return n*(parts.Groups[2].Value switch {"minute"=>60,"hour"=>3600,_=>1});
    }

    internal static int? At(string text)
    {
        var m=Regex.Match(text,@"^(?:(quarter past|half past) )?([a-z]+|\d{1,2})(?::(\d{2}))?(?: ?([ap]m))?$");
        if(!m.Success || Number(m.Groups[2].Value) is not int h || h>23)return null;
        var minute=m.Groups[1].Value switch {"quarter past"=>15,"half past"=>30,_=>0};
        if(m.Groups[3].Success)
        {
            if(minute!=0 || Number(m.Groups[3].Value) is not int v || v>59)return null;
            minute=v;
        }
        if(m.Groups[4].Success)
        {
            if(h is 0 or >12)return null;
            h=h%12+(m.Groups[4].Value=="pm"?12:0);
        }
        return h*60+minute;
    }
}

/// <summary>Only a deliberate, owner-originated submission can reach this parser.</summary>
internal sealed record LocalIntent(string Family,string Action,string Text="",int Size=0)
{
    internal static string? Body(DraftOrigins draft)
    {
        if(draft.Text.Length is 0 or >320 || draft.Codes.Length!=draft.Text.Length ||
           draft.Codes.Any(c=>c is not ('T' or 'V' or 'D')) || draft.Text.Any(char.IsControl))return null;
        var text=Regex.Replace(draft.Text.Trim(),@"\s+"," ").Replace('’','\'');
        if(text.IndexOfAny(['"','“','”','‘','\u0060',';','/','\\','<','>','&'])>=0 ||
            Regex.IsMatch(text,@"\b(and then|then|after that|also|and (open|send|close|play|pause|start|stop|set|delete|read|switch|run|save|turn))\b",RegexOptions.IgnoreCase))return null;
        if(text.EndsWith('?') && !Regex.IsMatch(text,@"^(?:(?:hey |hello )?ada,? )?(?:what|how|when|will|do|is)\b",RegexOptions.IgnoreCase))return null;
        text=Regex.Replace(text.TrimEnd('.','!','?'),@"^(?:(?:hey |hello )?ada,? )?(?:please,? )?|,? please$", "", RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
        return text.IndexOfAny(['?','!'])>=0?null:text.Trim();
    }

    internal static LocalIntent? Read(DraftOrigins draft)
    {
        if(Body(draft) is not {} body)return null;
        var key=body.ToLowerInvariant();
        switch(key)
        {
            case "stop speaking":case "stop reading":case "stop talking":return new("ada","silence");
            case "read aloud":case "read that aloud":case "read the last answer":return new("ada","speak");
            case "stop":return new("ada","choose");
            case "i'm busy":case "i am busy":return new("ada","busy");
            case "stop after this item":case "stop after this song":case "stop after this track":return new("later","end");
            case "time":case "what time is it":case "what's the time":case "tell me the time":return new("clock","time");
            case "date":case "today's date":case "what day is it":case "what is the date":return new("clock","date");
            case "show memories":case "list my memories":return new("content","memories");
            case "time remaining":case "show timers":case "list timers":case "timer remaining":case "how much time is left":return new("remaining","list");
            case "cancel timer":return new("remaining","cancel");
            case "pause music":case "pause playback":case "pause":return new("transport","pause");
            case "stop music":case "stop playback":return new("transport","stop");
            case "resume music":case "play music":case "resume playback":return new("transport","play");
            case "next track":case "skip track":case "next song":return new("transport","next");
            case "previous song":case "previous track":return new("transport","previous");
            case "what is playing":case "what's playing":case "show playing item":case "playing item":case "current song":return new("position","item");
            case "show position":case "what is my position":case "playback position":return new("position","position");
            case "volume up":case "volume down":case "mute":case "unmute":return new("sound",key);
            case "mute sound":case "unmute sound":return new("sound",key.Split(' ')[0]);
            case "quiet mode":case "end quiet mode":return new("mode",key=="quiet mode"?"quiet":"unquiet");
            case "focus":case "focus mode":return new("mode","focus",Size:25);
            case "end focus":return new("mode","focus",Size:0);
        }
        Match M(string pattern)=>Regex.Match(key,"^"+pattern+"$");
        if(M(@"stop(?: music| playback| playing)? (in|at) (.+)") is {Success:true} later)
        {
            var at=later.Groups[1].Value=="at";
            var n=at?CommandNumbers.At(later.Groups[2].Value):CommandNumbers.Duration(later.Groups[2].Value);
            return n.HasValue?new("later",at?"at":"after",Size:n.Value):null;
        }
        if(M(@"(?:set |start )?(?:a )?timer at (.+)") is {Success:true} when &&
            CommandNumbers.At(when.Groups[1].Value) is int time)return new("timer","at",Size:time);
        if(M(@"(?:(?:(?:set|start) )?(?:a )?timer for (.+?)|(?:set (?:a )?)?(.+?) timer)(?: (?:named|called) ([\p{L}\d -]{1,40}))?") is {Success:true} timer &&
            CommandNumbers.Duration(timer.Groups[1].Value+timer.Groups[2].Value) is int length)
            return new("timer","after",timer.Groups[3].Value,length);
        if(M(@"(show|cancel) timer ([\p{L}\d -]{1,40})") is {Success:true} named)
            return new("remaining",named.Groups[1].Value=="show"?"list":"cancel",named.Groups[2].Value);
        if(M(@"(rewind|go back|skip ahead|go forward|forward|seek to) (.+)") is {Success:true} seek &&
            CommandNumbers.Duration(seek.Groups[2].Value) is int amount)
            return new("seek",seek.Groups[1].Value=="seek to"?"absolute":"relative",Size:seek.Groups[1].Value is "rewind" or "go back"?-amount:amount);
        if(M(@"(?:set )?volume (?:to )?(.+?)(?: percent|%)?") is {Success:true} sound &&
            CommandNumbers.Number(sound.Groups[1].Value) is int volume && volume<=100)
            return new("sound","level",Size:volume);
        if(M(@"(?:switch to |turn on )?(home|public|auto|work) mode") is {Success:true} mode)return new("mode",mode.Groups[1].Value);
        if(M(@"focus for (.+)") is {Success:true} focus && CommandNumbers.Duration(focus.Groups[1].Value) is int seconds &&
            seconds<=10800 && seconds%60==0)return new("mode","focus",Size:seconds/60);
        if(M(@"(?:open|go to|show) (chat|today|journal|memory|settings|documents|mind|laptop|workshop)") is {Success:true} page)
            return new("navigate",page.Groups[1].Value);
        if(M(@"(take a note|note|save a note|search my notes for|search for|find) ([\p{L}\p{N}' -]{1,220})") is {Success:true} payload &&
            !Regex.IsMatch(key,@"\b(and|or|but|instead)\b"))
            return new("content",payload.Groups[1].Value.EndsWith("note")?"note":"search",body[payload.Groups[2].Index..]);
        return null;
    }
}
