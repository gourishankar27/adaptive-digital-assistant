using System.ComponentModel;
using System.Runtime.InteropServices;

namespace Ada.Desktop.Voice;

/// <summary>Plays 24 kHz mono speech on the default Windows output while more of it is being made.</summary>
internal sealed unsafe partial class Speaker : IDisposable
{
    public const int Rate = 24_000;
    private const uint Done = 1;
    private readonly CancellationToken stop;
    private readonly AutoResetEvent played = new(false);
    private readonly Queue<nint> queue = [];
    private readonly nint device;
    private readonly Lock gate=new();
    private readonly CancellationTokenRegistration interrupt;
    private int waiting;
    private bool started;
    internal bool Started => started;

    [StructLayout(LayoutKind.Sequential, Pack = 1)]
    private struct Format { public ushort Tag, Channels; public uint Rate, BytesPerSecond; public ushort Block, Bits, Extra; }

    [StructLayout(LayoutKind.Sequential)]
    private struct Header { public nint Data; public uint Length, Recorded; public nint User; public uint Flags, Loops; public nint Next, Reserved; }

    public Speaker(CancellationToken stop)
    {
        this.stop = stop;
        var format = new Format { Tag = 1, Channels = 1, Rate = Rate, BytesPerSecond = Rate * 2, Block = 2, Bits = 16 };
        const uint defaultDevice = uint.MaxValue, callbackEvent = 0x50000;
        Check(waveOutOpen(out device, defaultDevice, &format, played.SafeWaitHandle.DangerousGetHandle(), 0, callbackEvent));
        try
        {
            Check(waveOutPause(device));
            interrupt=stop.Register(()=>
            {
                lock(gate) { _=waveOutReset(device); played.Set(); }
            });
        }
        catch { _=waveOutClose(device); played.Dispose(); throw; }
    }

    /// <summary>Returns once the sound is queued. Waits while a second is already queued.</summary>
    public void Play(ReadOnlySpan<float> samples)
    {
        while (waiting > Rate && !stop.IsCancellationRequested) Wait();
        using var held=gate.EnterScope();
        if (stop.IsCancellationRequested || samples.IsEmpty) return;
        var header = (Header*)NativeMemory.AllocZeroed((nuint)(sizeof(Header) + samples.Length * 2));
        var sound = (short*)(header + 1);
        for (var i = 0; i < samples.Length; i++) sound[i] = (short)(Math.Clamp(samples[i], -1f, 1f) * short.MaxValue);
        header->Data = (nint)sound;
        header->Length = (uint)samples.Length * 2;
        queue.Enqueue((nint)header);
        waiting += samples.Length;
        Check(waveOutPrepareHeader(device, header, sizeof(Header)));
        Check(waveOutWrite(device, header, sizeof(Header)));
        // A short head start, so that the first words have no gap in them.
        if (!started && waiting >= Rate / 6) Start();
    }

    /// <summary>Waits until everything was heard.</summary>
    public void Finish()
    {
        if (!started) Start();
        while (queue.Count > 0 && !stop.IsCancellationRequested) Wait();
    }

    private void Start()
    {
        using var held=gate.EnterScope();
        if(stop.IsCancellationRequested)return;
        Check(waveOutRestart(device));
        started = true;
    }

    private void Wait()
    {
        played.WaitOne(50);
        using var held=gate.EnterScope();
        while (queue.TryPeek(out var next) && (Volatile.Read(ref ((Header*)next)->Flags) & Done) != 0) Free(queue.Dequeue());
    }

    private void Free(nint item)
    {
        var header = (Header*)item;
        waiting -= (int)header->Length / 2;
        _ = waveOutUnprepareHeader(device, header, sizeof(Header));
        new Span<byte>((void*)header->Data, (int)header->Length).Clear();
        NativeMemory.Free(header);
    }

    public void Dispose()
    {
        interrupt.Dispose();
        _ = waveOutReset(device);
        while (queue.TryDequeue(out var item)) Free(item);
        _ = waveOutClose(device);
        played.Dispose();
    }

    private static void Check(uint result)
    {
        if (result != 0) throw new Win32Exception((int)result, "Windows could not play the sound.");
    }

    [LibraryImport("winmm.dll")] private static partial uint waveOutOpen(out nint device, uint id, Format* format, nint callback, nint user, uint flags);
    [LibraryImport("winmm.dll")] private static partial uint waveOutPrepareHeader(nint device, Header* header, int size);
    [LibraryImport("winmm.dll")] private static partial uint waveOutUnprepareHeader(nint device, Header* header, int size);
    [LibraryImport("winmm.dll")] private static partial uint waveOutWrite(nint device, Header* header, int size);
    [LibraryImport("winmm.dll")] private static partial uint waveOutPause(nint device);
    [LibraryImport("winmm.dll")] private static partial uint waveOutRestart(nint device);
    [LibraryImport("winmm.dll")] private static partial uint waveOutReset(nint device);
    [LibraryImport("winmm.dll")] private static partial uint waveOutClose(nint device);
}
