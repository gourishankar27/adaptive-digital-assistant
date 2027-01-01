using System.Buffers.Binary;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;

namespace Ada.Desktop.Voice;

public interface IBreeze : IVoice
{
    /// <summary>Loads the voice and returns when it can speak. Throws when it cannot.</summary>
    Task StartAsync();
    /// <summary>Ends it and gives the graphics memory back.</summary>
    void End();
}

/// <summary>The app's side of ops/speech-runtime/breeze_voice.py, which describes the lines and frames.</summary>
internal sealed class BreezeLink(Stream orders, Stream frames)
{
    private const int Longest = 10_000_000;

    public void WaitUntilReady()
    {
        var (kind, data) = Next();
        if (kind != 'R' || System.Text.Encoding.ASCII.GetString(data) != Speaker.Rate.ToString()) throw new InvalidDataException("Breeze answered in an unknown way.");
    }

    public void Speak(string text, Action<ReadOnlySpan<float>> hear, CancellationToken stop)
    {
        Order(new { say = text });
        // The stop travels while this thread may be waiting for the next piece.
        using var _ = stop.Register(() => { try { Order(new { stop = true }); } catch (IOException) { /* It has ended. */ } });
        Exception? problem = null;
        while (true)
        {
            var (kind, data) = Next();
            if (kind == 'E') break;
            if (kind != 'A') { problem ??= new InvalidOperationException("Breeze could not read this text."); break; }
            if (stop.IsCancellationRequested || problem is not null) continue; // Sound that was already on its way.
            var made = MemoryMarshal.Cast<byte, short>(data);
            var sound = new float[made.Length];
            for (var i = 0; i < sound.Length; i++) sound[i] = made[i] / 32768f;
            try { hear(sound); }
            catch (Exception error) when (error is not OutOfMemoryException) { problem = error; Order(new { stop = true }); }
        }
        if (problem is not null) throw problem;
    }

    private void Order(object order)
    {
        var line = JsonSerializer.SerializeToUtf8Bytes(order);
        lock (orders)
        {
            orders.Write([.. line, (byte)'\n']);
            orders.Flush();
        }
    }

    private (char Kind, byte[] Data) Next()
    {
        Span<byte> head = stackalloc byte[5];
        frames.ReadExactly(head);
        var length = BinaryPrimitives.ReadUInt32LittleEndian(head[1..]);
        if (length > Longest) throw new InvalidDataException("Breeze answered in an unknown way.");
        var data = new byte[length];
        frames.ReadExactly(data);
        return ((char)head[0], data);
    }
}

/// <summary>
/// Breeze TTS 2, made small enough for 2.2 GB of this PC's graphics memory. It runs in a Docker container that has no network and no log, and
/// that ends together with this app. ops/speech-runtime/README.md says how to prepare it. Personal use only.
/// </summary>
public sealed class Breeze(string folder) : IBreeze, IDisposable
{
    private static readonly string[] Needed =
        [@"voice\breeze_voice.py", @"voice\voice.wav", @"voice\voice.txt", @"models\breeze\config.json", @"small\voice.pt", @"small\reader.pt"];
    private static readonly TimeSpan Patience = TimeSpan.FromSeconds(15);
    private readonly Lock one = new();
    private Process? process;
    private BreezeLink? link;

    public static string DefaultFolder => PinnedFiles.Find(AppContext.BaseDirectory, "Breeze", Prepared) ?? PinnedFiles.Own("breeze");
    private static string Docker => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), @"Docker\Docker\resources\bin\docker.exe");
    public bool Installed => Prepared(folder) && File.Exists(Docker);

    internal static bool Prepared(string folder) => Needed.All(name => File.Exists(Path.Combine(folder, name)));

    public async Task StartAsync()
    {
        End();
        var start = new ProcessStartInfo(Docker)
        {
            UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
        };
        foreach (var word in (string[])
        [
            "run", "-i", "--rm", "--pull", "never", "--name", $"ada-breeze-{Environment.ProcessId}-{Environment.TickCount64}", "--gpus", "all", "--network", "none",
            "--log-driver", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--shm-size", "2g",
            "-e", "HF_HUB_OFFLINE=1", "-e", "TORCHINDUCTOR_CACHE_DIR=/cache/inductor", "-v", Path.Combine(folder, "cache") + ":/cache",
            "-v", folder + ":/breeze:ro", "ada-breeze", "python", "/breeze/voice/breeze_voice.py",
        ]) start.ArgumentList.Add(word);
        var mine = process = Process.Start(start) ?? throw new InvalidOperationException("Docker did not start.");
        mine.ErrorDataReceived += (_, _) => { }; // Its notes are read so that it never waits, and dropped.
        mine.BeginErrorReadLine();
        var ready = new BreezeLink(mine.StandardInput.BaseStream, mine.StandardOutput.BaseStream);
        try { await Task.Run(ready.WaitUntilReady).WaitAsync(TimeSpan.FromMinutes(6)); }
        catch
        {
            if (process == mine) End();
            throw;
        }
        link = ready;
    }

    public void Speak(string text, CancellationToken stop)
    {
        lock (one)
        {
            if (stop.IsCancellationRequested) return;
            using var speaker = new Speaker(stop);
            Make(text, speaker.Play, stop);
            speaker.Finish();
        }
    }

    /// <summary>Hands over 24 kHz sound as it is made.</summary>
    internal void Make(string text, Action<ReadOnlySpan<float>> hear, CancellationToken stop)
    {
        var now = link ?? throw new InvalidOperationException("Breeze is not running.");
        // A graphics card can stop answering, for example after sleep. Ending Breeze then ends this wait as well.
        using var late = new Timer(_ => End(), null, Patience, Timeout.InfiniteTimeSpan);
        now.Speak(text, sound =>
        {
            late.Change(Timeout.InfiniteTimeSpan, Timeout.InfiniteTimeSpan);
            hear(sound);
            late.Change(Patience, Timeout.InfiniteTimeSpan);
        }, stop);
    }

    public void End()
    {
        link = null;
        if (Interlocked.Exchange(ref process, null) is not { } old) return;
        // The container ends as soon as its input closes.
        try { old.StandardInput.Close(); } catch (IOException) { /* It has already ended. */ }
        _ = Task.Run(() =>
        {
            if (!old.WaitForExit(10_000)) old.Kill();
            old.Dispose();
        });
    }

    public void Dispose() => End();
}

public sealed class NoBreeze : IBreeze
{
    public bool Installed => false;
    public Task StartAsync() => throw new InvalidOperationException();
    public void Speak(string text, CancellationToken stop) { }
    public void End() { }
}
