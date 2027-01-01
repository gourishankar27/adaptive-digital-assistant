using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using System.IO;

namespace Ada.Client.Tests;

public sealed class RoutineTests
{
    internal static readonly Guid Station=Guid.NewGuid();
    internal static Routine Plan()=>new(Guid.NewGuid(),1,"Study session",["begin the seminar"],
        [new("app","calculator",Station),new("wait","1"),new("memory","")]);
    [Fact]
    public void Reject_unsupported_steps_and_conflicting_normalized_triggers()
    {
        foreach(var step in new RoutineStep[]{new("app","shell",Station),new("app","calculator --unsafe",Station),
            new("app","powershell.exe",Station),new("app","calculator"),new("app","calculator",Station,2),
            new("web","http://invalid.test"),new("web","https://user:pw@example.org"),
            new("web","https://example.org/path?key=value"),new("web","https://127.0.0.1/start"),
            new("web","https://example.org/run.exe"),new("web","file:///folder"),
            new("wait","601"),new("wait","0"),new("wait","-1"),new("question","password=b"),
            new("command","run something"),new("command","stop"),new("command","open memory"),
            new("command","delete everything"),new("command","focus for 181 minutes"),new("close","window"),
            new("script","hello"),new("routine","recursion"),new("command","kill a task"),new("speech","\n"),
            new("memory","parameter"),new("memory","",Station)})
            Assert.False(step.Valid,step.Kind);
        foreach(var step in new RoutineStep[]{new("web","https://example.org/review"),new("wait","600"),
            new("command","focus for 30 minutes"),new("command","public mode"),new("command","date"),
            new("question","Why is a wheel round?"),new("speech","Ready"),new("app","workspace",Station)})
            Assert.True(step.Valid,step.Kind);
        var saved=Plan();
        Assert.True(saved.Acceptable([]));
        foreach(var trigger in new[]{"please set a timer for 5 seconds","open Memory","hello Ada, pause","play a song",
            "weather","The other one","BEGIN THE SEMINAR","begin   the seminar","ｂegin the seminar","begin-the-seminar",
            "delete a note","run program","hello;restart"})
            Assert.False((Plan() with{Name="Other",Phrases=[trigger]}).Acceptable([saved]),trigger);
        Assert.False((saved with{Version=2}).Acceptable([]));
        Assert.False((saved with{Steps=Enumerable.Repeat(saved.Steps[0],21).ToArray()}).Acceptable([]));
        Assert.False(saved.Acceptable(Enumerable.Range(0,50).Select(i=>Plan() with{Name="Work "+i,Phrases=[]}).ToArray()));
        Assert.False(saved.Steps[0].Available(Guid.NewGuid(),["calculator"]));
        Assert.False(saved.Steps[0].Available(Station,["workspace"]));
        Assert.True(saved.Steps[0].Available(Station,["calculator"]));
    }

    [Fact]
    public void Crash_or_stop_never_replays_a_frozen_step()
    {
        var dir=Directory.CreateTempSubdirectory("ada-routine-");
        try
        {
            var store=new Vault<RoutineBook>(dir.FullName,"routines","test",Guid.NewGuid(),Guid.NewGuid());
            var plan=Plan();
            var book=RoutineBook.Empty.Put(plan);
            var frozen=book.Begin(plan);
            Assert.Throws<InvalidDataException>(()=>book.Begin(plan with{Name="replaced"}));
            for(int at=0;at<3;at++)
            {
                var run=frozen;
                for(int i=0;i<at;i++)run=run.Claim(i).Finish(i,"done");
                var sent=run.Claim(at);
                Assert.Throws<InvalidDataException>(()=>sent.Claim(at));
                Assert.Throws<InvalidDataException>(()=>run.Claim(at+1));
                store.Save(book.Keep(sent));
                var recovered=store.Load()!.Reviewed();
                var last=Assert.Single(recovered.Logs);
                Assert.Equal("unknown",last.Results[at].State);
                Assert.Equal(at,last.Results.Count(r=>r.State=="done"));
                Assert.Throws<InvalidDataException>(()=>last.Claim(at));
                Assert.Throws<InvalidDataException>(()=>last.Claim(at+1));
                var cancelled=run.Interrupted();
                Assert.Equal("stopped",cancelled.Results[at].State);
                Assert.Throws<InvalidDataException>(()=>cancelled.Claim(at));
                Assert.Empty(recovered.Remove(plan.Id).Logs);
            }
            var file=Assert.Single(dir.GetFiles());
            File.WriteAllText(file.FullName,"{}");
            Assert.Throws<InvalidDataException>(()=>store.Load());
        }
        finally{foreach(var f in dir.GetFiles())f.Delete();dir.Delete();}
    }
}
