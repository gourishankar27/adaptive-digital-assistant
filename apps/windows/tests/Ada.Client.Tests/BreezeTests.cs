using System.IO;
using System.Net;
using System.Net.Http;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using Ada.Desktop.Voice;

namespace Ada.Client.Tests;

public class BreezeTests
{
    private static byte[] Frame(char kind, params byte[] data) => [(byte)kind, .. BitConverter.GetBytes(data.Length), .. data];

    private static FakeAda Server(byte[] frames, string media = "application/vnd.ada.speech", string epoch = "0") => new()
    {
        Route = c => c.Path switch
        {
            "/v1/capabilities" => FakeAda.Json("""{"api_version":"v1","authority":"server","chat":true,"streaming":true,"laptop_voice":"ada-laptop-voice-v1"}"""),
            "/v1/laptop-voice/prepare" => FakeAda.Json("""{"version":"ada-laptop-voice-v1","state":"ready"}"""),
            "/v1/laptop-voice/speech" => new HttpResponseMessage(HttpStatusCode.OK)
            {
                Headers = { { "X-ADA-Owner", FakeAda.Owner.ToString() }, { "X-ADA-Data-Epoch", epoch } },
                Content = new ByteArrayContent(frames) { Headers = { ContentType = new(media) } }
            },
            _ => null,
        }
    };

    [Fact]
    public async Task Both_clients_use_the_authenticated_laptop_voice_protocol()
    {
        var server = Server([.. Frame('A', 0, 0x40), .. Frame('A', 0, 0xC0), .. Frame('E')]);
        var (api, session) = await server.SignedInAsync();
        var voice = new Breeze(() => api);
        Assert.True(voice.Installed);
        await voice.StartAsync();
        var heard = new List<float>();
        await api.SpeakAsync("A synthetic test", sound => heard.AddRange(sound), default);
        Assert.Equal([.5f, -.5f], heard);
        Assert.Equal(["/v1/laptop-voice/prepare", "/v1/laptop-voice/speech"], server.Calls.Select(c => c.Path));
        Assert.All(server.Calls, call => { Assert.Equal(server.Access, call.Token); Assert.Equal("POST", call.Method); });
        Assert.Equal("""{"text":"A synthetic test"}""", server.Calls.Last().Body);
        voice.End();
        Assert.Equal(2, server.Calls.Count); // This PC never shuts down the phone's worker.
        await session.SignOutAsync();
        Assert.False(voice.Installed);
    }

    [Fact]
    public async Task No_speech_leaves_this_PC_without_the_capability()
    {
        var server = new FakeAda();
        var (api, _) = await server.SignedInAsync();
        Assert.False(new Breeze(() => api).Installed);
        await Assert.ThrowsAsync<AdaException>(() => api.SpeakAsync("test", _ => { }, default));
        Assert.Empty(server.Calls);
    }

    [Fact]
    public async Task The_response_must_belong_to_the_current_owner_and_data_epoch()
    {
        foreach (var oldEpoch in new[] { true, false })
        {
            var server = Server([.. Frame('A', 0, 1), .. Frame('E')], epoch: oldEpoch ? "1" : "0");
            if (!oldEpoch) server.Me = Guid.NewGuid();
            var (api, _) = await server.SignedInAsync();
            var error = await Assert.ThrowsAsync<AdaException>(() =>
                api.SpeakAsync("test", _ => Assert.Fail("Stale audio"), default));
            Assert.Equal(Failure.SignedOut, error.Failure);
        }
    }

    [Fact]
    public async Task A_refusal_before_speech_renews_once_and_uses_the_same_server()
    {
        var server = Server([.. Frame('A', 0, 1), .. Frame('E')]);
        var normal = server.Route;
        var (api, _) = await server.SignedInAsync();
        var first = server.Access;
        server.Route = c => c.Path == "/v1/laptop-voice/speech" && c.Token == first
            ? FakeAda.Refuse(401, "invalid_token") : normal(c);
        var pieces = 0;
        await api.SpeakAsync("example", _ => pieces++, default);
        Assert.Equal(1, pieces);
        Assert.Equal(1, server.Count("/v1/auth/refresh"));
        Assert.Equal(2, server.Count("/v1/laptop-voice/speech"));
        Assert.Equal(server.Access, server.Calls.Last().Token);
    }

    [Fact]
    public async Task Invalid_or_unfinished_audio_is_a_failure()
    {
        foreach (var data in new byte[][] {
            Frame('E'), Frame('A'), Frame('A', 1), Frame('X'), Frame('A', 1, 1),
            [(byte)'A', 255, 255, 255, 255], [(byte)'A', 0],
            [.. Frame('A', 0, 1), .. Frame('E', 1)]
        })
        {
            var (api, _) = await Server(data).SignedInAsync();
            await Assert.ThrowsAnyAsync<IOException>(() => api.SpeakAsync("sample", _ => { }, default));
        }
        var (badType, _) = await Server(Frame('E'), "text/plain").SignedInAsync();
        await Assert.ThrowsAsync<AdaException>(() => badType.SpeakAsync("sample", _ => { }, default));
    }

    [Fact]
    public async Task Stop_ignores_sound_already_in_the_response()
    {
        var (api, _) = await Server([.. Frame('A', 0, 1), .. Frame('A', 0, 2), .. Frame('E')]).SignedInAsync();
        using var stop = new CancellationTokenSource();
        var pieces = 0;
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() =>
            api.SpeakAsync("sample", _ => { pieces++; stop.Cancel(); }, stop.Token));
        Assert.Equal(1, pieces);
    }

    private sealed class Voice(List<string> said, string name) : IBreeze
    {
        public TaskCompletionSource Loaded { get; set; } = new();
        public bool Broken { get; set; }
        public Action? BeforeSpeaking { get; set; }
        public int Started { get; private set; }
        public int Ended { get; private set; }
        public bool Installed => true;
        public Task StartAsync() { Started++; return Loaded.Task; }
        public void End() => Ended++;
        public void Speak(string text, CancellationToken stop)
        {
            BeforeSpeaking?.Invoke();
            if (Broken) throw new IOException();
            lock (said) said.Add(name);
        }
    }

    [Fact]
    public Task A_quiet_tray_does_not_reload_and_interest_expires() => WithAsync(async file =>
    {
        var voice=new Voice([],"Breeze");
        var app=App(file,new NoVoice(),voice);
        var clock=DateTime.UtcNow;
        app.Breeze.Clock=()=>clock;
        voice.Loaded.SetResult();
        await app.Breeze.InterestAsync(true);
        Assert.Equal(0,voice.Started);
        app.Update(p=>p with { ReadAloud=true });
        await app.Breeze.InterestAsync(false);
        Assert.Equal(0,voice.Started);
        for(int i=0;i<10;i++)await app.Breeze.InterestAsync(true);
        Assert.Equal(1,voice.Started);
        for(int i=0;i<120;i++){clock=clock.AddSeconds(30);app.Breeze.Tick();}
        Assert.Equal(1,voice.Started);
        Assert.Null(app.Breeze.Voice);
        app.Breeze.Rest(new(Guid.NewGuid(),1,"hold",null,"manual",false,"off",30,1820,1));
        await app.Breeze.InterestAsync(true);
        Assert.Equal(1,voice.Started);
        app.Breeze.Rest(new(Guid.NewGuid(),2,"none",null,"available",false,"off",0,1820,1));
        await app.Breeze.InterestAsync(true);
        Assert.Equal(2,voice.Started);
        app.Update(p=>p with { ReadAloud=false });
        clock=clock.AddMinutes(5);
        await app.Breeze.InterestAsync(true,true);
        Assert.Equal(3,voice.Started);
    });

    private sealed class Nothing : IStartupList
    {
        public string? Get(string name) => null;
        public void Set(string name, string command) { }
        public void Remove(string name) { }
    }

    private static async Task WithAsync(Func<PreferenceFile, Task> use)
    {
        var file = new PreferenceFile("breezetest" + Guid.NewGuid().ToString("N"));
        try { await use(file); }
        finally { if (Directory.Exists(file.Folder)) Directory.Delete(file.Folder, true); }
    }

    private static AppModel App(PreferenceFile file, IVoice voice, IBreeze breeze) =>
        new(file, "breezetest", new Startup(new Nothing(), "ADA.exe"), voice, null, breeze);

    [Fact]
    public Task Brooklyn_speaks_until_Breeze_is_ready_and_while_it_recovers() => WithAsync(async file =>
    {
        var said = new List<string>();
        var breeze = new Voice(said, "Breeze");
        var app = App(file, new Voice(said, "Brooklyn"), breeze);
        var row = new MessageRow { Mine = false, Text = "One" };
        var starting = app.Breeze.KeepReadyAsync();
        await app.Breeze.KeepReadyAsync(); // The regular check does not start a second one.
        Assert.Equal(1, breeze.Started);
        await app.Reader.ReadAsync(row);
        breeze.Loaded.SetResult();
        await starting;
        await app.Reader.ReadAsync(row);
        Assert.Equal("Hear Breeze", app.Reader.TryText);
        (breeze.Broken, breeze.Loaded) = (true, new());
        await app.Reader.ReadAsync(row);
        Assert.Equal((2, 1), (breeze.Started, breeze.Ended));
        Assert.Contains("Brooklyn", app.Notice);
        await app.Reader.ReadAsync(row);
        Assert.Equal(["Brooklyn", "Breeze", "Brooklyn", "Brooklyn"], said);
    });

    [Fact]
    public Task Ready_Breeze_works_even_when_Brooklyn_is_missing() => WithAsync(async file =>
    {
        var said = new List<string>();
        var breeze = new Voice(said, "Breeze");
        var app = App(file, new NoVoice(), breeze);
        Assert.False(app.Reader.Installed);
        breeze.Loaded.SetResult();
        await app.Breeze.KeepReadyAsync();
        Assert.True(app.Reader.Installed);
        await app.Reader.ReadAsync(new MessageRow { Mine = false, Text = "Synthetic answer" });
        Assert.Equal(["Breeze"], said);
        app.Breeze.Use = false;
        Assert.False(app.Reader.Installed);
    });

    [Fact]
    public Task A_failed_start_waits_before_the_next_and_does_not_interrupt() => WithAsync(async file =>
    {
        var breeze = new Voice([], "Breeze");
        breeze.Loaded.SetException(new EndOfStreamException());
        var app = App(file, new NoVoice(), breeze);
        await app.Breeze.KeepReadyAsync();
        await app.Breeze.KeepReadyAsync();
        Assert.Equal(1, breeze.Started);
        Assert.Equal("", app.Notice);
        Assert.Contains("server", app.Breeze.Status);
        Assert.Null(app.Breeze.Voice);
        Assert.Equal([25d, 50d, 600d], ((int[])[1, 2, 9]).Select(n => BreezeModel.Wait(n).TotalSeconds));
    });

    [Fact]
    public Task Turning_it_off_ends_a_start_and_is_remembered() => WithAsync(async file =>
    {
        var breeze = new Voice([], "Breeze");
        var app = App(file, new NoVoice(), breeze);
        var starting = app.Breeze.KeepReadyAsync();
        app.Breeze.Use = false;
        breeze.Loaded.SetResult();
        await starting;
        Assert.Null(app.Breeze.Voice);
        Assert.Equal(1, breeze.Ended);
        app = App(file, new NoVoice(), breeze);
        await app.Breeze.KeepReadyAsync();
        Assert.Equal(1, breeze.Started);
        app.Breeze.Use = true;
        Assert.Equal(2, breeze.Started);
        Assert.NotNull(app.Breeze.Voice);
    });

    [Fact]
    public Task Failure_after_playback_starts_never_repeats_the_answer() => WithAsync(async file =>
    {
        var said = new List<string>();
        var breeze = new Voice(said, "Breeze") { BeforeSpeaking = () => throw new SpeechInterruptedException(new IOException()) };
        var app = App(file, new Voice(said, "Brooklyn"), breeze);
        breeze.Loaded.SetResult();
        await app.Breeze.KeepReadyAsync();
        await app.Reader.ReadAsync(new MessageRow { Mine = false, Text = "Example." });
        Assert.Empty(said);
        Assert.Contains("replay", app.Notice);
    });

    [Fact]
    public Task A_busy_phone_gets_local_playback_on_the_PC_without_restarting_Breeze() => WithAsync(async file =>
    {
        var said = new List<string>();
        var breeze = new Voice(said, "Breeze")
        {
            BeforeSpeaking = () => throw new AdaException(Failure.Busy, "laptop_voice_busy")
        };
        var app = App(file, new Voice(said, "Brooklyn"), breeze);
        breeze.Loaded.SetResult();
        await app.Breeze.KeepReadyAsync();
        var row = new MessageRow { Mine = false, Text = "Example." };
        await app.Reader.ReadAsync(row);
        breeze.BeforeSpeaking = null;
        await app.Reader.ReadAsync(row);
        Assert.Equal(["Brooklyn", "Breeze"], said);
        Assert.Equal((1, 0), (breeze.Started, breeze.Ended));
    });

    [Fact]
    public Task Locking_during_startup_does_not_reattach_a_late_voice() => WithAsync(async file =>
    {
        var said = new List<string>();
        var breeze = new Voice(said, "Breeze");
        var app = App(file, new Voice(said, "Brooklyn"), breeze);
        var pending = app.Breeze.KeepReadyAsync();
        await app.LockAsync(true);
        breeze.Loaded.SetResult();
        await pending;
        await app.Breeze.KeepReadyAsync();
        await app.Reader.ReadAsync(new MessageRow { Mine = false, Text = "Example." });
        Assert.Null(app.Breeze.Voice);
        Assert.Empty(said);
        Assert.Equal((1, 1), (breeze.Started, breeze.Ended));
    });

    [Fact]
    public Task Stopping_during_a_failure_does_not_trigger_Brooklyn() => WithAsync(async file =>
    {
        var said = new List<string>();
        var entered = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        using var release = new ManualResetEventSlim();
        var breeze = new Voice(said, "Breeze") { Broken = true, BeforeSpeaking = () =>
        {
            entered.TrySetResult();
            release.Wait(TimeSpan.FromSeconds(5));
        }};
        var app = App(file, new Voice(said, "Brooklyn"), breeze);
        breeze.Loaded.SetResult();
        await app.Breeze.KeepReadyAsync();
        var reading = app.Reader.ReadAsync(new MessageRow { Mine = false, Text = "Example." });
        await entered.Task.WaitAsync(TimeSpan.FromSeconds(5));
        app.Reader.Stop();
        release.Set();
        await reading;
        Assert.Empty(said);
        Assert.Empty(app.Notice);
    });
}
