using System.IO;
using Ada.Client;

namespace Ada.Desktop.Voice;

public interface IBreeze : IVoice
{
    Task StartAsync();
    /// <summary>Detach this client without stopping the shared server worker.</summary>
    void End();
}

internal sealed class SpeechInterruptedException(Exception cause) : IOException("Speech already started.", cause);

/// <summary>Windows consumes the same authenticated stream as Android. Only the ADA server owns Breeze.</summary>
public sealed class Breeze(Func<AdaApi?> current) : IBreeze
{
    private readonly Lock one = new();
    private CancellationTokenSource? starting;
    private volatile AdaApi? ready;

    public bool Installed => current()?.Session is { State: SessionState.SignedIn, Capabilities.HasLaptopVoice: true };

    public async Task StartAsync()
    {
        if (!Installed || current() is not { } api) throw new AdaException(Failure.Offline);
        using var attempt = new CancellationTokenSource(TimeSpan.FromMinutes(4));
        starting = attempt;
        try
        {
            while (!await api.PrepareVoiceAsync(attempt.Token))
                await Task.Delay(TimeSpan.FromSeconds(2), attempt.Token);
            attempt.Token.ThrowIfCancellationRequested();
            if (current() != api || !Installed) throw new AdaException(Failure.Offline);
            ready = api;
        }
        finally
        {
            if (starting == attempt) starting = null;
        }
    }

    public void Speak(string text, CancellationToken stop)
    {
        lock (one)
        {
            stop.ThrowIfCancellationRequested();
            var api = ready;
            if (api is null || api != current() || !Installed) throw new AdaException(Failure.Offline);
            using var speaker = new Speaker(stop);
            try
            {
                api.SpeakAsync(text, speaker.Play, stop).GetAwaiter().GetResult();
                speaker.Finish();
            }
            catch (Exception error) when (speaker.Started && error is not OutOfMemoryException)
            {
                throw new SpeechInterruptedException(error);
            }
        }
    }

    public void End()
    {
        starting?.Cancel();
        ready = null;
    }
}
