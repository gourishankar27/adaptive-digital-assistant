namespace Ada.Desktop.Voice;

/// <summary>Tells speech from the room's own noise, in 20 ms steps. It decides only when to stop or split.</summary>
internal sealed class SpeechLevel
{
    public const int Rate = 16_000, Frame = 320;
    private readonly float[] recent = new float[200];
    private long count, quiet;
    private int loud;

    public bool Voiced { get; private set; }
    /// <summary>Milliseconds since the last speech.</summary>
    public long QuietMs => quiet * 20;

    public void Add(ReadOnlySpan<float> samples)
    {
        for (; samples.Length >= Frame; samples = samples[Frame..])
        {
            var level = Energy(samples[..Frame]);
            recent[count++ % recent.Length] = level;
            var floor = float.MaxValue;
            foreach (var one in recent.AsSpan(0, (int)Math.Min(count, recent.Length))) floor = Math.Min(floor, one);
            loud = level > Math.Max(0.004f, floor * 2.5f) ? loud + 1 : 0;
            // One or two loud frames are a click or a tap on the table.
            if (loud >= 3) { quiet = 0; Voiced = true; }
            else quiet++;
        }
    }

    public void ClearVoiced() => Voiced = false;

    public static float Energy(ReadOnlySpan<float> samples)
    {
        var sum = 0.0;
        foreach (var one in samples) sum += one * one;
        return (float)Math.Sqrt(sum / samples.Length);
    }
}

/// <summary>
/// Runs a model that reads whole stretches of speech as if it wrote along. The current stretch is read again
/// about twice a second, so earlier words are corrected. A stretch ends at a clear pause, or at the quietest
/// moment once it reaches 20 seconds. The phone's WholeSpeechDecoder follows the same rules.
/// </summary>
internal sealed class WholeSpeech(Func<float[], string> read) : IDisposable
{
    private const int Rate = SpeechLevel.Rate, Longest = Rate * 20, SplitAfter = Rate * 8;
    private readonly SpeechLevel level = new();
    private readonly List<string> settled = [];
    private float[] audio = new float[Rate * 8];
    private int size, decoded;
    private string words = "";

    public long QuietMs => level.QuietMs;
    public string Text => string.Join(' ', settled.Append(words).Where(part => part.Length > 0));

    public void Add(ReadOnlySpan<float> samples)
    {
        if (size + samples.Length > audio.Length)
        {
            var larger = new float[Math.Max(audio.Length * 2, size + samples.Length)];
            audio.AsSpan(0, size).CopyTo(larger);
            audio.AsSpan().Clear();
            audio = larger;
        }
        samples.CopyTo(audio.AsSpan(size));
        size += samples.Length;
        level.Add(samples);
    }

    private bool Paused => words.Length > 0 && size >= SplitAfter && level.QuietMs >= 2_000;

    public bool Ready
    {
        get
        {
            var waiting = size - decoded;
            return waiting > 0 && (size >= Longest || Paused || waiting >= Rate * 3 / 2 + size / 20 ||
                (level.Voiced && (level.QuietMs >= 300 || waiting >= Rate / 2 + size / 20)));
        }
    }

    public void Decode()
    {
        var end = Paused ? size : size >= Longest ? Quietest() : 0;
        Read(end > 0 ? end : size);
        level.ClearVoiced();
        if (end > 0) Settle(end);
    }

    /// <summary>Reads what is left once the person has stopped.</summary>
    public string Finish()
    {
        if (size > decoded) Read(size);
        Settle(size);
        return Text;
    }

    private void Read(int length)
    {
        var stretch = audio[..length];
        try { words = read(stretch).Trim(); }
        finally { stretch.AsSpan().Clear(); }
        decoded = size;
    }

    private void Settle(int end)
    {
        if (words.Length > 0) settled.Add(words);
        words = "";
        audio.AsSpan(end, size - end).CopyTo(audio);
        audio.AsSpan(size - end, end).Clear();
        size -= end;
        decoded = 0;
    }

    /// <summary>The quietest fifth of a second near the end, so that a word is not cut in two.</summary>
    private int Quietest()
    {
        const int span = Rate / 5;
        var (best, lowest) = (size, float.MaxValue);
        for (var at = size - Rate * 5; at + span <= size; at += SpeechLevel.Frame)
        {
            var now = SpeechLevel.Energy(audio.AsSpan(at, span));
            if (now < lowest) (lowest, best) = (now, at + span / 2);
        }
        return best;
    }

    public void Dispose()
    {
        audio.AsSpan().Clear();
        size = 0;
        settled.Clear();
    }
}
