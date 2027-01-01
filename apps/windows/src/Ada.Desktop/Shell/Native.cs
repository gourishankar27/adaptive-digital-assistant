using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Windows;
using System.Windows.Interop;
using Ada.Client;

namespace Ada.Desktop.Shell;

/// <summary>Windows Credential Manager entry for one server, readable only by this Windows account.</summary>
public sealed partial class CredentialVault : ICredentialVault
{
    private const uint Generic = 1, LocalMachine = 2;
    private const int NotFound = 1168, MaxBlob = 2560;
    private readonly string target;

    public CredentialVault(ServerAddress server, string profile)
    {
        var name = Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(server.Text)));
        target = $"ADA.desktop.{profile}.{name}";
    }

    [StructLayout(LayoutKind.Sequential)]
    private struct Credential
    {
        public uint Flags, Type;
        public nint TargetName, Comment;
        public long LastWritten;
        public uint BlobSize;
        public nint Blob;
        public uint Persist, AttributeCount;
        public nint Attributes, TargetAlias, UserName;
    }

    [LibraryImport("advapi32", EntryPoint = "CredReadW", SetLastError = true, StringMarshalling = StringMarshalling.Utf16)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool CredRead(string target, uint type, uint flags, out nint credential);
    [LibraryImport("advapi32", EntryPoint = "CredWriteW", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool CredWrite(in Credential credential, uint flags);
    [LibraryImport("advapi32", EntryPoint = "CredDeleteW", SetLastError = true, StringMarshalling = StringMarshalling.Utf16)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool CredDelete(string target, uint type, uint flags);
    [LibraryImport("advapi32")]
    private static partial void CredFree(nint credential);

    public string? Read()
    {
        if (!CredRead(target, Generic, 0, out var pointer))
            return Marshal.GetLastPInvokeError() == NotFound ? null : throw new Win32Exception();
        try
        {
            var row = Marshal.PtrToStructure<Credential>(pointer);
            if (row.BlobSize is 0 or > MaxBlob) return null;
            var bytes = new byte[row.BlobSize];
            Marshal.Copy(row.Blob, bytes, 0, bytes.Length);
            var text = Encoding.UTF8.GetString(bytes);
            CryptographicOperations.ZeroMemory(bytes);
            return text;
        }
        finally { CredFree(pointer); }
    }

    public void Write(string secret)
    {
        var bytes = Encoding.UTF8.GetBytes(secret);
        if (bytes.Length is 0 or > MaxBlob) throw new InvalidOperationException("The saved sign-in is too large.");
        var name = Marshal.StringToHGlobalUni(target);
        var user = Marshal.StringToHGlobalUni("ADA");
        var pin = GCHandle.Alloc(bytes, GCHandleType.Pinned);
        try
        {
            var row = new Credential
            {
                Type = Generic, TargetName = name, UserName = user, Persist = LocalMachine,
                BlobSize = (uint)bytes.Length, Blob = pin.AddrOfPinnedObject(),
            };
            if (!CredWrite(in row, 0)) throw new Win32Exception();
        }
        finally
        {
            CryptographicOperations.ZeroMemory(bytes);
            pin.Free();
            Marshal.FreeHGlobal(name);
            Marshal.FreeHGlobal(user);
        }
    }

    public void Delete()
    {
        if (!CredDelete(target, Generic, 0) && Marshal.GetLastPInvokeError() != NotFound) throw new Win32Exception();
    }
}

/// <summary>Dark frame, rounded corners and optional protection from screenshots and screen sharing.</summary>
public static partial class WindowEffects
{
    [LibraryImport("dwmapi")]
    private static partial int DwmSetWindowAttribute(nint window, int attribute, in int value, int size);
    [LibraryImport("user32")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool SetWindowDisplayAffinity(nint window, uint affinity);

    public static bool Apply(Window window, bool hideFromCapture)
    {
        var handle = new WindowInteropHelper(window).EnsureHandle();
        Set(handle, 20, 1);                 // dark title bar and shadow
        Set(handle, 33, 2);                 // rounded corners
        Set(handle, 34, 0x004A2D2A);        // border, as 0x00BBGGRR
        return SetWindowDisplayAffinity(handle, hideFromCapture ? 0x11u : 0u);
    }

    private static void Set(nint handle, int attribute, int value) =>
        _ = DwmSetWindowAttribute(handle, attribute, in value, sizeof(int));
}

/// <summary>A system-wide shortcut that opens the quick panel. Reports when another app owns it.</summary>
public sealed partial class HotKey : IDisposable
{
    private const int Message = 0x0312;
    private readonly int Id;
    private const uint Alt = 1, Control = 2, NoRepeat = 0x4000, KeyA = 0x41;
    private readonly HwndSource source;
    private bool registered;

    public HotKey(HwndSource source, bool edge = false)
    {
        this.source = source;
        Id = edge ? 0x0ADB : 0x0ADA;
        source.AddHook(Receive);
    }

    public const string Label = "Ctrl + Alt + A";
    public event Action? Pressed;

    [LibraryImport("user32", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool RegisterHotKey(nint window, int id, uint modifiers, uint key);
    [LibraryImport("user32")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool UnregisterHotKey(nint window, int id);

    public bool Enable(bool on, uint key = KeyA)
    {
        if (registered) UnregisterHotKey(source.Handle, Id);
        registered = on && RegisterHotKey(source.Handle, Id, Control | Alt | NoRepeat, key);
        return registered == on;
    }

    private nint Receive(nint window, int message, nint w, nint l, ref bool handled)
    {
        if (message == Message && w == Id)
        {
            handled = true;
            Pressed?.Invoke();
        }
        return 0;
    }

    public void Dispose()
    {
        Enable(false);
        source.RemoveHook(Receive);
    }
}
