namespace Ada.Desktop.Voice;

public interface IHearing
{
    bool Installed { get; }
    /// <summary>
    /// Records and writes along until <paramref name="finish"/>, a clear pause, or the limit. Returns all the words.
    /// <paramref name="drop"/> ends it at once. Never call it on the UI thread.
    /// </summary>
    string Listen(IProgress<string> words, int longest, CancellationToken finish, CancellationToken drop);
    string Capture(IProgress<string> words, int longest, CancellationToken finish, CancellationToken drop,
        bool continuous, Action ready)
    {
        ready();
        return Listen(words,longest,finish,drop);
    }
}

public sealed class NoHearing : IHearing
{
    public bool Installed => false;
    public string Listen(IProgress<string> words, int longest, CancellationToken finish, CancellationToken drop) => "";
}

internal static class Listening
{
    public const int PauseMs = 5_000, StuckMs = 8_000, NothingMs = 10_000, LongestMs = 5 * 60_000;

    /// <summary>Whether a recording should end by itself. A loud room must not keep the microphone open.</summary>
    public static bool IsOver(long heardMs, long quietMs, long sinceNewWordsMs, bool anyWords, bool continuous=false) =>
        heardMs >= LongestMs || !continuous &&
        (anyWords ? quietMs >= PauseMs || sinceNewWordsMs >= StuckMs + PauseMs
                  : heardMs >= NothingMs && (quietMs >= PauseMs || heardMs >= 2 * NothingMs));

    /// <summary>One recording. The model may still be loading while the first words are said.</summary>
    public static string Run(IMicrophone microphone, Func<Func<float[], string>> model, IProgress<string> words, int longest,
        CancellationToken finish, CancellationToken drop, bool continuous=false)
    {
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(finish, drop);
        var read = model();
        var lastDelivery=Environment.TickCount64;
        using var speech = new WholeSpeech(read);
        long heard = 0, changed = 0;
        var (said, silent) = ("", true);
        while (!stop.IsCancellationRequested)
        {
            if (microphone.Next(50) is { } piece)
            {
                Take(piece);
                while (!stop.IsCancellationRequested && Ms(heard)<LongestMs && microphone.Next(0) is { } more) Take(more);
                lastDelivery=Environment.TickCount64;
            }
            else if(Environment.TickCount64-lastDelivery>=2500)
                throw new MicrophoneException("The input stopped delivering sound. Reconnect it and press the microphone again.");
            if (speech.Ready)
            {
                speech.Decode();
                if (speech.Text != said) { said = speech.Text; changed = heard; words.Report(said); }
            }
            if (said.Length >= longest || IsOver(Ms(heard), speech.QuietMs, Ms(heard - changed), said.Length > 0,continuous)) break;
        }
        drop.ThrowIfCancellationRequested();
        // The end of the last word is still on its way when the button is pressed.
        for (var i = 0; i < 2 && finish.IsCancellationRequested; i++)
            if (microphone.Next(120) is { } last) Take(last);
        while (!drop.IsCancellationRequested && Ms(heard)<LongestMs && microphone.Next(0) is { } rest) Take(rest);
        said = speech.Finish();
        drop.ThrowIfCancellationRequested();
        if (silent && heard > 0)
            throw new MicrophoneException("Windows gave ADA no sound. Check that the microphone isn't muted and is allowed in Windows Settings, under Privacy, Microphone.");
        return said;

        void Take(float[] samples)
        {
            speech.Add(samples);
            heard += samples.Length;
            silent &= !samples.AsSpan().ContainsAnyExcept(0f);
            samples.AsSpan().Clear();
        }
    }

    private static long Ms(long samples) => samples * 1_000 / SpeechLevel.Rate;
}
