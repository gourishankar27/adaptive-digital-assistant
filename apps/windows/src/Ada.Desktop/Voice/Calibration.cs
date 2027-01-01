using System.Diagnostics;
using System.Text.RegularExpressions;

namespace Ada.Desktop.Voice;

public sealed record CaptureDevice(string Id,string Label,uint Index)
{
    public override string ToString()=>Label;
    internal static uint Resolve(string? id,IReadOnlyList<CaptureDevice> devices)
    {
        if(devices.Count==0)throw new MicrophoneException(Microphone.Error(2));
        if(string.IsNullOrEmpty(id))return uint.MaxValue;
        var match=devices.Where(d=>d.Id==id).ToArray();
        if(match.Length!=1)throw new MicrophoneException("Input changed. Refresh the list and select one microphone.");
        return match[0].Index;
    }
}

internal interface IInputTools
{
    IReadOnlyList<CaptureDevice> Devices();
    string? Preferred {get;set;}
    IMicrophone OpenInput(string? id);
    IMicrophone OpenWake(string? id)=>OpenInput(id);
    string Recognize(float[] sound);
}

internal sealed record Meter(string Code,string Reason,DateTimeOffset ReadyAt,long? FirstWordMs,
    int? OnsetMs,int QuietMs,float Floor,float Peak,double Clipped,int Missing)
{
    internal string Summary=>$"{Reason}\nReady {ReadyAt:HH:mm:ss.fff} · first sound {(OnsetMs is {} ms?ms+" ms":"uncertain")} · quiet {QuietMs} ms · background {Floor:P1} · peak {Peak:P1} · clipped {Clipped:P2} · missing at least {Missing} samples · first decoded word {(FirstWordMs is {} n?n+" ms":"unavailable")}";
}

/// <summary>Seven seconds of volatile mono samples. Only level and timing leave this worker.</summary>
internal static class Calibration
{
    internal const string Sentence="Testing the microphone. The garden is green.";
    private const int Rate=SpeechLevel.Rate;
    internal static Meter Run(Func<IMicrophone> open,Func<float[],string>? read,Action<string> report,CancellationToken stop)
    {
        stop.ThrowIfCancellationRequested();
        var audio=new float[7*Rate];
        var size=0;
        var missing=0;
        float peak=0;
        int clipped=0;
        long? first=null;
        int? onset=null;
        var quiet=0;
        List<float> levels=[];
        var failed=false;
        var words="";
        DateTimeOffset ready;
        var clock=new Stopwatch();
        void Decode()
        {
            if(read==null || failed || size==0)return;
            stop.ThrowIfCancellationRequested();
            var copy=audio[..size];
            try
            {
                words=read(copy);
                if(!string.IsNullOrWhiteSpace(words))first??=clock.ElapsedMilliseconds;
            }
            catch(Exception ex) when(ex is not (OutOfMemoryException or OperationCanceledException)) {failed=true;}
            finally {Array.Clear(copy);}
        }
        try
        {
            using(var input=open())
            {
                using var release=stop.Register(input.Dispose);
                ready=DateTimeOffset.Now;
                clock.Start();
                report($"Ready at {ready:HH:mm:ss.fff} · speak after a short pause");
                var last=0L;
                var preview=false;
                while(size<audio.Length && clock.ElapsedMilliseconds<9000)
                {
                    stop.ThrowIfCancellationRequested();
                    var block=input.Next(75);
                    if(block==null)
                    {
                        if(clock.ElapsedMilliseconds-last<1200)continue;
                        missing+=Rate;break;
                    }
                    try
                    {
                        last=clock.ElapsedMilliseconds;
                        if(block.Length==0) {missing+=Rate/10; break;}
                        missing+=Math.Max(0,Rate/10-block.Length);
                        int n=Math.Min(audio.Length-size,block.Length);
                        var part=block.AsSpan(0,n);
                        part.CopyTo(audio.AsSpan(size));
                        foreach(var x in part)
                        {
                            var magnitude=Math.Abs(x);
                            peak=Math.Max(peak,magnitude);
                            if(magnitude>=.99f)clipped++;
                        }
                        for(int i=0;i+SpeechLevel.Frame<=n;i+=SpeechLevel.Frame)
                        {
                            var level=SpeechLevel.Energy(part.Slice(i,SpeechLevel.Frame));
                            levels.Add(level);
                            if(level<.004f)quiet+=20;
                            else onset??=(size+i)*1000/Rate;
                        }
                        size+=n;
                        report($"Recording · level {SpeechLevel.Energy(part):P0} · {Math.Max(0,7-size/Rate)} s left");
                    }
                    finally {Array.Clear(block);}
                    if(size>=Rate*2 && !preview) {preview=true; Decode();}
                }
            }
            stop.ThrowIfCancellationRequested();
            Decode();
            stop.ThrowIfCancellationRequested();
            var floor=levels.Count==0?0:levels.Order().ElementAt(levels.Count/10);
            var clipping=clipped/(double)Math.Max(1,size);
            var clean=Regex.Replace(words.ToLowerInvariant(),@"[^\p{L} ]","").Trim();
            var (code,reason)=Classify();
            return new(code,reason,ready,first,onset,quiet,floor,peak,clipping,missing);
            (string,string) Classify()
            {
                if(missing>0 || size<audio.Length)return ("gap","Sound is missing. Reconnect this input and retry.");
                if(clipping>.005)return ("clipped","Peaks hit the limit. Reduce input gain.");
                if(peak<.008f || onset==null)return ("low","Very little sound. Check mute or move closer.");
                if(floor>.022f)return ("noisy","Persistent background sound. Try a quieter spot.");
                if(onset<60)return ("onset","Sound begins at the boundary. Wait a moment after Ready to rule out a cut start.");
                if(read==null)return ("signal","Signal captured. Use the sentence check for recognition.");
                if(failed)return ("decoder","Signal captured. Check the local recognition files.");
                if(clean=="testing the microphone the garden is green")return ("clear","The sentence matched. Try dictating a draft.");
                if(clean.EndsWith("garden is green") && !clean.StartsWith("testing"))
                    return ("omission","The opening words were missing from recognition. Sound was captured. Retry with a short lead-in.");
                return ("uncertain","Recognition was uncertain. Try the same sentence once more.");
            }
        }
        finally {Array.Clear(audio);}
    }
}
