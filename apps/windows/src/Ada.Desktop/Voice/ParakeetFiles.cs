namespace Ada.Desktop.Voice;

/// <summary>
/// NVIDIA Parakeet TDT 0.6B v2 (CC-BY-4.0) and the sherpa-onnx 1.13.8 library that runs it. The phone pins the
/// same model in ListeningModel.kt. scripts/install_laptop_listening.py puts the files there; without them there
/// is no microphone button.
/// </summary>
public static class ParakeetFiles
{
    public const string Library = "sherpa-onnx-c-api.dll", Runtime = "onnxruntime.dll";
    public static readonly IReadOnlyList<PinnedFile> Pinned =
    [
        new(Runtime, 17_799_168, "7f66f939a881baf4f46a2216496798edf4a1429878b646d12674aa62f27d8a25"),
        new(Library, 4_605_952, "2729a0da3fbd20fb4e14e157f7cc0e00af848b55f04121319d445c138aeba214"),
        new("encoder.int8.onnx", 42_502_569, "742e2e690c0e3c4196a7563c78152828e6c11a8c91f8c9152844ea8541355837"),
        new("encoder.int8.weights", 609_820_416, "b6678f0e972a038eb45f0f891c3a6be4a810131570e1d4b4702112a7b5aacfbb"),
        new("decoder.int8.onnx", 7_257_753, "4d097bae3bac5c96018d5293ba39f1b657296102b142affda40378f38b020f41"),
        new("joiner.int8.onnx", 1_739_080, "77a29f3e5ac7d37074e0af465391b80f314015d5b97f0f90c6c7767f1d56f428"),
        new("tokens.txt", 9_384, "ec182b70dd42113aff6c5372c75cac58c952443eb22322f57bbd7f53977d497d"),
    ];

    public static PinnedFiles Default { get; } = PinnedFiles.At("Parakeet", "listening", Pinned);
}
