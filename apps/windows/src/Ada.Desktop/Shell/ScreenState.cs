using System.Runtime.InteropServices;

namespace Ada.Desktop.Shell;

public interface IScreenState
{
    bool? Accepting();
}

public sealed class WindowsScreenState : IScreenState
{
    [DllImport("shell32.dll", ExactSpelling = true)]
    private static extern int SHQueryUserNotificationState(out int state);

    public static bool Accepts(int value) => value == 5;

    public bool? Accepting()
    {
        try { return SHQueryUserNotificationState(out var value) == 0 ? Accepts(value) : null; }
        catch (Exception e) when (e is DllNotFoundException or EntryPointNotFoundException or COMException)
        {
            return null;
        }
    }
}
