using Ada.Desktop.Shell;

namespace Ada.Client.Tests;

internal sealed class SampleApps : IProcesses
{
    public static AppWindow App(int pid=35,string name="firefox")=>new(
        new WindowIdentity(pid,pid*1000,1000+pid,"owner",3,8192,name+".exe"),name,
        412*1024*1024,null,TimeSpan.FromMinutes(16),true,false,false,false);
    public List<AppWindow> Windows=[App(),App(65,"vlc")];
    public List<WindowIdentity> Sent=[];
    public bool Unlocked=true;
    public long Free=1024L*1024*1024;
    public CloseResult Effect=CloseResult.Closed;
    public bool Cascade;
    public ProcessList Read()
    {
        return new(Free,Unlocked,Windows.ToArray());
    }
    public Task<CloseResult> RequestAsync(WindowIdentity id,CancellationToken token)
    {
        Sent.Add(id);
        if(Effect==CloseResult.Closed) Windows.RemoveAll(x=>Cascade||x.Id==id);
        Free-=10*1024*1024;
        return Task.FromResult(Effect);
    }
    public void Dispose(){}
}

public sealed class FreeMemoryTests
{
    [Theory]
    [InlineData("explorer")]
    [InlineData("securityhealthsystray")]
    [InlineData("pwsh")]
    [InlineData("MsMpEng")]
    [InlineData("gradle")]
    [InlineData("dotnet")]
    [InlineData("cmd")]
    [InlineData("docker")]
    [InlineData("wsl")]
    [InlineData("ctfmon")]
    [InlineData("Ada")]
    [InlineData("WindowsTerminal")]
    [InlineData("Claude")]
    [InlineData("codex")]
    [InlineData("svchost")]
    [InlineData("OpenConsole")]
    public void RestrictTargets(string name)
    {
        var app=SampleApps.App(42,name);
        Assert.Empty(FreeMemory.Eligible(new(0,true,[app])));
    }
    [Fact]
    public void MultipleOrdinaryWindowsAppearInOrderAndAreIndividuallyVerified()
    {
        var a=SampleApps.App(42,"notepad");
        var b=a with {Id=a.Id with {Handle=4000}};
        var c=SampleApps.App(71,"PhotoEditor") with {PrivateBytes=800L*1024*1024};
        var values=FreeMemory.Eligible(new(5,true,[a,b,c])).ToArray();
        Assert.Equal(3,values.Length);
        Assert.Equal(c.Id,values.First().Id);
        Assert.Empty(FreeMemory.Eligible(new(1,true,[a,b with {Dialog=true}])));
    }

    [Fact]
    public void BuildAndServiceParentsAreNeverSuggested()
    {
        var table=new Dictionary<int,(int,string)>{{1,(0,"explorer.exe")},{2,(1,"Code.exe")},{3,(2,"pwsh.exe")},
            {4,(3,"MSBuild.exe")},{5,(1,"Music.exe")},{6,(1,"DevTools.exe")},{7,(6,"python.exe")}};
        var hidden=WindowsProcesses.BuildHosts(table);
        Assert.True(hidden.SetEquals([2,3,4,6,7]));
    }
    [Fact]
    public void RecommendationsNeedClearEvidence()
    {
        var a=SampleApps.App();
        Assert.False(FreeMemory.Recommend(a,false));
        Assert.True(FreeMemory.Recommend(a,true));
        Assert.False(FreeMemory.Recommend(a with {Idle=TimeSpan.FromMinutes(14)},true));
        Assert.False(FreeMemory.Recommend(a with {PrivateBytes=300*1024*1024},true));
        Assert.False(FreeMemory.Recommend(a with {Playing=null},true));
        Assert.False(FreeMemory.Recommend(a with {Playing=true},true));
        Assert.Empty(FreeMemory.Eligible(new(1,false,[a])));
        Assert.Empty(FreeMemory.Eligible(new(1,true,[a,a with {Id=a.Id with {Handle=0}}])));
        Assert.Single(FreeMemory.Eligible(new(1,true,[a])));
        foreach(var changed in new[]{a with {Trusted=false},a with {Foreground=true},a with {Dialog=true},
              a with {Id=a.Id with {Integrity=12288}},a with {Id=a.Id with {Session=0}},
              a with {Id=a.Id with {Handle=0}},a with {Id=a.Id with {Owner=""}}})
            Assert.Empty(FreeMemory.Eligible(new(1,true,[changed])));
    }
    [Fact]
    public async Task PreviewCannotCloseOrReplay()
    {
        var os=new SampleApps();
        var plan=new FreeMemory(os,_=>Task.CompletedTask);
        var selected=os.Windows[0].Id;
        var review=plan.Preview([selected]);
        Assert.Empty(os.Sent);
        Assert.True(review.Browser);
        var result=await plan.ConfirmAsync(review,()=>Task.FromResult(true),default);
        Assert.Equal(new[]{selected},os.Sent);
        Assert.Equal(-10*1024*1024,result.Delta);
        await Assert.ThrowsAsync<InvalidOperationException>(()=>plan.ConfirmAsync(review,()=>Task.FromResult(true),default));
        Assert.Single(os.Sent);
    }
    [Fact]
    public async Task ChangesInvalidateTheWholeBatch()
    {
        var a=SampleApps.App();
        foreach(var changed in new[]{a with {Id=a.Id with {Start=200}},a with {Id=a.Id with {Owner="other"}},
            a with {Foreground=true},a with {Playing=true},a with {Dialog=true},a with {Trusted=false},
            a with {Id=a.Id with {Handle=72}},a with {Id=a.Id with {Session=8}}})
        {
            var os=new SampleApps();
            var plan=new FreeMemory(os,_=>Task.CompletedTask);
            var review=plan.Preview([os.Windows[1].Id,a.Id]);
            os.Windows[0]=changed;
            var result=await plan.ConfirmAsync(review,()=>Task.FromResult(true),default);
            Assert.Equal(CloseResult.Changed,result.Status);
            Assert.Empty(os.Sent);
        }
    }
    [Fact]
    public async Task LockedOrRevokedBeforeClose()
    {
        foreach(bool revoked in new[]{true,false})
        {
            var os=new SampleApps();
            var plan=new FreeMemory(os,_=>Task.CompletedTask);
            var review=plan.Preview([os.Windows[0].Id]);
            os.Unlocked=revoked;
            var result=await plan.ConfirmAsync(review,()=>Task.FromResult(!revoked),default);
            Assert.Equal(CloseResult.Changed,result.Status);
            Assert.Empty(os.Sent);
        }
    }
    [Fact]
    public async Task StopOnPromptTimeoutOrCascade()
    {
        foreach(var reason in new[]{CloseResult.Dialog,CloseResult.Timeout,CloseResult.Closed})
        {
            var os=new SampleApps{Effect=reason,Cascade=true};
            var plan=new FreeMemory(os,_=>Task.CompletedTask);
            var review=plan.Preview(os.Windows.Select(x=>x.Id).ToArray());
            var result=await plan.ConfirmAsync(review,()=>Task.FromResult(true),default);
            Assert.Single(os.Sent);
            Assert.Equal(reason==CloseResult.Closed?CloseResult.Changed:reason,result.Status);
        }
    }
}
