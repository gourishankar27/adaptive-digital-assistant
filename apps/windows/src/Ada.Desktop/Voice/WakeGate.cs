using System.Text.RegularExpressions;

namespace Ada.Desktop.Voice;

internal sealed record Greeting(string Text,float[] Prefix):IDisposable
{
    public void Dispose()=>Array.Clear(Prefix);

    // On a wake only, decode across the boundary once, including the first following syllable.
    public string Complete(Func<float[],string> read,ReadOnlySpan<float> tail)
    {
        if(tail.IsEmpty)return Text;
        float[] all=[..Prefix,..tail];
        try
        {
            var joined=WakeGate.Following(read(all));
            return !string.IsNullOrWhiteSpace(joined)?joined:Text;
        }
        finally {Array.Clear(all);}
    }
}

/// <summary>Two seconds including pre-roll, bounded attempts. Only likely speech reaches the decoder.</summary>
internal sealed class WakeGate(Func<float[],string> read):IDisposable
{
    internal const int Block=1600;
    private readonly float[] audio=new float[20*Block];
    private int size,active,quiet,hold;
    private float floor=.002f;
    private static readonly Regex prefix=new(@"^\s*(?:hey|hello)[\s,!.–—-]*ada\b[\s,:.!?–—-]*",
        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    internal static string? Following(string text)=>prefix.Match(text) is {Success:true} m?text[m.Length..].Trim():null;
    internal int Buffered=>size;

    internal Greeting? Push(ReadOnlySpan<float> block)
    {
        if(block.Length!=Block)throw new MicrophoneException("Capture changed. Check the input before arming again.");
        if(hold>0) {hold--;return null;}
        if(active==0 && size>=2*Block)
        {
            audio.AsSpan(Block,Block).CopyTo(audio);
            Array.Clear(audio,Block,Block);
            size=Block;
        }
        var energy=SpeechLevel.Energy(block);
        var voiced=energy>Math.Max(.006f,3*floor);
        if(active==0 && !voiced)floor=Math.Clamp(.8f*floor+.2f*energy,.0004f,.03f);
        block.CopyTo(audio.AsSpan(size));
        size+=Block;
        if(active==0 && !voiced)return null;
        if(voiced)active++;
        quiet=voiced?0:quiet+1;
        if(size<audio.Length && !(quiet>=3 && size>=8*Block))return null;
        var sample=audio[..size];
        try
        {
            if(active<3)return null;
            var first=read(sample);
            var continuation=Following(first);
            if(continuation==null && first.TrimStart().StartsWith("he",StringComparison.OrdinalIgnoreCase))
            {
                // A second, slower pass is limited to a possible greeting.
                var slower=new float[sample.Length*5/4];
                try
                {
                    for(int i=0;i<slower.Length;i++)
                    {
                        var at=i*4/5;
                        var ratio=(i*4%5)*.2f;
                        slower[i]=sample[at]*(1-ratio)+sample[Math.Min(at+1,sample.Length-1)]*ratio;
                    }
                    var second=read(slower);
                    continuation=Following(second);
                    // A fast joined pronunciation may resolve as a sequence of homophones.
                    // Require independent agreement on both passes. Never accept names such as Adam or Ida.
                    if(continuation==null)
                    {
                        const string fast=@"^\s*(?:hey|hello)[, ]+ate a\b[\s,:.!?–—-]*";
                        var m=Regex.Match(first,fast,RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
                        if(m.Success && Regex.IsMatch(second,fast,RegexOptions.IgnoreCase|RegexOptions.CultureInvariant))
                            continuation=first[m.Length..].Trim();
                    }
                }
                finally {Array.Clear(slower);}
            }
            return continuation==null?null:new Greeting(continuation,[..sample]);
        }
        finally
        {
            Array.Clear(sample);
            Array.Clear(audio);
            size=quiet=active=0;
            hold=2;
        }
    }

    internal void Reset()
    {
        Array.Clear(audio);
        size=quiet=hold=active=0;
        floor=.002f;
    }
    public void Dispose()=>Reset();
}
