using Ada.Desktop.Models;
using Ada.Desktop.Voice;

namespace Ada.Client.Tests;

public sealed class ContinuingTests
{
    private sealed class Clip : IMicrophone
    {
        public int Count;
        public float[]? Next(int waitMs)
        {
            if(waitMs==0) return null;
            Count++;
            var sample= Count is >=3 and <=12 or >=163 and <=172 ? .07f : .0002f;
            return Enumerable.Repeat(sample,1600).ToArray();
        }
        public void Dispose(){}
    }

    [Fact]
    public void Extended_pause_retains_distinct_ends_with_same_capture_bounds()
    {
        string Simulate(bool continuous)
        {
            using var clip=new Clip();
            using var end=new CancellationTokenSource();
            return Listening.Run(clip,()=>samples=>
            {
                if(clip.Count>=178)end.Cancel();
                return samples.Max()<.01?"":clip.Count<160?"First":"Last";
            },new Progress<string>(),4000,end.Token,default,continuous);
        }
        Assert.Equal("First",Simulate(false));
        Assert.Equal("First Last",Simulate(true));
        Assert.False(Listening.IsOver(28000,15500,19500,true,true));
        Assert.True(Listening.IsOver(300000,0,0,true,true));
    }

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    [InlineData(2)]
    public async Task Twenty_interrupts_drain_before_resuming_unfinished_sentence(int at)
    {
        using var other=new CancellationTokenSource();
        for(var i=0;i<20;i++)
        {
            var text=new SentenceReader("Dr. Green begins. Number 3.5 comes next! End here?");
            var reached=new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
            using var interrupt=new CancellationTokenSource();
            var drained=false;
            var run=Task.Run(()=>text.Play((_,token)=>
            {
                if(text.Index!=at)return;
                reached.TrySetResult();
                token.WaitHandle.WaitOne(2000);
                drained=true;
            },interrupt.Token));
            await reached.Task.WaitAsync(TimeSpan.FromSeconds(3));
            var watch=System.Diagnostics.Stopwatch.StartNew();
            interrupt.Cancel();
            await run.WaitAsync(TimeSpan.FromSeconds(1));
            Assert.True(drained);
            Assert.True(watch.ElapsedMilliseconds<200);
            Assert.Equal(at,text.Index);
            var resumed=new List<string>();
            text.Play((s,_)=>resumed.Add(s),default);
            Assert.Equal(3-at,resumed.Count);
            Assert.Equal("End here?",resumed.Last());
            Assert.False(other.IsCancellationRequested);
        }
    }

    [Fact]
    public void Disconnection_cannot_advance_and_actions_do_not_become_continuation_drafts()
    {
        var read=new SentenceReader("One thing. Another.");
        Assert.Throws<System.IO.IOException>(()=>read.Play((_,_)=>throw new System.IO.IOException(),default));
        Assert.Equal(0,read.Index);
        Assert.False(TalkFlow.Restorable("Remind me at six",false));
        Assert.False(TalkFlow.Restorable("Outline steps",true));
        Assert.False(TalkFlow.Restorable("Uh huh",false));
        Assert.True(TalkFlow.Restorable("Explain vision",false));
        Assert.True(TalkFlow.Similar("Please explain the camera noise","please explain camera noise!",60000));
        Assert.False(TalkFlow.Similar("Repeat","Repeat",60001));
        Assert.False(TalkFlow.Similar("yes","no",60));
    }
}
