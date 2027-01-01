using System.IO;
using System.Text.Json;

namespace Ada.Desktop.Shell;

/// <summary>Plain settings. Never holds passwords, tokens, messages or anything ADA remembers.</summary>
public sealed record Preferences
{
    public string? Server { get; init; }
    public bool Shortcut { get; init; } = true;
    public bool EdgeEnabled { get; init; }
    public string[] ProtectedApps { get; init; } = [];
    public bool EdgeLeft { get; init; }
    public string EdgeKey { get; init; } = "E";
    public string? EdgeMonitor { get; init; }
    public string? SeenNotes { get; init; }
    public bool Notify { get; init; } = true;
    public bool HideFromCapture { get; init; } = true;
    public bool ReadAloud { get; init; }
    public bool Breeze { get; init; } = true;
    public bool AnswerSpoken { get; init; } = true;
    public string? InputDevice {get;init;}
    public bool UseMemory { get; init; } = true;
    public Guid? Conversation { get; init; }
    public Guid? PendingCoachHold { get; init; }
    public double Width { get; init; } = 1180;
    public double Height { get; init; } = 780;
}

public sealed class PreferenceFile(string profile, bool transient = false)
{
    private static readonly JsonSerializerOptions Format = new() { WriteIndented = true };
    internal bool Transient=>transient;

    public string Folder { get; } = Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ADA Desktop", profile);
    private string File => Path.Combine(Folder, "settings.json");

    public Preferences Load()
    {
        if (transient) return new() { Notify = false, Shortcut = false, Breeze = false };
        try
        {
            return JsonSerializer.Deserialize<Preferences>(System.IO.File.ReadAllText(File)) ?? new();
        }
        catch (Exception error) when (error is IOException or JsonException or UnauthorizedAccessException)
        {
            return new();
        }
    }

    public void Save(Preferences value) => TrySave(value);

    public bool TrySave(Preferences value)
    {
        if (transient) return true;
        try
        {
            Directory.CreateDirectory(Folder);
            var draft = File + ".new";
            System.IO.File.WriteAllText(draft, JsonSerializer.Serialize(value, Format));
            System.IO.File.Move(draft, File, overwrite: true);
            return true;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { return false; }
    }
}
