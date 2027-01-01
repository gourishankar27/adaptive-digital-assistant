using Ada.Client;
using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text.Json;

namespace Ada.Desktop.Shell;

internal sealed record RoverScene(string Opening,string Headline,string Body,ExampleGraph? Diagram=null);

/// <summary>A disposable, self-authenticating fictional service. No access to the ordinary AppModel.</summary>
internal sealed class RoverService : IAsyncDisposable
{
    internal const string Kind="ada-rover-fiction-v1";
    private readonly Process child;
    private readonly AdaHttp http;
    private readonly AdaApi api;
    private readonly Guid scope,chat;
    internal string Profile {get;}
    internal bool Alive=>!child.HasExited;
    private RoverService(Process child,AdaHttp http,Guid scope,Guid chat,string profile)
    {
        this.child=child;
        this.http=http;
        this.scope=scope;
        this.chat=chat;
        Profile=profile;
        api=new(http,new Session(http,new FixtureVault()));
    }

    internal static bool Matches(FixtureIdentity identity,string profile)=>
        profile.Length==37 && profile.StartsWith("Rover",StringComparison.Ordinal) &&
        Guid.TryParseExact(profile[5..],"N",out var id) && id.Version==4 &&
        profile=="Rover"+id.ToString("N") && identity.Kind==Kind && profile==identity.Instance;

    internal static async Task<RoverService> LaunchAsync(CancellationToken stop)
    {
        var root=Environment.GetEnvironmentVariable("ADA_ROVER_ROOT");
        if(string.IsNullOrEmpty(root) || !Path.IsPathFullyQualified(root) || root.StartsWith(@"\\") ||
            new DriveInfo(Path.GetPathRoot(root)!).DriveType!=DriveType.Fixed)
            throw new FileNotFoundException();
        var script=Path.Combine(root,"scripts","rover_demo.py");
        var exe=Path.Combine(root,".venv","Scripts","python.exe");
        if(!File.Exists(script) || !File.Exists(exe))throw new FileNotFoundException();
        var info=new ProcessStartInfo(exe)
        {
            CreateNoWindow=true,UseShellExecute=false,RedirectStandardInput=true,RedirectStandardOutput=true,
            RedirectStandardError=true,WorkingDirectory=Path.GetTempPath()
        };
        info.ArgumentList.Add("-I");info.ArgumentList.Add("-B");info.ArgumentList.Add(script);
        info.Environment.Clear();
        foreach(var key in new[]{"SystemRoot","SystemDrive","WINDIR","TMP","TEMP"})
            if(Environment.GetEnvironmentVariable(key) is string value)info.Environment[key]=value;
        var profile="Rover"+Guid.NewGuid().ToString("N");
        var password=Convert.ToHexString(RandomNumberGenerator.GetBytes(32));
        using var bound=CancellationTokenSource.CreateLinkedTokenSource(stop);
        bound.CancelAfter(TimeSpan.FromSeconds(40));
        var token=bound.Token;
        var child=Process.Start(info)??throw new IOException();
        AdaHttp? http=null;
        try
        {
            child.BeginErrorReadLine();
            await child.StandardInput.WriteLineAsync(profile+" "+password);
            await child.StandardInput.FlushAsync(token);
            var words=(await child.StandardOutput.ReadLineAsync(token))?.Split(' ');
            if(words is not [Kind,_,_,_] || !int.TryParse(words[1],out var port) ||
                port is <1024 or >65535 or 8000 or 18764 ||
                !ServerAddress.TryParse($"http://127.0.0.1:{port}",out var target,out _) ||
                !Guid.TryParseExact(words[2],"D",out var sid) || !Guid.TryParseExact(words[3],"D",out var cid))
                throw new InvalidDataException();
            http=new AdaHttp(target);
            var who=await http.SendAsync<FixtureIdentity>(HttpMethod.Get,"__demo__/identity",null,null,token);
            if(child.HasExited || !Matches(who,profile))throw new InvalidDataException();
            var demo=new RoverService(child,http,sid,cid,profile);
            await demo.api.Session.SignInAsync("rover",password,token);
            return demo;
        }
        catch
        {
            http?.Dispose();
            await StopChild(child);
            throw;
        }
    }

    private static async Task StopChild(Process child)
    {
        using(child)
        {
            try
            {
                child.StandardInput.Close();
                await child.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(12));
            }
            catch(Exception e) when(e is IOException or InvalidOperationException or TimeoutException)
            {
                // Only the child created above, never a discovered server or process name.
                try {if(!child.HasExited)child.Kill();} catch(InvalidOperationException) {}
            }
        }
    }
    public async ValueTask DisposeAsync(){http.Dispose();await StopChild(child);}

    internal async Task<RoverScene> Scene(int scene,CancellationToken token)
    {
        if(!Alive)throw new EndOfStreamException();
        var state=await api.FeaturesAsync(scope,token);
        var text=scene switch
        {
            1=>"I keep getting wheel drift on my rover and only have ten minutes left.",
            2 or 3=>"Claim: latency is below 20 ms. Evidence: measured latency was 29 ms.",
            4=>"What does a delay between the sensor and the wheel look like?",
            5=>"I have already solved the wheel drift and I want to finish the test.",
            _=>throw new ArgumentException(nameof(scene))
        };
        var rid=Guid.NewGuid();
        await api.Session.SendAsync<JsonElement>(HttpMethod.Post,$"v1/conversations/{chat:D}/messages",
            new {Content=text,RequestId=rid,UseMemory=true},token);
        await api.AnnotateAsync(Guid.NewGuid(),rid,chat,1,text,[new(0,text.Length,"typed")],state,token);
        if(scene==4)
        {
            var graph=await api.DrawingAsync(state,scope,"answer",rid,token);
            return new(text,"Move the delay slider","Compare the solid input with the dashed response. This example uses fictional times.",graph);
        }
        if(scene is 2 or 3)
        {
            var verdict=await api.SecondLookAsync(state,rid,false,false,token);
            if(verdict.Verdict!="challenge")throw new InvalidDataException();
            if(scene==3)
            {
                text+="\nCorrection · That result came from a simulation.";
                verdict=await api.SecondLookAsync(state,rid,true,false,token);
                if(verdict.Verdict!="uncertain")throw new InvalidDataException();
            }
            return new(text,Models.ReviewModel.Heading(verdict),Models.ReviewModel.Details(verdict));
        }
        var before=await api.DecisionsAsync(scope,null,token);
        var offer=await api.IdeaAsync(state,rid,"think",null,Guid.NewGuid(),token);
        if(scene==5)
        {
            var history=await api.DecisionsAsync(scope,null,token);
            if(offer.OfferId!=null || !history.Items.Any(d=>d.Producer=="ideas" && d.Outcome=="abstained" &&
                !before.Items.Any(b=>b.Id==d.Id)))throw new InvalidDataException();
            return new(text,"ADA chose silence","The idea check ran and returned no suggestion. In this story the pilot already has a solution. No additional message was sent.");
        }
        if(offer.OfferId==null)throw new InvalidDataException();
        var show=await api.IdeaAsync(state,rid,"show",offer.OfferId,Guid.NewGuid(),token);
        return new(text,show.Text??throw new InvalidDataException(),show.Why??"");
    }
}
