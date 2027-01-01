using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Voice;

internal readonly record struct WakeSignals(bool? Powered,bool? Clear,bool? Quiet,long? IdleMs,bool? LoadOk)
{
    internal bool Good=>Powered==true && Clear==true && Quiet==true && IdleMs is >=0 and <600000 && LoadOk==true;
}

internal static class WakePolicy
{
    internal static bool Allows(ModePanel mode,DateTimeOffset instant)
    {
        if(!mode.Enabled || mode.Paused || mode.FocusUntil>0 || mode.Effective is not ("home" or "work"))return false;
        try
        {
            var local=TimeZoneInfo.ConvertTime(instant,TimeZoneInfo.FindSystemTimeZoneById(mode.Zone));
            int at=local.Hour*60+local.Minute;
            return mode.QuietStart<mode.QuietEnd ? at<mode.QuietStart || at>=mode.QuietEnd :
                at<mode.QuietStart && at>=mode.QuietEnd;
        }
        catch(Exception ex) when(ex is TimeZoneNotFoundException or InvalidTimeZoneException or ArgumentException){return false;}
    }

    // Second, explicitly enabled send policy accepts only a reviewed public-topic question.
    internal static bool Ordinary(string text)=>Regex.IsMatch(text,
        @"^(what is|what are|how does|explain) (a |an |the )?(solar system|planets|gravity|photosynthesis|electricity|water cycle|kalman filters|feedback loops|recursion|binary search|a magnet work|magnet work)[?.]?$",
        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    internal static bool Confirmed(string spoken,string expected)=>expected.Length>10 &&
        string.Equals(Regex.Replace(spoken.ToLowerInvariant(),@"[.,!?]","").Trim(),expected,StringComparison.Ordinal);
}

/// <summary>The trigger never becomes an identity. A match permits only one bounded local draft.</summary>
internal static class WakeCapture
{
    internal static string Run(IInputTools tools,string? preferred,Action matched,CancellationToken stop,bool verify=false)
    {
        stop.ThrowIfCancellationRequested();
        using var input=tools.OpenWake(preferred);
        using var release=stop.Register(input.Dispose);
        long window=Environment.TickCount64;
        int decodes=0;
        using var gate=new WakeGate(Decode);
        string Decode(float[] samples)
        {
            stop.ThrowIfCancellationRequested();
            if(Environment.TickCount64-window>60000){window=Environment.TickCount64;decodes=0;}
            if(++decodes>16)throw new MicrophoneException("Too much speech in the room. Wake paused.");
            var started=Environment.TickCount64;
            var result=tools.Recognize(samples);
            stop.ThrowIfCancellationRequested();
            if(Environment.TickCount64-started>4500)throw new MicrophoneException("Decoder under load. Wake paused.");
            return result;
        }

        float[] Next()
        {
            stop.ThrowIfCancellationRequested();
            var block=input.Next(1400);
            if(block==null || block.Length!=WakeGate.Block)
            {
                if(block!=null)Array.Clear(block);
                throw new MicrophoneException("The input changed. Check the microphone.");
            }
            return block;
        }

        Greeting? match=null;
        try
        {
            while(!verify && match==null)
            {
                var block=Next();
                try {match=gate.Push(block);}
                finally {Array.Clear(block);}
            }
            stop.ThrowIfCancellationRequested();
            matched();
            var limit=verify?45:130;
            var tail=new float[limit*WakeGate.Block];
            var size=0;
            var quiet=0;
            bool speech=false;
            try
            {
                for(int i=0;i<limit;i++)
                {
                    var block=Next();
                    try
                    {
                        block.CopyTo(tail,size);
                        size+=block.Length;
                        if(SpeechLevel.Energy(block)>.006f){speech=true;quiet=0;}
                        else quiet++;
                        if(quiet>=(speech?17:40))break;
                    }
                    finally {Array.Clear(block);}
                }
                stop.ThrowIfCancellationRequested();
                return verify ? Decode(tail) : match!.Complete(Decode,tail.AsSpan(0,size));
            }
            finally {Array.Clear(tail);}
        }
        finally {match?.Dispose();}
    }
}
