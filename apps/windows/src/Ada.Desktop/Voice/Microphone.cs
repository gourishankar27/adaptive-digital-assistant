using System.Collections.Concurrent;
using System.Runtime.InteropServices;

namespace Ada.Desktop.Voice;

public sealed class MicrophoneException(string message) : Exception(message);

internal interface IMicrophone : IDisposable
{
    /// <summary>The next piece of 16 kHz mono sound, or null when none came in time.</summary>
    float[]? Next(int waitMs);
}

/// <summary>Records from the default Windows microphone, only while this object exists. Sound stays in memory.</summary>
internal sealed unsafe partial class Microphone : IMicrophone
{
    private const uint Done = 1;
    private const int Pieces = 8, Bytes = SpeechLevel.Rate / 10 * 2;
    private readonly BlockingCollection<float[]> heard = new(6_000);
    private readonly AutoResetEvent filled = new(false);
    private readonly nint device;
    private readonly Header* headers;
    private readonly Thread thread;
    private volatile bool closing;

    [StructLayout(LayoutKind.Sequential, Pack = 1)]
    private struct Format { public ushort Tag, Channels; public uint Rate, BytesPerSecond; public ushort Block, Bits, Extra; }

    [StructLayout(LayoutKind.Sequential)]
    private struct Header { public nint Data; public uint Length, Recorded; public nint User; public uint Flags, Loops; public nint Next, Reserved; }

    public Microphone()
    {
        var format = new Format { Tag = 1, Channels = 1, Rate = SpeechLevel.Rate, BytesPerSecond = SpeechLevel.Rate * 2, Block = 2, Bits = 16 };
        const uint defaultDevice = uint.MaxValue, callbackEvent = 0x50000;
        if (waveInOpen(out device, defaultDevice, &format, filled.SafeWaitHandle.DangerousGetHandle(), 0, callbackEvent) != 0)
        {
            filled.Dispose();
            throw new MicrophoneException("ADA can't use a microphone. Check that one is connected and allowed in Windows Settings, under Privacy, Microphone.");
        }
        headers = (Header*)NativeMemory.AllocZeroed((nuint)(Pieces * (sizeof(Header) + Bytes)));
        for (var i = 0; i < Pieces; i++)
        {
            headers[i].Data = (nint)((byte*)(headers + Pieces) + i * Bytes);
            headers[i].Length = Bytes;
            _ = waveInPrepareHeader(device, headers + i, sizeof(Header));
            _ = waveInAddBuffer(device, headers + i, sizeof(Header));
        }
        thread = new Thread(Collect) { IsBackground = true, Name = "ada-microphone" };
        thread.Start();
        _ = waveInStart(device);
    }

    public float[]? Next(int waitMs) => heard.TryTake(out var piece, waitMs) ? piece : null;

    private void Collect()
    {
        // Windows returns the pieces in the order they were given.
        for (var next = 0; !closing;)
        {
            filled.WaitOne(100);
            while (!closing && (Volatile.Read(ref headers[next].Flags) & Done) != 0)
            {
                var header = headers + next;
                var sound = new ReadOnlySpan<short>((void*)header->Data, (int)header->Recorded / 2);
                var piece = new float[sound.Length];
                for (var i = 0; i < piece.Length; i++) piece[i] = sound[i] / 32768f;
                heard.TryAdd(piece);
                _ = waveInAddBuffer(device, header, sizeof(Header));
                next = (next + 1) % Pieces;
            }
        }
    }

    public void Dispose()
    {
        closing = true;
        filled.Set();
        thread.Join();
        _ = waveInReset(device);
        for (var i = 0; i < Pieces; i++) _ = waveInUnprepareHeader(device, headers + i, sizeof(Header));
        _ = waveInClose(device);
        NativeMemory.Clear(headers, (nuint)(Pieces * (sizeof(Header) + Bytes)));
        NativeMemory.Free(headers);
        while (heard.TryTake(out var piece)) piece.AsSpan().Clear();
        heard.Dispose();
        filled.Dispose();
    }

    [LibraryImport("winmm.dll")] private static partial uint waveInOpen(out nint device, uint id, Format* format, nint callback, nint user, uint flags);
    [LibraryImport("winmm.dll")] private static partial uint waveInPrepareHeader(nint device, Header* header, int size);
    [LibraryImport("winmm.dll")] private static partial uint waveInUnprepareHeader(nint device, Header* header, int size);
    [LibraryImport("winmm.dll")] private static partial uint waveInAddBuffer(nint device, Header* header, int size);
    [LibraryImport("winmm.dll")] private static partial uint waveInStart(nint device);
    [LibraryImport("winmm.dll")] private static partial uint waveInReset(nint device);
    [LibraryImport("winmm.dll")] private static partial uint waveInClose(nint device);
}
