using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using Ada.Desktop.Views;
using Microsoft.Win32;

namespace Ada.Desktop;

/// <summary>Lives by the clock. Closing the window hides it; only Quit ends the app.</summary>
public partial class App : Application
{
    private SingleInstance? instance;
    private AppModel? app;
    private Tray? tray;
    private HotKey? hotKey;
    private HwndSource? helper;
    private MainWindow? main;
    private QuickWindow? quick;

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        // A separate profile keeps its own settings and sign-in, so tests never touch the real one.
        var at = Array.IndexOf(e.Args, "--profile");
        var profile = at >= 0 && at + 1 < e.Args.Length && e.Args[at + 1].All(char.IsAsciiLetterOrDigit) ? e.Args[at + 1] : "owner";
        instance = new SingleInstance(profile, () => Dispatcher.BeginInvoke(ShowMain));
        if (!instance.IsFirst)
        {
            Shutdown();
            return;
        }
        // An app that never closes should not keep a graphics card awake for one small moving orb.
        RenderOptions.ProcessRenderMode = RenderMode.SoftwareOnly;

        app = new AppModel(new PreferenceFile(profile), profile, new Startup(new RunKey(), Environment.ProcessPath!));
        helper = new HwndSource(new HwndSourceParameters("ADA helper") { Width = 0, Height = 0, WindowStyle = 0 });
        hotKey = new HotKey(helper);
        hotKey.Pressed += ToggleQuick;
        tray = new Tray(app, helper);
        tray.Open += ShowMain;
        tray.Quick += ToggleQuick;
        tray.Quit += Quit;
        app.Announce += (title, text, page) => tray.Notice(title, text, () => { app.Page = page; ShowMain(); });
        app.PropertyChanged += (_, change) => { if (change.PropertyName == nameof(AppModel.Preferences)) ApplyPreferences(); };
        app.Chat.IsWatched = () => main is { IsVisible: true, IsActive: true } || quick is { IsVisible: true };
        SystemEvents.SessionSwitch += OnSessionSwitch;
        ApplyPreferences();
        if (!e.Args.Contains("--tray")) ShowMain();
        await app.StartAsync();
    }

    private bool? shortcut, hide;

    private void ApplyPreferences()
    {
        var now = app!.Preferences;
        if (shortcut != now.Shortcut)
        {
            shortcut = now.Shortcut;
            app.Settings.ShortcutTaken = !hotKey!.Enable(now.Shortcut);
        }
        if (hide != now.HideFromCapture)
        {
            hide = now.HideFromCapture;
            foreach (var window in new Window?[] { main, quick }) if (window is not null) WindowEffects.Apply(window, now.HideFromCapture);
        }
    }

    private void ShowMain()
    {
        quick?.Hide();
        if (main is null)
        {
            main = new MainWindow(app!);
            WindowEffects.Apply(main, app!.Preferences.HideFromCapture);
        }
        main.Show();
        if (main.WindowState == WindowState.Minimized) main.WindowState = WindowState.Normal;
        main.Activate();
    }

    private void ToggleQuick()
    {
        if (app!.Locked) return;
        if (app.NeedsSignIn) { ShowMain(); return; }
        if (quick is { IsVisible: true }) { quick.Hide(); return; }
        if (quick is null)
        {
            quick = new QuickWindow(app);
            quick.OpenMain += () => { app!.Page = Page.Chat; ShowMain(); };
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
        Dispatcher.BeginInvoke(async () =>
        {
            if (locking) quick?.Hide();
            if (app is not null) await app.LockAsync(locking);
        });
    }

    private void Quit()
    {
        main?.Remember();
        Shutdown();
    }

    protected override void OnExit(ExitEventArgs e)
    {
        SystemEvents.SessionSwitch -= OnSessionSwitch;
        hotKey?.Dispose();
        tray?.Dispose();
        helper?.Dispose();
        instance?.Dispose();
        base.OnExit(e);
    }
}
