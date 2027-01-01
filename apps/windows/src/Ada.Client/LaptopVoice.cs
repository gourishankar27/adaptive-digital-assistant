using System.Buffers.Binary;
using System.Globalization;

namespace Ada.Client;

public sealed partial class AdaApi
{
    private sealed record Preparation(string Version, string State);
    private static readonly TimeSpan SoundDeadline = TimeSpan.FromSeconds(3);

    public async Task<bool> PrepareVoiceAsync(CancellationToken cancel)
    {
        if (!session.Capabilities.HasLaptopVoice) throw new AdaException(Failure.Unexpected);
        var result = await session.SendAsync<Preparation>(HttpMethod.Post, "v1/laptop-voice/prepare", null, cancel,
            TimeSpan.FromSeconds(8)).ConfigureAwait(false);
        if (result.Version != "ada-laptop-voice-v1") throw new AdaException(Failure.Unexpected);
        return result.State switch
        {
            "ready" => true,
            "starting" => false,
            _ => throw new AdaException(Failure.Offline),
        };
    }

    /// <summary>Consume the same signed-in 24 kHz mono PCM stream as Android. No audio goes to disk.</summary>
    public async Task SpeakAsync(string text, Action<ReadOnlySpan<float>> hear, CancellationToken cancel)
    {
        var owner = session.Owner ?? throw new AdaException(Failure.SignedOut);
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        limit.CancelAfter(SoundDeadline);
        using var response = await session.WithAccessAsync(token =>
        {
            if (session.Owner != owner) throw new AdaException(Failure.SignedOut);
            if (!session.Capabilities.HasLaptopVoice) throw new AdaException(Failure.Unexpected);
            return http.OpenStreamAsync("v1/laptop-voice/speech", token, limit.Token,
                new { text }, "application/vnd.ada.speech");
        }, limit.Token).ConfigureAwait(false);
        if (!response.Headers.TryGetValues("X-ADA-Owner", out var ids) || !ids.SequenceEqual([owner.Id.ToString()]) ||
            !response.Headers.TryGetValues("X-ADA-Data-Epoch", out var epochs) ||
            !epochs.SequenceEqual([owner.DataEpoch.ToString(CultureInfo.InvariantCulture)]))
            throw new AdaException(Failure.SignedOut, "owner_changed");
        await using var stream = await response.Content.ReadAsStreamAsync(limit.Token).ConfigureAwait(false);
        var header = new byte[5];
        var any = false;
        while (true)
        {
            limit.Token.ThrowIfCancellationRequested();
            await stream.ReadExactlyAsync(header, limit.Token).ConfigureAwait(false);
            var length = BinaryPrimitives.ReadInt32LittleEndian(header.AsSpan(1));
            if (header[0] == 'E' && length == 0 && any) return;
            if (header[0] != 'A' || length is <= 0 or > 1_000_000 || length % 2 != 0)
                throw new IOException("Invalid speech frame.");
            var pcm = new byte[length];
            await stream.ReadExactlyAsync(pcm, limit.Token).ConfigureAwait(false);
            limit.CancelAfter(Timeout.InfiniteTimeSpan); // Local playback can apply backpressure.
            var samples = new float[length / 2];
            for (int i = 0; i < samples.Length; i++)
                samples[i] = BinaryPrimitives.ReadInt16LittleEndian(pcm.AsSpan(i * 2)) / 32768f;
            limit.Token.ThrowIfCancellationRequested();
            if (session.Owner != owner) throw new AdaException(Failure.SignedOut);
            hear(samples);
            any = true;
            limit.CancelAfter(SoundDeadline);
        }
    }
}
