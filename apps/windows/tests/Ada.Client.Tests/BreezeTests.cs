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
        public TaskCompletionSource Loaded { get; } = new();
        public bool Broken { get; set; }
        public int Ended { get; private set; }
        public bool Installed => true;
        public bool SmallInstalled => true;
        public bool? Small { get; private set; }
        public Task StartAsync(bool small) { Small = small; return Loaded.Task; }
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

    private static AppModel App(IVoice voice, IBreeze breeze) =>
        new(new PreferenceFile("breezetest" + Guid.NewGuid().ToString("N")), "breezetest", new Startup(new Nothing(), "ADA.exe"), voice, null, breeze);

    [Fact]
    public async Task Brooklyn_speaks_until_Breeze_is_ready_and_again_when_it_fails()
    {
        var said = new List<string>();
        var breeze = new Voice(said, "Breeze");
        var app = App(new Voice(said, "Brooklyn"), breeze);
        var row = new MessageRow { Mine = false, Text = "One" };
        var starting = app.Breeze.StartAsync(true);
        Assert.True(breeze.Small);
        Assert.False(app.Breeze.CanTrySmall);
        await app.Reader.ReadAsync(row);
        breeze.Loaded.SetResult();
        await starting;
        await app.Reader.ReadAsync(row);
        Assert.Equal("Hear Breeze", app.Reader.TryText);
        Assert.Contains("small", app.Breeze.Status);
        breeze.Broken = true;
        await app.Reader.ReadAsync(row);
        Assert.Equal(1, breeze.Ended);
        Assert.Contains("Brooklyn", app.Notice);
        await app.Reader.ReadAsync(row);
        Assert.Equal(["Brooklyn", "Breeze", "Brooklyn"], said);
    }

    [Fact]
    public async Task A_cancelled_start_says_nothing_and_a_failed_one_explains()
    {
        var breeze = new Voice([], "Breeze");
        var app = App(new NoVoice(), breeze);
        var starting = app.Breeze.StartAsync(false);
        Assert.False(breeze.Small);
        app.Breeze.End();
        breeze.Loaded.SetException(new EndOfStreamException());
        await starting;
        Assert.Equal("", app.Notice);
        await app.Breeze.StartAsync(false);
        Assert.Contains("Docker", app.Notice);
        Assert.Null(app.Breeze.Voice);
    }

    [Fact]
    public void Breeze_is_found_beside_the_folder_that_holds_the_app()
    {
        var top = Directory.CreateTempSubdirectory("ada-breeze");
        try
        {
            var app = top.CreateSubdirectory(@"project\dist\windows").FullName;
            var files = top.CreateSubdirectory("Breeze");
            Assert.NotEqual(files.FullName, Breeze.Find(app)); // An empty folder of that name is not it.
            foreach (var name in (string[])[@"voice\breeze_voice.py", @"voice\voice.wav", @"voice\voice.txt", @"models\breeze\config.json"])
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path.Combine(files.FullName, name))!);
                File.WriteAllText(Path.Combine(files.FullName, name), "");
            }
            Assert.Equal(files.FullName, Breeze.Find(app));
            Assert.False(new Breeze(files.FullName).SmallInstalled);
        }
        finally { top.Delete(true); }
    }
}
