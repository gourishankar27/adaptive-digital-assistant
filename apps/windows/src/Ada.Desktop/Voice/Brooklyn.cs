using System.IO;
using System.Runtime.CompilerServices;
using System.Runtime.ExceptionServices;
using System.Runtime.InteropServices;
using System.Text;

namespace Ada.Desktop.Voice;

public interface IVoice
{
    bool Installed { get; }
    /// <summary>Speaks and returns when it was heard or stopped. Never call it on the UI thread.</summary>
    void Speak(string text, CancellationToken stop);
}

public sealed class NoVoice : IVoice
{
    public bool Installed => false;
    public void Speak(string text, CancellationToken stop) { }
}

/// <summary>
/// ADA's voice, made on this PC by the Phonon library (Apache-2.0 or MIT). Nothing is sent anywhere or saved.
/// The model takes a moment to load and about 200 MB, so it stays for a minute after the last word and then goes.
/// </summary>
public sealed unsafe class Brooklyn : IVoice, IDisposable
{
    private readonly BrooklynFiles files;
    private readonly Lock one = new();
    private readonly Timer rest;
    private nint library, model;

    private sealed class Listener(Action<ReadOnlySpan<float>> hear, CancellationToken stop)
    {
        public ExceptionDispatchInfo? Problem { get; private set; }

        public bool Hear(ReadOnlySpan<float> samples)
        {
            try { hear(samples); }
            catch (Exception error) { Problem = ExceptionDispatchInfo.Capture(error); }
            return Problem is null && !stop.IsCancellationRequested;
        }
    }

    public Brooklyn(BrooklynFiles files)
    {
        this.files = files;
        rest = new Timer(_ => Rest());
    }

    public bool Installed => files.Installed;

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
        lock (one)
        {
            Wake();
            var listener = new Listener(hear, stop);
            var handle = GCHandle.Alloc(listener);
            try
            {
                var result = stackalloc long[4]; // PttsResult: its timings are not used.
                fixed (byte* words = Encoding.UTF8.GetBytes(text.Replace('\0', ' ') + '\0'))
                {
                    var speak = (delegate* unmanaged[Cdecl]<nint, byte*, delegate* unmanaged[Cdecl]<float*, nuint, nint, byte>, nint, long*, byte>)Find("ptts_speak");
                    var spoken = speak(model, words, &OnSound, GCHandle.ToIntPtr(handle), result);
                    listener.Problem?.Throw();
                    if (spoken == 0) throw new InvalidOperationException("The voice could not read this text.");
                }
            }
            finally
            {
                handle.Free();
                rest.Change(TimeSpan.FromMinutes(1), Timeout.InfiniteTimeSpan);
            }
        }
    }

    [UnmanagedCallersOnly(CallConvs = [typeof(CallConvCdecl)])]
    private static byte OnSound(float* samples, nuint count, nint user) =>
        ((Listener)GCHandle.FromIntPtr(user).Target!).Hear(new ReadOnlySpan<float>(samples, (int)count)) ? (byte)1 : (byte)0;

    private nint Find(string name) => NativeLibrary.GetExport(library, name);

    private void Wake()
    {
        if (model != 0) return;
        if (library == 0)
        {
            files.Verify();
            Environment.SetEnvironmentVariable("RAYON_NUM_THREADS", "4"); // Plenty, and the rest of the PC stays quick.
            library = NativeLibrary.Load(files[BrooklynFiles.Library]);
        }
        fixed (byte* folder = Text(files.Folder), language = "en\0"u8, name = "brooklyn\0"u8, speaker = Text(files[BrooklynFiles.Speaker]))
        {
            var made = ((delegate* unmanaged[Cdecl]<byte*, uint, byte*, nint>)Find("ptts_new"))(folder, 0, language);
            if (made == 0) throw new InvalidOperationException("The voice did not start.");
            if (((delegate* unmanaged[Cdecl]<nint, byte*, byte*, byte>)Find("ptts_add_voice"))(made, name, speaker) == 0 ||
                ((delegate* unmanaged[Cdecl]<nint, byte*, byte>)Find("ptts_set_voice"))(made, name) == 0)
            {
                Free(made);
                throw new InvalidOperationException("The voice did not start.");
            }
            model = made;
        }
    }

    private static byte[] Text(string value) => Encoding.UTF8.GetBytes(value + '\0');
    private void Free(nint handle) => ((delegate* unmanaged[Cdecl]<nint, void>)Find("ptts_free"))(handle);

    private void Rest()
    {
        lock (one)
        {
            if (model == 0) return;
            Free(model);
            model = 0;
        }
    }

    public void Dispose()
    {
        rest.Dispose();
        Rest();
    }
}
