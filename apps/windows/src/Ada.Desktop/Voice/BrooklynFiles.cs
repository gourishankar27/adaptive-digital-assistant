using System.IO;
using System.Security.Cryptography;

namespace Ada.Desktop.Voice;

public sealed record VoiceFile(string Name, long Bytes, string Sha256);

/// <summary>
/// The exact files the voice needs. scripts/install_brooklyn.py puts them there; without them the app stays silent.
/// The phone pins the same model and voice in BrooklynVoice.kt, so ADA sounds the same on both.
/// </summary>
public sealed class BrooklynFiles(string folder, IReadOnlyList<VoiceFile> files)
{
    public const string Library = "ptts_ffi.dll", Speaker = "brooklyn.safetensors";
    public static readonly IReadOnlyList<VoiceFile> Pinned =
    [
        new(Library, 11_907_072, "0149bbdb7bb9dd2d07a7a1427924049952c7d0dde8a734c0d7fc8317b85f89df"),
        new("config.json", 4_634, "b5d0f88353638370d94035b7d73d7d6577c0554d78f8d7ecfd40490aae39ae85"),
        new("model.q8.gguf", 64_512_352, "a7d9aad2cd6dc66473f24a08bc6d2939030ef4d751ef82349361fbef3272dbae"),
        new("tokenizer.json", 277_967, "691a00068fa7b989f2f3e5ae5daa2d1a5bb319f2d5360deafcfb19a8bb6e7936"),
        new(Speaker, 256_136, "b7bf782fc1bc8b4f6200becee34d2b40f97a11bdcea0d0385e0880a3d70fda8f"),
    ];

    public static string DefaultFolder { get; } = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ADA Desktop", "voice");

    public string Folder => folder;
    public string this[string name] => Path.Combine(folder, name);
    public bool Installed => files.All(f => new FileInfo(this[f.Name]) is { Exists: true } found && found.Length == f.Bytes);

    /// <summary>Runs before any of them is loaded, because one is a program library.</summary>
    public void Verify()
    {
        foreach (var file in files)
        {
            using var data = File.OpenRead(this[file.Name]);
            if (Convert.ToHexStringLower(SHA256.HashData(data)) != file.Sha256)
                throw new InvalidDataException("A voice file differs from the pinned one.");
        }
    }
}
