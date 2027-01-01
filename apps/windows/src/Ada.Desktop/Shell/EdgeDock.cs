using System.ComponentModel;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Interop;
using System.Windows.Threading;
using Ada.Desktop.Models;
using Ada.Desktop.Views;
using Forms = System.Windows.Forms;

namespace Ada.Desktop.Shell;

public static class EdgeLayout
{
    public static bool Allowed(bool signedIn, bool? screen, bool protectedWindow, bool occupied) =>
        signedIn && screen == true && protectedWindow && !occupied;

    public static Rectangle Place(Rectangle area, double scale, bool left, bool folded)
    {
        if (scale is < 0.5 or > 5 || !double.IsFinite(scale) || area.Width < 250 ||
            area.Height < 200 || !folded && area.Width < scale * 330) return Rectangle.Empty;
        int width = Math.Min(area.Width, (int)Math.Round((folded ? 60 : 440) * scale));
        int height = folded ? Math.Min(area.Height, (int)Math.Round(174 * scale)) : area.Height;
        return new Rectangle(left ? area.Left : area.Right - width,
            area.Top + (area.Height - height) / 2, width, height);
    }
}

internal interface IEdgePlatform
{
    bool Register(string? key);
    bool Capture(EdgeWindow window, bool hide);
    string? Place(EdgeWindow window, string? monitor, bool left, bool folded);
    nint Previous();
    void Return(nint previous);
    bool Occupied { get; }
}

internal sealed partial class EdgePlatform(HotKey shortcut) : IEdgePlatform
{
    private Rectangle lastPlacement;
    [DllImport("user32.dll")] private static extern nint GetForegroundWindow();
    [DllImport("user32.dll")] private static extern uint GetDpiForWindow(nint hwnd);
    [DllImport("user32.dll")] private static extern bool SetForegroundWindow(nint hwnd);
    [DllImport("user32.dll")] private static extern bool SetWindowPos(nint hwnd, nint after,
        int x, int y, int width, int height, uint flags);

    public bool Register(string? key) => shortcut.Enable(key != null, (uint)(key ?? "E")[0]);
    public bool Capture(EdgeWindow window, bool hide) => WindowEffects.Apply(window, hide) || !hide;
    public nint Previous() => GetForegroundWindow();
    public void Return(nint hwnd) { if (hwnd != 0) SetForegroundWindow(hwnd); }
    public bool Occupied => System.Windows.Application.Current?.Windows.OfType<LibraryWindow>().Any() != false;

    public string? Place(EdgeWindow window, string? monitor, bool left, bool folded)
    {
        var handle = new WindowInteropHelper(window).EnsureHandle();
        var screen = Forms.Screen.AllScreens.FirstOrDefault(s => s.DeviceName == monitor) ??
            Forms.Screen.FromHandle(GetForegroundWindow());
        const uint keep = 0x0004 | 0x0010; // Preserve z order and do not activate.
        for (int i = 0; i < 2; i++)
        {
            uint dpi = GetDpiForWindow(handle);
            var box = EdgeLayout.Place(screen.WorkingArea, dpi / 96d, left, folded);
            if (box.IsEmpty) return null;
            if (window.IsVisible && lastPlacement == box) return screen.DeviceName;
            if (!SetWindowPos(handle, 0, box.X, box.Y, box.Width, box.Height, keep)) return null;
            lastPlacement = box;
            if (dpi == GetDpiForWindow(handle)) return screen.DeviceName;
        }
        return null;
    }
}

internal sealed class EdgeDock : IDisposable
{
    private readonly AppModel app;
    private readonly IEdgePlatform os;
    private readonly Action fallback;
    private readonly DispatcherTimer watch;
    private EdgeWindow? window;
    private nint previous;
    private string? registered;
    private bool disposed, checking;
    private bool capture;
    private bool? previousPreference;
    private Guid? openScope;
    private int serial;

    internal EdgeDock(AppModel app, IEdgePlatform adapter, Action openMain)
    {
        if (app.Edge.Attached) throw new InvalidOperationException("Only one panel per desktop session.");
        this.app = app;
        os = adapter;
        fallback = openMain;
        app.Edge.Attached = true;
        app.Edge.ToggleRequested += Toggle;
        app.Edge.Change += Configure;
        app.PropertyChanged += StateChanged;
        app.Mind.PropertyChanged += StateChanged;
        app.Chat.PropertyChanged += StateChanged;
        watch = new DispatcherTimer(TimeSpan.FromMilliseconds(750), DispatcherPriority.Background, (_, _) => Check(), Dispatcher.CurrentDispatcher);
        watch.Stop();
        Configure();
    }

    internal EdgeWindow? Window => window;
    internal bool Visible => window?.IsVisible == true;

    private void StateChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (sender == app.Chat && e.PropertyName != nameof(ChatModel.Selected) ||
            sender == app.Mind && e.PropertyName != nameof(MindModel.Options) ||
            sender == app && e.PropertyName is not (nameof(AppModel.Link) or nameof(AppModel.Locked) or nameof(AppModel.Preferences))) return;
        Configure();
    }

    private void Configure()
    {
        if (disposed) return;
        app.Edge.Refresh();
        string? key = app.Edge.Eligible && app.Edge.Enabled ? app.Edge.Key : null;
        if (registered != key)
        {
            registered = os.Register(key) ? key : null;
            app.Edge.Message = key != null && registered == null ? "Shortcut unavailable. Choose another key." : "";
        }
        if (registered == null || openScope != null && openScope != app.Chat.ScopeId) Hide(false);
        else if (Visible) Check();
    }

    private bool Ready => !disposed && registered != null && app.Edge.Eligible && app.Edge.Enabled &&
        app.Notices.Screen?.Accepting() == true && !os.Occupied;

    private bool Place()
    {
        if (window == null || !Ready) return false;
        try
        {
            if (previousPreference != app.Preferences.HideFromCapture)
            {
                previousPreference = app.Preferences.HideFromCapture;
                capture = os.Capture(window, app.Preferences.HideFromCapture);
            }
            if (!EdgeLayout.Allowed(app.IsSignedIn, app.Notices.Screen?.Accepting(), capture, os.Occupied)) return false;
            var monitor = os.Place(window, app.Preferences.EdgeMonitor, app.Edge.Left, app.Edge.Folded);
            if (monitor == null) return false;
            if (monitor != app.Preferences.EdgeMonitor) app.Update(p => p with { EdgeMonitor = monitor });
            return true;
        }
        catch (Exception e) when (e is Win32Exception or InvalidOperationException or ExternalException or EntryPointNotFoundException) { return false; }
    }

    internal void Check()
    {
        if (checking || !Visible) return;
        checking = true;
        try { if (!Place()) Hide(false); }
        finally { checking = false; }
    }

    internal void Toggle()
    {
        if (app.Chat.Composing || os.Occupied || app.Locked) return;
        if (Visible) { Hide(true); return; }
        if (!Ready)
        {
            if (registered == null && app.Edge.Eligible) fallback();
            return;
        }
        var ticket = ++serial;
        _ = OpenAsync(ticket);
    }

    private async Task OpenAsync(int ticket)
    {
        if (app.Api is not { } api || app.Chat.ScopeId is not Guid id) return;
        try
        {
            var grant = await api.FeaturesAsync(id);
            if (ticket != serial || api != app.Api || !Ready || app.Chat.ScopeId != id ||
                !grant.Features.Any(x => x.Feature == "edge_panel" && x.Effective)) return;
            previous = os.Previous();
            previousPreference = null;
            openScope = id;
            window ??= new EdgeWindow(app);
            if (!Place())
            {
                app.Edge.Message = "Panel protection or monitor unavailable. Use the main window.";
                if (!app.Preferences.HideFromCapture) fallback();
                Hide(false);
                return;
            }
            app.Edge.Message = "";
            if (!Ready || ticket != serial) return;
            window.Show();
            if (!Place()) { Hide(false); return; }
            watch.Start();
            if (app.Fixture == null && !app.Edge.Folded && !app.Chat.Composing) window.FocusDraft();
        }
        catch (Ada.Client.AdaException) { if (ticket == serial) Hide(false); }
    }

    internal void Hide(bool restore)
    {
        ++serial;
        watch.Stop();
        var active = window?.IsActive == true;
        window?.Hide();
        if (restore && active) os.Return(previous);
        previous = 0;
        openScope = null;
    }

    public void Dispose()
    {
        if (disposed) return;
        disposed = true;
        app.Edge.Attached = false;
        app.Edge.ToggleRequested -= Toggle;
        app.Edge.Change -= Configure;
        app.PropertyChanged -= StateChanged;
        app.Mind.PropertyChanged -= StateChanged;
        app.Chat.PropertyChanged -= StateChanged;
        Hide(false);
        window?.Release();
        os.Register(null);
    }
}
