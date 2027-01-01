using System.Windows;
using System.Windows.Threading;
using Ada.Desktop.Models;
using Ada.Desktop.Views;
using Microsoft.Win32;

namespace Ada.Desktop.Shell;

/// <summary>Shared activation and session boundaries for the tray, shortcuts and windows.</summary>
internal sealed class DesktopSession : IDisposable
{
    private readonly AppModel app;
    private readonly Dispatcher dispatcher = Dispatcher.CurrentDispatcher;
    private MainWindow? main;
    private QuickWindow? quick;
    private readonly HotKey? edgeKey;
    private readonly EdgeDock? edge;

    internal DesktopSession(AppModel model, System.Windows.Interop.HwndSource? helper = null)
    {
        app = model;
        if (helper != null && app.Fixture == null)
        {
            edgeKey = new HotKey(helper, edge: true);
            edge = new EdgeDock(app, new EdgePlatform(edgeKey), ShowMain);
            edgeKey.Pressed += edge.Toggle;
        }
        app.Chat.IsWatched = () => main is { IsVisible: true, IsActive: true } || quick is { IsVisible: true } || edge?.Visible == true && !app.Edge.Folded;
        app.Chat.ExtrasVisible = () => !app.Finder.IsOpen && main is { IsVisible: true, IsActive: true } && quick is not { IsVisible: true };
        SystemEvents.SessionSwitch += OnSessionSwitch;
        SystemEvents.PowerModeChanged+=OnPower;
        app.Wake.SafeWindow=()=>Application.Current?.Windows.OfType<LibraryWindow>().Any()==false;
        app.Wake.Open=()=>
        {
            if(app.Locked || app.Wake.SafeWindow()!=true)return false;
            ShowMain();
            return main?.IsVisible==true && main.WindowState!=WindowState.Minimized && main.IsActive;
        };
    }

    internal void Remember() => main?.Remember();
    internal void ApplyCapture(bool hide)
    {
        foreach (var window in new Window?[] { main, quick })
            if (window is not null) WindowEffects.Apply(window, hide);
    }

    // Neither the tray nor a second launch may open ordinary chat over a protected session.
    private bool ReturnToLibrary()
    {
        if (app.Locked) return true;
        if (Application.Current.Windows.OfType<LibraryWindow>().FirstOrDefault() is not { } library)
            return false;
        quick?.Hide();
        edge?.Hide(false);
        if (library.WindowState == WindowState.Minimized) library.WindowState = WindowState.Normal;
        library.Activate();
        return true;
    }

    internal void ShowMain()
    {
        if (ReturnToLibrary()) return;
        quick?.Hide();
        if (main is null)
        {
            main = new MainWindow(app);
            WindowEffects.Apply(main, app.Preferences.HideFromCapture);
        }
        main.Show();
        if (main.WindowState == WindowState.Minimized) main.WindowState = WindowState.Normal;
        main.Activate();
    }

    internal void ToggleQuick()
    {
        if (ReturnToLibrary()) return;
        if (app.NeedsSignIn) { ShowMain(); return; }
        if (quick is { IsVisible: true }) { quick.Hide(); return; }
        if (quick is null)
        {
            quick = new QuickWindow(app);
            quick.OpenMain += () => { app.Page = Page.Chat; ShowMain(); };
            WindowEffects.Apply(quick, app.Preferences.HideFromCapture);
        }
        if (quick.JustHidden) return; // The same tray click that closed it.
        quick.ShowByClock();
    }

    private void OnSessionSwitch(object sender, SessionSwitchEventArgs e)
    {
        var locking = e.Reason is SessionSwitchReason.SessionLock or SessionSwitchReason.ConsoleDisconnect or SessionSwitchReason.RemoteDisconnect;
        var opening = e.Reason is SessionSwitchReason.SessionUnlock or SessionSwitchReason.ConsoleConnect or SessionSwitchReason.RemoteConnect;
        if (!locking && !opening) return;
        dispatcher.BeginInvoke(DispatcherPriority.Send, new Action(async () =>
        {
            if (locking) { quick?.Hide(); edge?.Hide(false); }
            await app.LockAsync(locking);
        }));
    }

    private void OnPower(object sender,PowerModeChangedEventArgs e)
    {
        if(e.Mode==PowerModes.Suspend)dispatcher.BeginInvoke(DispatcherPriority.Send,new Action(()=>
        {
            app.Input.Clear();app.Listener.Drop();app.Reader.Stop();
            app.Wake.Suspend();
        }));
    }

    public void Dispose()
    {
        SystemEvents.SessionSwitch -= OnSessionSwitch;
        SystemEvents.PowerModeChanged-=OnPower;
        edge?.Dispose();
        edgeKey?.Dispose();
    }
}
