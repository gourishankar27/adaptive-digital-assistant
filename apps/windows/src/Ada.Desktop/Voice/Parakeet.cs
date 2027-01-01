using System.Runtime.InteropServices;
using System.Text;

namespace Ada.Desktop.Voice;

/// <summary>
/// Turns speech into words on this PC. Sound is never written to disk or sent anywhere. The model takes close
/// to 1 GB of memory, so it stays for a minute after the last recording and then goes.
/// </summary>
public sealed unsafe class Parakeet : IHearing, IDisposable, IInputTools
{
    // SherpaOnnxOfflineRecognizerConfig in sherpa-onnx 1.13.8 for x64. Everything not named here stays zero.
    private const int ConfigSize = 608, SampleRate = 0, Features = 4, Encoder = 8, Decoder = 16, Joiner = 24,
        Tokens = 104, Threads = 112, Provider = 120, ModelType = 128, Method = 528, Paths = 536;
    private readonly PinnedFiles files;
    private readonly Func<IMicrophone> open;
    private readonly Lock one = new();
    private readonly Timer rest;
    private nint library, model;

    public Parakeet(PinnedFiles files) : this(files, () => new Microphone()) {open=()=>new Microphone(Preferred);}

    public string? Preferred {get;set;}
    IReadOnlyList<CaptureDevice> IInputTools.Devices()=>Microphone.Devices();
    IMicrophone IInputTools.OpenInput(string? id)=>new Microphone(id);
    IMicrophone IInputTools.OpenWake(string? id)=>new Microphone(id,20);
    string IInputTools.Recognize(float[] sound)
    {
        lock(one)
        {
            try { Wake();return Read(sound); }
            finally { rest.Change(TimeSpan.FromMinutes(1),Timeout.InfiniteTimeSpan); }
        }
    }

    internal Parakeet(PinnedFiles files, Func<IMicrophone> open)
    {
        this.files = files;
        this.open = open;
        rest = new Timer(_ => Rest());
    }

    public bool Installed => files.Installed;

    public string Listen(IProgress<string> words, int longest, CancellationToken finish, CancellationToken drop) =>
        Capture(words,longest,finish,drop,false,()=>{});

    public string Capture(IProgress<string> words, int longest,CancellationToken finish,CancellationToken drop,
        bool continuous,Action ready)
    {
        lock (one)
        {
            drop.ThrowIfCancellationRequested();
            // The microphone opens first, so nothing said while the model loads is lost.
            using var microphone = open();
            ready();
            try { return Listening.Run(microphone, () => { Wake(); return Read; }, words, longest, finish, drop,continuous); }
            finally { rest.Change(TimeSpan.FromMinutes(1), Timeout.InfiniteTimeSpan); }
        }
    }

    private string Read(float[] sound)
    {
        var stream = ((delegate* unmanaged[Cdecl]<nint, nint>)Find("SherpaOnnxCreateOfflineStream"))(model);
        if (stream == 0) throw new InvalidOperationException("Listening did not start.");
        try
        {
            fixed (float* samples = sound)
                ((delegate* unmanaged[Cdecl]<nint, int, float*, int, void>)Find("SherpaOnnxAcceptWaveformOffline"))(stream, SpeechLevel.Rate, samples, sound.Length);
            ((delegate* unmanaged[Cdecl]<nint, nint, void>)Find("SherpaOnnxDecodeOfflineStream"))(model, stream);
            var result = ((delegate* unmanaged[Cdecl]<nint, nint*>)Find("SherpaOnnxGetOfflineStreamResult"))(stream);
            if (result == null) return "";
            try { return Marshal.PtrToStringUTF8(*result) ?? ""; } // The text is its first field.
            finally { ((delegate* unmanaged[Cdecl]<nint*, void>)Find("SherpaOnnxDestroyOfflineRecognizerResult"))(result); }
        }
        finally { ((delegate* unmanaged[Cdecl]<nint, void>)Find("SherpaOnnxDestroyOfflineStream"))(stream); }
    }

    private nint Find(string name) => NativeLibrary.GetExport(library, name);

    private void Wake()
    {
        if (model != 0) return;
        if (library == 0)
        {
            files.Verify();
            // Windows has an older library with the same name. Loading ours first makes the next one use it.
            NativeLibrary.Load(files[ParakeetFiles.Runtime]);
            library = NativeLibrary.Load(files[ParakeetFiles.Library]);
        }
        var config = stackalloc byte[ConfigSize];
        new Span<byte>(config, ConfigSize).Clear();
        fixed (byte* encoder = Text(files["encoder.int8.onnx"]), decoder = Text(files["decoder.int8.onnx"]), joiner = Text(files["joiner.int8.onnx"]),
            tokens = Text(files["tokens.txt"]), provider = "cpu\0"u8, type = "nemo_transducer\0"u8, method = "greedy_search\0"u8)
        {
            *(int*)(config + SampleRate) = SpeechLevel.Rate;
            *(int*)(config + Features) = 80;
            *(byte**)(config + Encoder) = encoder;
            *(byte**)(config + Decoder) = decoder;
            *(byte**)(config + Joiner) = joiner;
            *(byte**)(config + Tokens) = tokens;
            *(int*)(config + Threads) = Math.Clamp(Environment.ProcessorCount / 2, 1, 4);
            *(byte**)(config + Provider) = provider;
            *(byte**)(config + ModelType) = type;
            *(byte**)(config + Method) = method;
            *(int*)(config + Paths) = 4;
            model = ((delegate* unmanaged[Cdecl]<byte*, nint>)Find("SherpaOnnxCreateOfflineRecognizer"))(config);
        }
        if (model == 0) throw new InvalidOperationException("Listening did not start.");
    }

    private static byte[] Text(string value) => Encoding.UTF8.GetBytes(value + '\0');

    private void Rest()
    {
        lock (one)
        {
            if (model == 0) return;
            ((delegate* unmanaged[Cdecl]<nint, void>)Find("SherpaOnnxDestroyOfflineRecognizer"))(model);
            model = 0;
        }
    }

    public void Dispose()
    {
        rest.Dispose();
        Rest();
    }
}
