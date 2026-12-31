using System.IO;
using System.Security.Cryptography;
using System.Text;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using Ada.Desktop.Voice;

namespace Ada.Client.Tests;

public class VoiceTests
{
    [Theory]
    [InlineData("Answer <think>hidden reasoning", "Answer")]
    [InlineData("A [label](https://secret.test) [D12] ```debug```", "A label")]
    [InlineData("## Next steps\n\n- **Buy** milk\n* Call *mom*, please\n\nThen rest.", "Next steps. Buy milk. Call mom, please. Then rest.")]
    [InlineData("1. Open it\r\n2. Save it", "1. Open it. 2. Save it")]
    [InlineData("| Day | Task |\r\n| --- | :--: |\r\n| Monday | Gym |", "Day, Task. Monday, Gym")]
    [InlineData("2 * 3 * 4 and snake_case stay, -5 too", "2 * 3 * 4 and snake_case stay, -5 too")]
    public void Only_words_are_read_aloud(string answer, string spoken) => Assert.Equal(spoken, SpokenText.From(answer));

    [Fact]
    public void A_very_long_answer_is_cut_without_splitting_an_emoji()
    {
        var text = SpokenText.From(new string('a', SpokenText.Longest - 1) + "\U0001F600 more");
        Assert.Equal(SpokenText.Longest - 1, text.Length);
    }

    [Fact]
    public void Changed_or_incomplete_voice_files_are_refused()
    {
        var folder = Directory.CreateTempSubdirectory("ada-voice-test");
        try
        {
            var data = "synthetic model"u8.ToArray();
            var files = new BrooklynFiles(folder.FullName, [new("model", data.Length, Convert.ToHexStringLower(SHA256.HashData(data)))]);
            Assert.False(files.Installed);
            File.WriteAllBytes(files["model"], data);
            Assert.True(files.Installed);
            files.Verify();
            data[^1] ^= 1;
            File.WriteAllBytes(files["model"], data);
            Assert.Throws<InvalidDataException>(files.Verify);
        }
        finally { folder.Delete(recursive: true); }
    }

    private sealed class SlowVoice : IVoice
    {
        public List<string> Said { get; } = [];
        public bool Installed { get; init; } = true;
        public void Speak(string text, CancellationToken stop)
        {
            lock (Said) Said.Add(text);
            stop.WaitHandle.WaitOne(TimeSpan.FromSeconds(10));
        }
    }

    private static AppModel App(IVoice voice) =>
        new(new PreferenceFile("voicetest" + Guid.NewGuid().ToString("N")), "voicetest", new Startup(new Nothing(), "ADA.exe"), voice);

    private sealed class Nothing : IStartupList
    {
        public string? Get(string name) => null;
        public void Set(string name, string command) { }
        public void Remove(string name) { }
    }

    [Fact]
    public async Task One_answer_is_read_at_a_time_and_locking_stops_it()
    {
        var voice = new SlowVoice();
        var app = App(voice);
        var (first, second) = (new MessageRow { Mine = false, Text = "One" }, new MessageRow { Mine = false, Text = "Two" });
        var one = app.Reader.ReadAsync(first);
        Assert.True(first.Reading);
        var two = app.Reader.ReadAsync(second);
        Assert.False(first.Reading);
        Assert.True(second.Reading);
        await app.LockAsync(true);
        Assert.False(second.Reading);
        await Task.WhenAll(one, two).WaitAsync(TimeSpan.FromSeconds(5));
        await app.Reader.ReadAsync(second);
        Assert.False(second.Reading);
        Assert.Equal("", app.Notice);
        Assert.All(voice.Said, text => Assert.Contains(text, new[] { "One", "Two" }));
    }

    [Fact]
    public async Task Without_the_files_nothing_is_read()
    {
        var voice = new SlowVoice { Installed = false };
        var app = App(voice);
        var row = new MessageRow { Mine = false, Text = "One" };
        await app.Reader.ReadAsync(row);
        Assert.False(row.Reading);
        Assert.Empty(voice.Said);
    }

    [Fact]
    public void Answers_are_silent_until_the_owner_turns_reading_on() => Assert.False(new Preferences().ReadAloud);

    /// <summary>Runs only on a PC that has the voice. It makes sound data and plays nothing.</summary>
    [Fact]
    public void The_installed_voice_speaks_and_stops_when_asked()
    {
        var files = new BrooklynFiles(Environment.GetEnvironmentVariable("ADA_VOICE_FOLDER") ?? BrooklynFiles.DefaultFolder, BrooklynFiles.Pinned);
        if (!files.Installed) return;
        using var voice = new Brooklyn(files);
        long all = 0;
        var loudest = 0f;
        voice.Make("Hello, I’m ADA 😀. How are you today?", sound => { all += sound.Length; foreach (var s in sound) loudest = Math.Max(loudest, Math.Abs(s)); }, default);
        Assert.InRange(all, 24_000, 24_000 * 10);
        Assert.True(loudest > 0.05f);
        using var stop = new CancellationTokenSource();
        var pieces = 0;
        voice.Make(string.Concat(Enumerable.Repeat("This is a long answer that nobody wants to finish. ", 100)), _ => { if (++pieces == 2) stop.Cancel(); }, stop.Token);
        Assert.Equal(2, pieces);
        Assert.Throws<IOException>(() => voice.Make("Hello", _ => throw new IOException(), default));
    }
}
