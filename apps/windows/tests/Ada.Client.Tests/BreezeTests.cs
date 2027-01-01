using System.IO;
using System.IO.Pipes;
using System.Text;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using Ada.Desktop.Voice;

namespace Ada.Client.Tests;

public class BreezeTests
{
    private static byte[] Frame(char kind, params byte[] data) => [(byte)kind, .. BitConverter.GetBytes(data.Length), .. data];

    [Fact]
    public void Sound_arrives_in_order_until_the_words_are_finished()
    {
        var orders = new MemoryStream();
        var link = new BreezeLink(orders, new MemoryStream([.. Frame('R', "24000"u8.ToArray()), .. Frame('A', 0, 0x40), .. Frame('A', 0, 0xC0), .. Frame('E'), .. Frame('X')]));
        link.WaitUntilReady();
        var heard = new List<float>();
        link.Speak("Say \"hi\"\nto Maya", sound => heard.AddRange(sound), default);
        Assert.Equal([.5f, -.5f], heard);
        Assert.Equal(1, Encoding.UTF8.GetString(orders.ToArray()).Count(c => c == '\n')); // One order is one line.
        Assert.Throws<InvalidOperationException>(() => link.Speak("Two", _ => { }, default));
        Assert.Throws<EndOfStreamException>(() => link.Speak("Three", _ => { }, default));
        Assert.Throws<InvalidDataException>(() => new BreezeLink(orders, new MemoryStream(Frame('R', "48000"u8.ToArray()))).WaitUntilReady());
    }

    [Fact]
    public void A_stop_is_sent_at_once_and_late_sound_is_not_played()
    {
        using var output = new AnonymousPipeServerStream(PipeDirection.Out);
        using var frames = new AnonymousPipeClientStream(PipeDirection.In, output.ClientSafePipeHandle);
        var orders = new MemoryStream();
        using var stop = new CancellationTokenSource();
        var pieces = 0;
        output.Write(Frame('A', 0, 0));
        new BreezeLink(orders, frames).Speak("A long answer", _ =>
        {
            pieces++;
            stop.Cancel();
            Assert.Contains("stop", Encoding.UTF8.GetString(orders.ToArray()));
            output.Write([.. Frame('A', 0, 0), .. Frame('E')]);
        }, stop.Token);
        Assert.Equal(1, pieces);
    }

    private sealed class Voice(List<string> said, string name) : IBreeze
    {
        public TaskCompletionSource Loaded { get; set; } = new();
        public bool Broken { get; set; }
        public int Started { get; private set; }
        public int Ended { get; private set; }
        public bool Installed => true;
        public Task StartAsync() { Started++; return Loaded.Task; }
        public void End() => Ended++;
        public void Speak(string text, CancellationToken stop)
        {
            if (Broken) throw new IOException();
            lock (said) said.Add(name);
        }
    }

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
        Assert.Equal(["Brooklyn", "Breeze", "Brooklyn"], said);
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
        Assert.Contains("Docker", app.Breeze.Status);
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
    public void Voice_files_are_found_beside_the_folder_that_holds_the_app()
    {
        var top = Directory.CreateTempSubdirectory("ada-breeze");
        try
        {
            var app = top.CreateSubdirectory(@"project\dist\windows").FullName;
            var files = top.CreateSubdirectory("Breeze").FullName;
            string? found() => PinnedFiles.Find(app, "Breeze", Breeze.Prepared);
            foreach (var name in (string[])[@"voice\breeze_voice.py", @"voice\voice.wav", @"voice\voice.txt", @"models\breeze\config.json", @"small\voice.pt", @"small\reader.pt"])
            {
                Assert.NotEqual(files, found()); // An unfinished folder of that name is not it.
                Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(files, name))!);
                File.WriteAllText(Path.Combine(files, name), "");
            }
            Assert.Equal(files, found());
        }
        finally { top.Delete(true); }
    }
}
