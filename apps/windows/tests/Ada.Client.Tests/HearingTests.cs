using System.IO;
using System.Text;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using Ada.Desktop.Voice;

namespace Ada.Client.Tests;

/// <summary>Follows WholeSpeechTest.kt, so both devices treat a pause and a long message the same way.</summary>
public class HearingTests
{
    private const int Rate = SpeechLevel.Rate;
    private static float[] Tone(int ms, float level) =>
        [.. Enumerable.Range(0, Rate / 1000 * ms).Select(i => level * (float)Math.Sin(2 * Math.PI * 220 * i / Rate))];
    /// <summary>Speech rises and falls several times a second, unlike a steady hum.</summary>
    private static float[] Speech(int ms)
    {
        var sound = Tone(ms, .1f);
        for (var i = 0; i < sound.Length; i++) if (i % 4_000 >= 3_200) sound[i] *= .005f;
        return sound;
    }

    [Fact]
    public void Words_appear_while_speaking_and_no_sound_is_lost()
    {
        var sizes = new List<int>();
        using var speech = new WholeSpeech(sound => { sizes.Add(sound.Length); Assert.Equal(.5f, sound[0]); return $"words {sound.Length}"; });
        var all = Speech(3_000);
        all[0] = .5f;
        foreach (var piece in all.Chunk(1_600)) { speech.Add(piece); while (speech.Ready) speech.Decode(); }
        Assert.InRange(sizes.Count, 3, 7);
        Assert.NotEmpty(speech.Text);
        speech.Finish();
        Assert.Equal(all.Length, sizes[^1]);
    }

    [Fact]
    public void A_long_message_is_split_in_a_quiet_moment_and_keeps_every_sample()
    {
        using var speech = new WholeSpeech(sound => sound.Length.ToString());
        var all = Speech(17_000).Concat(Tone(400, .0003f)).Concat(Speech(30_000)).ToArray();
        foreach (var piece in all.Chunk(1_600)) { speech.Add(piece); while (speech.Ready) speech.Decode(); }
        var parts = speech.Finish().Split(' ').Select(int.Parse).ToArray();
        Assert.True(parts.Length >= 2);
        Assert.InRange(parts[0], Rate * 17, Rate * 17 + Rate * 2 / 5);
        Assert.Equal(all.Length, parts.Sum());
    }

    [Theory]
    [InlineData(7_000, 200, 0, true, false)]
    [InlineData(7_000, 5_000, 2_000, true, true)]
    [InlineData(20_000, 0, 13_000, true, true)] // A loud room.
    [InlineData(8_000, 8_000, 8_000, false, false)]
    [InlineData(10_000, 5_000, 10_000, false, true)]
    [InlineData(19_000, 0, 19_000, false, false)]
    [InlineData(20_000, 0, 20_000, false, true)]
    [InlineData(300_000, 0, 0, true, true)]
    public void A_recording_ends_after_a_real_pause_and_never_stays_open(long heard, long quiet, long unchanged, bool words, bool over) =>
        Assert.Equal(over, Listening.IsOver(heard, quiet, unchanged, words));

    private sealed class Recorded(IEnumerable<float> sound) : IMicrophone
    {
        private readonly Queue<float[]> pieces = new(sound.Chunk(1_600));
        public bool Closed { get; private set; }
        public Action? Taken { get; init; }
        public float[]? Next(int waitMs)
        {
            // One piece at a time, as if it were being said now.
            if (waitMs == 0 || pieces.Count == 0) return null;
            Taken?.Invoke();
            return pieces.Dequeue();
        }
        public void Dispose() => Closed = true;
    }

    private sealed class Heard : IProgress<string>
    {
        public List<string> All { get; } = [];
        public void Report(string value) => All.Add(value);
    }

    [Fact]
    public void A_five_second_pause_ends_the_recording_by_itself()
    {
        var words = new Heard();
        var text = Listening.Run(new Recorded(Speech(3_000).Concat(Tone(9_000, .0003f))), () => sound => "buy milk", words, 4_000, default, default);
        Assert.Equal("buy milk", text);
        Assert.Equal(["buy milk"], words.All);
    }

    [Fact]
    public void Dropping_returns_nothing_and_a_muted_microphone_says_so()
    {
        using var drop = new CancellationTokenSource();
        var pieces = 0;
        var microphone = new Recorded(Speech(9_000)) { Taken = () => { if (++pieces == 5) drop.Cancel(); } };
        Assert.Throws<OperationCanceledException>(() => Listening.Run(microphone, () => _ => "private", new Heard(), 4_000, default, drop.Token));
        Assert.Throws<MicrophoneException>(() => Listening.Run(new Recorded(new float[Rate * 30]), () => _ => "", new Heard(), 4_000, default, default));
    }

    private sealed class Scripted : IHearing
    {
        public bool Installed { get; init; } = true;
        public bool Dropped { get; private set; }
        public ManualResetEventSlim Started { get; } = new();
        public string Listen(IProgress<string> words, int longest, CancellationToken finish, CancellationToken drop)
        {
            Started.Set();
            WaitHandle.WaitAny([finish.WaitHandle, drop.WaitHandle], TimeSpan.FromSeconds(10));
            Dropped = drop.IsCancellationRequested;
            drop.ThrowIfCancellationRequested();
            return "buy milk";
        }
    }

    private sealed class Nothing : IStartupList
    {
        public string? Get(string name) => null;
        public void Set(string name, string command) { }
        public void Remove(string name) { }
    }

    private static AppModel App(IHearing hearing) =>
        new(new PreferenceFile("hearingtest" + Guid.NewGuid().ToString("N")), "hearingtest", new Startup(new Nothing(), "ADA.exe"), null, hearing);

    [Fact]
    public async Task Spoken_words_join_the_message_and_are_not_sent()
    {
        var hearing = new Scripted();
        var app = App(hearing);
        app.Chat.Draft = "Remember to";
        var listening = app.Listener.ListenAsync();
        Assert.True(app.Listener.On);
        Assert.False(app.Chat.CanSend);
        app.Listener.Finish();
        await listening.WaitAsync(TimeSpan.FromSeconds(5));
        Assert.False(app.Listener.On);
        Assert.Equal("Remember to buy milk", app.Chat.Draft);
        Assert.Empty(app.Chat.Messages);
    }

    [Fact]
    public async Task Locking_drops_the_recording_and_opens_no_new_one()
    {
        var hearing = new Scripted();
        var app = App(hearing);
        var listening = app.Listener.ListenAsync();
        Assert.True(hearing.Started.Wait(TimeSpan.FromSeconds(5)));
        await app.LockAsync(true);
        Assert.False(app.Listener.On);
        await listening.WaitAsync(TimeSpan.FromSeconds(5));
        Assert.True(hearing.Dropped);
        Assert.Equal("", app.Chat.Draft);
        await app.Listener.ListenAsync();
        Assert.False(app.Listener.On);
    }

    [Fact]
    public async Task Without_the_model_there_is_no_microphone()
    {
        var app = App(new Scripted { Installed = false });
        await app.Listener.ListenAsync();
        Assert.False(app.Listener.On);
        Assert.True(app.Listener.Missing);
    }

    /// <summary>Runs only on a PC that has the model and ADA's voice. It opens no microphone and plays nothing.</summary>
    [Fact]
    public void The_installed_model_understands_a_spoken_sentence()
    {
        static PinnedFiles At(string name, PinnedFiles usual, IReadOnlyList<PinnedFile> files) => new(Environment.GetEnvironmentVariable(name) ?? usual.Folder, files);
        var model = At("ADA_LISTENING_FOLDER", ParakeetFiles.Default, ParakeetFiles.Pinned);
        var speaker = At("ADA_VOICE_FOLDER", BrooklynFiles.Default, BrooklynFiles.Pinned);
        if (!model.Installed || !speaker.Installed) return;
        var said = new List<float>();
        using (var voice = new Brooklyn(speaker)) voice.Make("Please remind me to buy milk tomorrow morning.", sound => said.AddRange(sound), default);
        var sound = Enumerable.Range(0, said.Count * 2 / 3).Select(i => // 24 kHz to 16 kHz
        {
            var at = Math.Min(i * 3 / 2, said.Count - 2);
            return i % 2 == 0 ? said[at] : (said[at] + said[at + 1]) / 2;
        });
        using var parakeet = new Parakeet(model, () => new Recorded(sound.Concat(Tone(6_000, .0003f))));
        var words = parakeet.Listen(new Heard(), 4_000, default, default).ToLowerInvariant();
        Assert.Contains("remind me to buy milk tomorrow morning", words);
        using var modules = System.Diagnostics.Process.GetCurrentProcess();
        Assert.Contains(modules.Modules.Cast<System.Diagnostics.ProcessModule>(), m => m.FileName.Equals(model[ParakeetFiles.Runtime], StringComparison.OrdinalIgnoreCase));
    }
}
