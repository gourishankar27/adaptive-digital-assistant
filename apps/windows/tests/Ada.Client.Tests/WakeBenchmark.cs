using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using Ada.Desktop.Voice;

namespace Ada.Client.Tests;

/// <summary>Explicit, offline only. Neither audio endpoint nor microphone is used.</summary>
public sealed class WakeBenchmark
{
    private sealed class Synthetic : IDisposable
    {
        private static dynamic Make(string cls)=>Activator.CreateInstance(Type.GetTypeFromProgID("SAPI."+cls,true)!)!;
        private readonly dynamic synth=Make("SpVoice");
        public float[] Clip(int person,int rate,string text)
        {
            dynamic list=synth.GetVoices();
            dynamic stream=Make("SpMemoryStream");
            dynamic format=Make("SpAudioFormat");
            format.Type=18;
            stream.Format=format;
            synth.Voice=list.Item(person);
            synth.Rate=rate;
            synth.AudioOutputStream=stream;
            if(!ReferenceEquals(synth.AudioOutputStream,stream) || synth.AudioOutputStream.Format.Type!=18)
                throw new InvalidOperationException("No isolated in-memory SAPI stream.");
            synth.Speak(text,0);
            byte[] data=stream.GetData();
            try
            {
                var samples=new float[data.Length/2];
                for(int i=0;i<samples.Length;i++)samples[i]=BitConverter.ToInt16(data,2*i)/32768f;
                return samples;
            }
            finally
            {
                Array.Clear(data);
                Marshal.FinalReleaseComObject(format);
                Marshal.FinalReleaseComObject(list);
                Marshal.FinalReleaseComObject(stream);
            }
        }
        public void Dispose()=>Marshal.FinalReleaseComObject(synth);
    }

    // The normal suite tests isolation without opening any installed speech files.
    [Fact]
    public void Offline_synthetic_controls()
    {
        var directory=Environment.GetEnvironmentVariable("ADA_SYNTHETIC_WAKE");
        if(string.IsNullOrEmpty(directory))return;
        Assert.Equal("synthetic-parakeet",Path.GetFileName(directory));
        var target=Path.Combine(directory,"benchmark.txt");
        using var log=new StreamWriter(new FileStream(target,FileMode.CreateNew,FileAccess.Write,FileShare.Read)){AutoFlush=true};
        using var maker=new Synthetic();
        using var recognizer=new Parakeet(new PinnedFiles(directory,ParakeetFiles.Pinned),()=>throw new InvalidOperationException("Physical capture is forbidden."));
        IInputTools tools=recognizer;
        using var proc=Process.GetCurrentProcess();
        var random=new Random(8051);
        string[] commands=["",", purple lantern"," tell me about planets"," green bicycle"];
        string[] confusable=["Hey I ate a sandwich","Hello I ate a pear","Hey Adam","Hi Ava","Hey data","Hello Adam","Hello there","Hey David","Hey Eva","They ate a","Hello beta","A day later",
            "Hey Anna","Hello Aiden","Hey Ida","Hey agent","Hello Ava","Yellow radar","A data sheet","Today at eight","Hate a delay","Hey radar"];
        var negative=0;
        var calls=0;
        var miss=0;
        var total=0;
        var joined=0;
        var retained=0;
        var negatives=0;
        var measured=0L;
        long cpu=0;
        string Decode(float[] sound)
        {
            calls++;
            var text=tools.Recognize(sound);
            return text;
        }
        using var gate=new WakeGate(Decode);
        string? Feed(float[] source,float noise,bool trial)
        {
            string? match=null;
            int n=0;
            int count=(source.Length+1599)/1600+13;
            var buffer=new float[1600];
            var before=proc.TotalProcessorTime.Ticks;
            for(int i=0;i<count;i++)
            {
                for(int j=0;j<buffer.Length;j++)
                {
                    var pos=(i-3)*1600+j;
                    buffer[j]=(pos>=0 && pos<source.Length?source[pos]:0f)+noise*(float)(random.NextDouble()*2-1);
                }
                if(gate.Push(buffer) is {} found)
                {
                    var start=Math.Clamp((i-2)*1600,0,source.Length);
                    match=trial && start<source.Length?found.Complete(Decode,source.AsSpan(start)):found.Text;
                    found.Dispose();
                    n++;
                }
            }
            cpu+=proc.TotalProcessorTime.Ticks-before;
            measured+=(long)count*1600;
            if(!trial)negative+=n;
            Array.Clear(buffer);
            Array.Clear(source);
            return match;
        }
        foreach(int rate in new[]{-2,0,3})
        foreach(float noise in new[]{.0004f,.007f})
        {
            var start=miss;
            var openings=retained;
            foreach(var word in new[]{"Hello Ada","Hey Ada"})
            foreach(var command in commands)
            for(int person=0;person<2;person++)
            {
                total++;
                var result=Feed(maker.Clip(person,rate,word+command),noise,true);
                if(result==null)miss++;
                if(command!="")
                {
                    joined++;
                    var first=command.TrimStart(',', ' ').Split(' ')[0];
                    if(result?.Contains(first,StringComparison.OrdinalIgnoreCase)==true)retained++;
                }
                gate.Reset();
            }
            log.WriteLine($"Rate {rate} noise {noise} recall {16-miss+start}/16, joined opening {retained-openings}/12");
        }
        int heldout=0,missed=0;
        foreach(int rate in new[]{-1,1})
        foreach(var noise in new[]{.001f,.005f})
        foreach(var word in new[]{"Hello Ada","Hey Ada"})
        foreach(var request in new[]{" what is gravity?",", open the blue notebook"})
        for(int person=0;person<2;person++)
        {
            var result=Feed(maker.Clip(person,rate,word+request),noise,true);
            heldout++;
            if(result==null)missed++;
            gate.Reset();
        }
        log.WriteLine($"Unseen phrases at intermediate rates {heldout-missed}/{heldout}");
        foreach(var words in confusable)
        foreach(var ending in new[]{" today."," near the garden."})
        foreach(int rate in new[]{-2,0,3})
        for(int person=0;person<2;person++)
        {
            Feed(maker.Clip(person,rate,words+ending),.002f,false);
            negatives++;
        }
        log.WriteLine($"Confusables {negatives}, false {negative}, total decoder calls {calls}");
        // Eight full hours of 16 kHz generated negative audio at real sample resolution.
        var baseline=proc.TotalProcessorTime.Ticks;
        var startClock=Stopwatch.StartNew();
        var block=new float[1600];
        for(var i=0;i<8*36000;i++)
        {
            var gain=i%12000<6000?.001:.004;
            for(var j=0;j<block.Length;j++)block[j]=(float)((random.NextDouble()*2-1)*gain);
            if(i%1871==0)block.AsSpan(0,160).Fill(.10f);
            if(gate.Push(block) is {} falseAlarm){negative++;falseAlarm.Dispose();}
        }
        Array.Clear(block);
        var elapsed=TimeSpan.FromTicks(proc.TotalProcessorTime.Ticks-baseline);
        var utilization=elapsed.TotalSeconds/(8*3600)*100/Environment.ProcessorCount;
        var decoding=TimeSpan.FromTicks(cpu).TotalSeconds/(measured/16000.0)*100/Environment.ProcessorCount;
        var all=(elapsed.TotalSeconds+TimeSpan.FromTicks(cpu).TotalSeconds)/(8*3600+measured/16000.0)*100/Environment.ProcessorCount;
        log.WriteLine($"8 negative hours, accelerated in {startClock.Elapsed.TotalSeconds:F1} s. CPU seconds {elapsed.TotalSeconds:F3}, logical processors {Environment.ProcessorCount}, quiet {utilization:F4}%, dense speech {decoding:F3}%, overall {all:F4}% of simulated real time");
        log.WriteLine($"Recall {total-miss}/{total}, miss {100d*miss/total:F1}%, joined opening {retained}/{joined}, false {negative}/8h ({negative/8d:F3}/hour)");
        Assert.True(total-miss>=.90*total);
        Assert.True(negative<=8);
        Assert.True(all<=5);
        Assert.True(heldout-missed>=.9*heldout);
    }
}
