using Ada.Desktop.Voice;

namespace Ada.Client.Tests;

public sealed class InputTests
{
    internal sealed class Samples(float volume=.1f,float noise=.0003f,bool gap=false,bool cut=false) : IMicrophone
    {
        public readonly List<float[]> Blocks=[];
        public bool Closed;
        public float[]? Next(int waitMs)
        {
            var i=Blocks.Count;
            var block=Enumerable.Repeat(i>= (cut?0:10) && i<48 ? volume:noise,gap && i==25?840:1600).ToArray();
            Blocks.Add(block);
            return block;
        }
        public void Dispose()=>Closed=true;
    }

    [Theory]
    [InlineData(.10,.0003,false,false,"clear")]
    [InlineData(.001,.0001,false,false,"low")]
    [InlineData(1,.0003,false,false,"clipped")]
    [InlineData(.1,.056,false,false,"noisy")]
    [InlineData(.1,.0003,true,false,"gap")]
    [InlineData(.1,.0003,false,true,"onset")]
    public void Measured_signal_selects_one_step_and_zeroes_samples(float peak,float noise,bool gap,bool cut,string expected)
    {
        var source=new Samples(peak,noise,gap,cut);
        var updates=new List<string>();
        var result=Calibration.Run(()=>source,_=>Calibration.Sentence,updates.Add,default);
        Assert.Equal(expected,result.Code);
        Assert.True(result.ReadyAt!=default);
        Assert.True(result.FirstWordMs>=0);
        if(expected!="noisy")Assert.True(result.QuietMs>0);
        Assert.NotEmpty(updates);
        Assert.True(source.Closed);
        Assert.All(source.Blocks,x=>Assert.False(x.AsSpan().ContainsAnyExcept(0f)));
        Assert.DoesNotContain(Calibration.Sentence,result.ToString());
    }

    [Fact]
    public void Recognizer_omission_is_distinct_from_capture_loss_and_missing_decoder()
    {
        var result=Calibration.Run(()=>new Samples(),_=>{Thread.Sleep(40);return "garden is green";},_=>{},default);
        Assert.Equal("omission",result.Code);
        Assert.True(result.FirstWordMs>=35);
        Assert.Equal("decoder",Calibration.Run(()=>new Samples(),_=>throw new InvalidOperationException(),_=>{},default).Code);
        Assert.Equal("signal",Calibration.Run(()=>new Samples(),null,_=>{},default).Code);
        Assert.Equal(3,new uint[]{2,4,12}.Select(Microphone.Error).Distinct().Count());
        Assert.Throws<MicrophoneException>(()=>CaptureDevice.Resolve("removed",[]));
    }

    [Fact]
    public void No_local_check_makes_http_requests_or_writes_to_the_test_folder()
    {
        using var events=new Traffic();
        var folder=System.IO.Directory.GetCurrentDirectory();
        static string[] Entries(string root)=>System.IO.Directory.EnumerateFiles(root)
            .Select(f=>f+System.IO.File.GetLastWriteTimeUtc(f).Ticks).Order().ToArray();
        var before=Entries(folder);
        var count=events.Requests;
        _=Calibration.Run(()=>new Samples(),_=>Calibration.Sentence,_=>{},default);
        Assert.Equal(count,events.Requests);
        Assert.Equal(before,Entries(folder));
    }

    private sealed class Traffic:System.Diagnostics.Tracing.EventListener
    {
        public int Requests;
        private readonly int thread=Environment.CurrentManagedThreadId;
        protected override void OnEventSourceCreated(System.Diagnostics.Tracing.EventSource source)
        {
            if(source.Name=="System.Net.Http")EnableEvents(source,System.Diagnostics.Tracing.EventLevel.Informational);
        }
        protected override void OnEventWritten(System.Diagnostics.Tracing.EventWrittenEventArgs e)
        {
            if(thread==Environment.CurrentManagedThreadId && e.EventName=="RequestStart")Requests++;
        }
    }

    [Fact]
    public void Cancelling_releases_capture_and_skips_decoding()
    {
        using var source=new Samples();
        using var stop=new CancellationTokenSource();
        Assert.Throws<OperationCanceledException>(()=>Calibration.Run(()=>source,_=>throw new Exception(),_=>stop.Cancel(),stop.Token));
        Assert.True(source.Closed);
        Assert.All(source.Blocks,x=>Assert.False(x.AsSpan().ContainsAnyExcept(0f)));
    }
}
