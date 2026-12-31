using System.Globalization;
using System.IO;
using System.Security.Cryptography;

namespace Ada.Desktop.Voice;

public sealed record PinnedFile(string Name, long Bytes, string Sha256);

/// <summary>Model and library files that are too large for the app. Only the exact pinned ones are ever loaded.</summary>
public sealed class PinnedFiles(string folder, IReadOnlyList<PinnedFile> files)
{
    public string Folder => folder;
    public string this[string name] => Path.Combine(folder, name);
    public bool Installed => files.All(f => new FileInfo(this[f.Name]) is { Exists: true } found && found.Length == f.Bytes);

    /// <summary>Runs before any of them is loaded, because some are program libraries. Large ones are hashed again only after a change.</summary>
    public void Verify()
    {
        const long large = 100_000_000;
        var marker = this["verified"];
        var stamp = string.Join('\n', files.Where(f => f.Bytes > large).Select(f =>
            f.Sha256 + " " + File.GetLastWriteTimeUtc(this[f.Name]).Ticks.ToString(CultureInfo.InvariantCulture)));
        var known = stamp.Length > 0 && File.Exists(marker) && File.ReadAllText(marker) == stamp;
        foreach (var file in files)
        {
            if (known && file.Bytes > large) continue;
            using var data = File.OpenRead(this[file.Name]);
            if (Convert.ToHexStringLower(SHA256.HashData(data)) != file.Sha256)
                throw new InvalidDataException("A voice file differs from the pinned one.");
        }
        if (stamp.Length > 0 && !known) File.WriteAllText(marker, stamp);
    }

    internal static string Beside(string name) => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ADA Desktop", name);
}
