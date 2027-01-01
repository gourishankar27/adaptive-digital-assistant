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
    private readonly BlockingCollection<float[]> heard;
    private readonly AutoResetEvent filled = new(false);
    private readonly nint device;
    private readonly Header* headers;
    private readonly Thread? thread;
    private volatile bool broken;
    private int prepared;
    private int disposed;

    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    private struct Caps
    {
        public ushort Maker,Product;
        public uint Driver;
        public fixed char Name[32];
        public uint Formats;
        public ushort Channels,Reserved;
    }

    internal static IReadOnlyList<CaptureDevice> Devices()
    {
        List<CaptureDevice> results=[];
        uint count=waveInGetNumDevs();
        for(uint index=0;index<count;index++)
        {
            Caps caps=default;
            if(waveInGetDevCapsW(index,&caps,(uint)sizeof(Caps))!=0)continue;
            var name=new string(caps.Name,0,32).TrimEnd('\0');
            var key=$"{caps.Maker}/{caps.Product}/{name}";
            var digest=System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(key));
            results.Add(new(Convert.ToHexString(digest),name,index));
        }
        return results;
    }

    internal static string Error(uint error)=>error switch
    {
        2 or 6=>"No microphone is available. Connect one and refresh inputs.",
        4=>"This input is in use. Release it in the other app and retry.",
        12=>"Microphone access was denied. Check Microphone privacy in Windows Settings.",
        _=>"Windows could not open the input. Check access and the recording format."
    };
    private volatile bool closing;

    [StructLayout(LayoutKind.Sequential, Pack = 1)]
    private struct Format { public ushort Tag, Channels; public uint Rate, BytesPerSecond; public ushort Block, Bits, Extra; }

    [StructLayout(LayoutKind.Sequential)]
    private struct Header { public nint Data; public uint Length, Recorded; public nint User; public uint Flags, Loops; public nint Next, Reserved; }

    public Microphone(string? preferred=null,int maxBlocks=3000)
    {
        heard=new(Math.Clamp(maxBlocks,1,3000));
        var id=CaptureDevice.Resolve(preferred,Devices());
        var format = new Format { Tag = 1, Channels = 1, Rate = SpeechLevel.Rate, BytesPerSecond = SpeechLevel.Rate * 2, Block = 2, Bits = 16 };
        const uint callbackEvent = 0x50000;
        uint error=waveInOpen(out device,id,&format,filled.SafeWaitHandle.DangerousGetHandle(),0,callbackEvent);
        if(error!=0)
        {
            filled.Dispose();
            heard.Dispose();
            throw new MicrophoneException(Error(error));
        }
        headers = (Header*)NativeMemory.AllocZeroed((nuint)(Pieces * (sizeof(Header) + Bytes)));
        try
        {
            for (var i = 0; i < Pieces; i++)
            {
                headers[i].Data = (nint)((byte*)(headers + Pieces) + i * Bytes);
                headers[i].Length = Bytes;
                Check(waveInPrepareHeader(device, headers + i, sizeof(Header)));
                prepared++;
                Check(waveInAddBuffer(device, headers + i, sizeof(Header)));
            }
            Check(waveInStart(device));
            thread = new Thread(Collect) { IsBackground = true, Name = "ada-microphone" };
            thread.Start();
        }
        catch {Dispose();throw;}
    }

    private static void Check(uint code)
    {
        if(code!=0)throw new MicrophoneException(Error(code));
    }

    public float[]? Next(int waitMs)
    {
        if(broken)throw new MicrophoneException("Microphone samples stopped. Reconnect the input and try again.");
        return heard.TryTake(out var piece,waitMs)?piece:null;
    }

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
                if(!heard.TryAdd(piece)) {Array.Clear(piece);broken=true;return;}
                if(waveInAddBuffer(device,header,sizeof(Header))!=0) {broken=true;return;}
                next = (next + 1) % Pieces;
            }
        }
    }

    public void Dispose()
    {
        if(Interlocked.Exchange(ref disposed,1)!=0)return;
        closing = true;
        filled.Set();
        if(thread?.IsAlive==true)thread.Join();
        _ = waveInReset(device);
        for (var i = 0; i < prepared; i++) _ = waveInUnprepareHeader(device, headers + i, sizeof(Header));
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
    [LibraryImport("winmm.dll")] private static partial uint waveInGetNumDevs();
    [LibraryImport("winmm.dll")] private static partial uint waveInGetDevCapsW(nuint index,Caps* caps,uint bytes);
    [LibraryImport("winmm.dll")] private static partial uint waveInReset(nint device);
    [LibraryImport("winmm.dll")] private static partial uint waveInClose(nint device);
}
