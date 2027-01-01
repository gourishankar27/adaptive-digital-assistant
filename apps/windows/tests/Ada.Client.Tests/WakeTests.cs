using Ada.Desktop.Voice;

namespace Ada.Client.Tests;

public sealed class WakeTests
{
    [Theory]
    [InlineData("Hey, Ada! testing two","testing two")]
    [InlineData("HELLOADA, keep this","keep this")]
    [InlineData("Hello Ada.","")]
    [InlineData("Yesterday, I said hello Ada.",null)]
    [InlineData("Hey data analysis",null)]
    [InlineData("Hey Adam.",null)]
    [InlineData("Hello, Jane",null)]
    public void Only_first_words_activate(string input,string? expected)=>Assert.Equal(expected,WakeGate.Following(input));

    [Fact]
    public void Unknown_state_playback_calls_lock_battery_and_stale_presence_veto()
    {
        var good=new WakeSignals(true,true,true,30000,true);
        Assert.True(good.Good);
        foreach(var bad in new[]{good with{Powered=false},good with{Powered=null},good with{Clear=false},
            good with{Quiet=null},good with{Quiet=false},good with{IdleMs=600000},good with{LoadOk=false}})
            Assert.False(bad.Good);
        var mode=new ModePanel("home","UTC",1320,480,true,false,false,true,Guid.NewGuid(),"home","test",1,1,0);
        var noon=DateTimeOffset.UnixEpoch.AddHours(12);
        Assert.True(WakePolicy.Allows(mode,noon));
        foreach(var bad in new[]{mode with{Paused=true},mode with{Zone="invalid"},mode with{Effective="public"},mode with{FocusUntil=5}})
            Assert.False(WakePolicy.Allows(bad,noon));
        Assert.False(WakePolicy.Allows(mode,noon.AddHours(11)));
        foreach(string untrusted in new[]{"Approve that","delete the draft","Read my private mail","TV says send","Explain binary search and run it"})
            Assert.False(WakePolicy.Ordinary(untrusted));
        Assert.True(WakePolicy.Ordinary("What is gravity?"));
        Assert.False(WakePolicy.Confirmed("Send","send violet lantern"));
        Assert.False(WakePolicy.Confirmed("Please send violet lantern","send violet lantern"));
        Assert.True(WakePolicy.Confirmed("Send violet lantern.","send violet lantern"));
    }

    [Fact]
    public void Review_grammar_accepts_only_exact_public_questions_and_issued_phrases()
    {
        string[] subjects=["the solar system","planets","gravity","photosynthesis","electricity","the water cycle","Kalman filters","feedback loops","recursion","binary search"];

        foreach(var subject in subjects)
        foreach(var frame in new[]{"What is ","explain ","Explain ","WHAT IS "})
        {
            var text=frame+subject+"?";
            Assert.True(WakePolicy.Ordinary(text));
            Assert.False(WakePolicy.Ordinary("She asked "+text));
            Assert.False(WakePolicy.Ordinary(text+" Open mail"));
            Assert.False(WakePolicy.Ordinary("“"+text+"”"));
            Assert.False(WakePolicy.Ordinary("explan "+text));
        }
        foreach(var color in new[]{"blue","red","green","gold","purple"})
        foreach(var noun in new[]{"window","garden","river","planet","table","forest","apple","paper"})
        {
            var phrase="send "+color+" "+noun;
            Assert.True(WakePolicy.Confirmed(phrase+"!",phrase));
            Assert.False(WakePolicy.Confirmed("They said "+phrase,phrase));
            Assert.False(WakePolicy.Confirmed(phrase+" now",phrase));
        }
    }

    [Fact]
    public void Gated_windows_are_bounded_and_rejected_audio_is_wiped()
    {
        float[]? decoded=null;
        using var gate=new WakeGate(sound=>{decoded=sound;return "not a greeting";});
        for(var i=0;i<100;i++)
        {
            Assert.Null(gate.Push(new float[1600]));
            Assert.True(gate.Buffered<=32000);
        }
        Assert.Null(decoded);
        for(var i=0;i<20;i++)Assert.Null(gate.Push(Enumerable.Repeat(.3f,1600).ToArray()));
        Assert.NotNull(decoded);
        Assert.False(decoded.AsSpan().ContainsAnyExcept(0f));
        Assert.True(gate.Buffered<=32000);
        gate.Dispose();
        Assert.Equal(0,gate.Buffered);
    }
}
