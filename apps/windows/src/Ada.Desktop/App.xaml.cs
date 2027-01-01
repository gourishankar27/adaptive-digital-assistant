using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using Ada.Desktop.Voice;

namespace Ada.Desktop;

/// <summary>Lives by the clock. Closing the window hides it; only Quit ends the app.</summary>
public partial class App : Application
{
    private SingleInstance? instance;
    private AppModel? app;
    private Tray? tray;
    private WindowsNotices? notices;
    private HotKey? hotKey;
    private HwndSource? helper;
    private DesktopSession? desktop;
    private Brooklyn? voice;
    private Parakeet? hearing;
    private Breeze? breeze;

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

        app = new AppModel(new PreferenceFile(profile), profile, new Startup(new RunKey(), Environment.ProcessPath!),
            voice = new Brooklyn(BrooklynFiles.Default), hearing = new Parakeet(ParakeetFiles.Default),
            breeze = new Breeze(Breeze.DefaultFolder));
        helper = new HwndSource(new HwndSourceParameters("ADA helper") { Width = 0, Height = 0, WindowStyle = 0 });
        desktop = new DesktopSession(app);
        hotKey = new HotKey(helper);
        hotKey.Pressed += desktop.ToggleQuick;
        tray = new Tray(app, helper, notices = new WindowsNotices(new PreferenceFile(profile).Folder));
        tray.Open += ShowMain;
        tray.Quick += desktop.ToggleQuick;
        tray.Quit += Quit;
        app.Announce += (title, text, page) => tray.Notice(title, text, page == Page.Today, () => { app.Page = page; ShowMain(); });
        app.RemindersHandled += notices.ClearReminder;
        app.PropertyChanged += (_, change) => { if (change.PropertyName == nameof(AppModel.Preferences)) ApplyPreferences(); };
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
            desktop!.ApplyCapture(now.HideFromCapture);
        }
    }

    private void ShowMain() => desktop?.ShowMain();

    private void Quit()
    {
        desktop?.Remember();
        Shutdown();
    }

    protected override void OnExit(ExitEventArgs e)
    {
        app?.Reader.Stop();
        app?.Listener.Drop();
        voice?.Dispose();
        hearing?.Dispose();
        breeze?.Dispose();
        desktop?.Dispose();
        hotKey?.Dispose();
        tray?.Dispose();
        helper?.Dispose();
        instance?.Dispose();
        base.OnExit(e);
    }
}
