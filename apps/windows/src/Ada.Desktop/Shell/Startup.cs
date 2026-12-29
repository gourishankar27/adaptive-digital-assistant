using Microsoft.Win32;

namespace Ada.Desktop.Shell;

public interface IStartupList
{
    string? Get(string name);
    void Set(string name, string command);
    void Remove(string name);
}

/// <summary>The per-user list Windows shows under Settings, Apps, Startup.</summary>
public sealed class RunKey : IStartupList
{
    private const string Path = @"Software\Microsoft\Windows\CurrentVersion\Run";

    public string? Get(string name)
    {
        using var key = Registry.CurrentUser.OpenSubKey(Path);
        return key?.GetValue(name) as string;
    }

    public void Set(string name, string command)
    {
        using var key = Registry.CurrentUser.CreateSubKey(Path);
        key.SetValue(name, command);
    }

    public void Remove(string name)
    {
        using var key = Registry.CurrentUser.OpenSubKey(Path, writable: true);
        key?.DeleteValue(name, throwOnMissingValue: false);
    }
}

/// <summary>Start with Windows. Off until the owner turns it on, and only for this Windows account.</summary>
public sealed class Startup(IStartupList list, string program)
{
    public const string Name = "ADA";
    private string Command => $"\"{program}\" --tray";

    /// <summary>True only for this copy of the app, so a moved or second copy is not reported as on.</summary>
    public bool IsOn => string.Equals(list.Get(Name), Command, StringComparison.OrdinalIgnoreCase);

    public void Turn(bool on)
    {
        if (on) list.Set(Name, Command);
        else if (IsOn) list.Remove(Name);
    }
}
