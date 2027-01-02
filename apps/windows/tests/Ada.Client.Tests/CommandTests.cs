using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using System.Diagnostics;
using System.IO;
using System.Text;

namespace Ada.Client.Tests;

public sealed class CommandTests
{
    [Fact]
    public void AllNamedCommandsReachOnlyTheirLocalFamily()
    {
        var phrases=new Dictionary<string,string[]>{
            ["transport"]=["play","pause","next","previous","skip this song"],
            ["seek"]=["back 30 seconds","forward 30 seconds","go to 2:15"],
            ["position"]=["what's playing"],["later"]=["stop in 20 minutes"],
            ["sound"]=["volume 30","louder","quieter","mute","unmute","turn it up","set the volume to 40 percent"],
            ["timer"]=["ten minute timer","timer for pasta 9 minutes","start a 5 minute timer called tea"],
            ["remaining"]=["how long left","cancel the timer"],
            ["clock"]=["time","date","weekday","what time is it"],
            ["mode"]=["quiet for an hour","quiet until six","stop quiet","focus 25 minutes","home","work","public"],
            ["content"]=["note: buy milk","read my notes","search for a kite"],
            ["navigate"]=["new chat","open today","open memory","open the memory list"],
            ["ada"]=["read that aloud","stop reading","I'm busy","I'm free"]
        };
        foreach(var (family,lines) in phrases)
            foreach(var line in lines)
                foreach(var variant in new[]{line,"Ada, "+line+", please.",line+" please"})
                {
                    Assert.True(LocalIntent.Read(DraftOrigins.From(variant,'T'))?.Family==family,variant);
                    Assert.Null(LocalIntent.Read(DraftOrigins.From(variant,'P')));
                }
        static LocalIntent? Read(string line)=>LocalIntent.Read(DraftOrigins.From(line,'T'));
        Assert.Equal(new LocalIntent("timer","after","tea",300),Read("Start a 5 minute timer called tea"));
        Assert.Equal(new LocalIntent("timer","after","pasta",540),Read("timer for pasta 9 minutes"));
        Assert.Equal(135,Read("go to 2:15")?.Size);
        Assert.Equal(-30,Read("back 30 seconds")?.Size);
        Assert.Equal("Buy Milk",Read("Note: Buy Milk, please.")?.Text);
        Assert.Equal(40,Read("Set the volume to 40 percent")?.Size);
        foreach(var text in new[]{"go to 2:60","play when I get home","louder and then next","Should I pause my studies?",
            "I plan to work","close the largest program","set the volume to 101 percent","quiet until 25:00","start a timer tomorrow"})
            Assert.Null(Read(text));
    }
    private static readonly (string Family,string[] Cases)[] Groups=[
        ("transport",["pause music","play music","stop playback","next track","previous song","skip track","pause playback","resume music"]),
        ("seek",["go back thirty seconds","skip ahead 5 seconds","seek to 45 seconds","rewind 2 minutes","go forward 1 minute","go back a minute","forward twenty seconds","go back 10 seconds"]),
        ("position",["what is playing","what's playing","show playing item","show position","what is my position","playing item","playback position","current song"]),
        ("sound",["mute","unmute","volume 30","set volume to seventy","volume up","volume down","mute sound","volume 0 percent"]),
        ("timer",["ten-minute timer","set a timer for two minutes","timer for 60 seconds","one hour timer","start a timer for 1 minute","25 minute timer called tea","timer at quarter past six","set a timer for twenty five minutes named eggs"]),
        ("remaining",["time remaining","show timers","list timers","show timer tea","timer remaining","cancel timer tea","how much time is left","cancel timer"]),
        ("later",["stop in ten minutes","stop after this song","stop music in 10 minutes","stop at quarter past six","stop after this item","stop playing in an hour","stop after this track","stop playback in 30 seconds"]),
        ("clock",["what time is it","time","date","today's date","what day is it","what's the time","tell me the time","what is the date"]),
        ("mode",["home mode","work mode","switch to public mode","turn on auto mode","focus for 30 minutes","end focus","quiet mode","end quiet mode"]),
        ("navigate",["open Today","show memory","open settings","go to chat","open mind","open journal","open documents","open laptop"]),
        ("content",["note check the circuit","take a note buy flowers","save a note call Sam","search for circuits","find voltage","search my notes for circuits","show memories","list my memories"]),
        ("ada",["stop speaking","stop reading","read aloud","read that aloud","read the last answer","I'm busy","stop","stop talking"])
    ];

    [Fact]
    public void Full_utterance_only_for_each_local_command_family()
    {
        var times=new List<double>();
        foreach(var (family,phrases) in Groups)
        foreach(var phrase in phrases)
        foreach(var frame in new[]{"{0}","Please {0}.","Hey Ada, {0}!","Hello Ada, please {0}.","Ada, {0} please."})
        {
            var text=string.Format(frame,phrase);
            var clock=Stopwatch.StartNew();
            var match=LocalIntent.Read(DraftOrigins.From(text,'T'));
            times.Add(clock.Elapsed.TotalMilliseconds);
            Assert.True(match?.Family==family,text+" => "+match?.Family);
            foreach(var bad in new[]{'P','B','Q','R','?'})Assert.Null(LocalIntent.Read(DraftOrigins.From(text,bad)));
            foreach(var bad in new[]{"I once said "+phrase,"“"+text+"”",phrase+" and then open mail","would "+phrase+" work?",text+"\n"+text,"pleaze "+text})
                Assert.Null(LocalIntent.Read(DraftOrigins.From(bad,'T')));
        }
        Assert.True(times.Order().ElementAt(456)<100);
        Assert.Null(LocalIntent.Read(DraftOrigins.From("quote stop speaking",'T')));
        Assert.Null(LocalIntent.Read(new("stop","TTPT")));
        Assert.Null(LocalIntent.Read(DraftOrigins.From("launch powershell",'T')));
        Assert.Null(LocalIntent.Read(DraftOrigins.From("open today?",'T')));
        Assert.Null(LocalIntent.Read(DraftOrigins.From("volume 121",'T')));
        Assert.Null(LocalIntent.Read(DraftOrigins.From("stop in zero minutes",'T')));
        Assert.Equal("later",LocalIntent.Read(DraftOrigins.From("stop in one minute",'V'))?.Family);
    }

    [Fact]
    public void Numbers_and_clock_boundaries()
    {
        for(var n=0;n<=120;n++)
        {
            Assert.Equal(n,CommandNumbers.Number(n.ToString()));
            Assert.Equal(n,CommandNumbers.Number(CommandNumbers.Name(n)));
        }
        Assert.Equal(115,CommandNumbers.Number("one hundred and fifteen"));
        Assert.Null(CommandNumbers.Number("13.1"));
        Assert.Equal(375,CommandNumbers.At("quarter past six"));
        Assert.Equal(1095,CommandNumbers.At("6:15 pm"));
        Assert.Null(CommandNumbers.At("29:30"));
    }

    [Fact]
    public void Protected_deadlines_survive_relaunch_ignore_clock_edits_and_signal_once()
    {
        var root=Directory.CreateTempSubdirectory("ada-timers-");
        try
        {
            var owner=Guid.NewGuid();
            var scope=Guid.NewGuid();
            Vault<TimerState> Box(Guid id)=>new(root.FullName,"timers","fixture",id,scope);
            var key=Guid.NewGuid();
            var first=new Deadlines(Box(owner));
            Assert.True(first.Add(key,"secret fixture label",100000,500,60));
            Assert.False(first.Add(key,"secret fixture label",100000,500,60));
            Assert.Empty(first.Due(900000,505));
            Assert.Empty(new Deadlines(Box(Guid.NewGuid())).List(100050,555));
            var file=Assert.Single(root.GetFiles());
            Assert.DoesNotContain("secret fixture label",Encoding.UTF8.GetString(File.ReadAllBytes(file.FullName)));
            var after=new Deadlines(Box(owner));
            Assert.Equal(30,Assert.Single(after.List(130000,0)).Seconds);
            Assert.Single(after.Due(130001,30500));
            Assert.Empty(after.Due(900000,45000));
            var reopened=new Deadlines(Box(owner));
            Assert.Empty(reopened.Due(900000,900000));
            Assert.False(reopened.Add(key,"secret fixture label",100000,500,60));
            File.WriteAllBytes(file.FullName,[0,1,2]);
            Assert.Throws<InvalidDataException>(()=>Box(owner).Load());
        }
        finally {foreach(var file in root.GetFiles())file.Delete();root.Delete();}
    }
}
