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

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        var launch = DesktopLaunch.Parse(e.Args, Environment.GetEnvironmentVariable("ADA_WINDOWS_FIXTURE_ID"));
        if (launch is null || !await launch.VerifyAsync())
        {
            Shutdown(2);
            return;
        }
        var profile = launch.Profile;
        instance = new SingleInstance(profile, () => Dispatcher.BeginInvoke(ShowMain));
        if (!instance.IsFirst)
        {
            Shutdown(launch.Fixture is null ? 0 : 3);
            return;
        }
        // An app that never closes should not keep a graphics card awake for one small moving orb.
        RenderOptions.ProcessRenderMode = RenderMode.SoftwareOnly;
        Views.DisplayOptions.Listen();

        if (launch.Fixture is { } fixture)
        {
            app = new AppModel(new PreferenceFile(profile, transient: true), profile,
                new Startup(new FixtureStartup(), ""), fixture: fixture);
            desktop = new DesktopSession(app);
            await app.StartAsync();
            ShowMain();
            return;
        }

        app = new AppModel(new PreferenceFile(profile), profile, new Startup(new RunKey(), Environment.ProcessPath!),
            voice = new Brooklyn(BrooklynFiles.Default), hearing = new Parakeet(ParakeetFiles.Default));
        helper = new HwndSource(new HwndSourceParameters("ADA helper") { Width = 0, Height = 0, WindowStyle = 0 });
        desktop = new DesktopSession(app, helper);
        hotKey = new HotKey(helper);
        hotKey.Pressed += desktop.ToggleQuick;
        tray = new Tray(app, helper, notices = new WindowsNotices(new PreferenceFile(profile).Folder));
        tray.Open += ShowMain;
        tray.Quick += desktop.ToggleQuick;
        tray.Quit += Quit;
        app.Notices.Screen = new WindowsScreenState();
        app.Notices.Toast += (card, open) => tray.Notice("ADA", card.Label, card.Kind == NoticeKind.Due, async () =>
        {
            if (await open() && !app.Locked && app.Link == Link.Online) ShowMain();
        }, fallback: false);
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
        Views.DisplayOptions.Release();
        app?.Reader.Stop();
        app?.Listener.Drop();
        app?.Input.Clear();
        app?.Wake.Clear();
        app?.Recordings.Clear();
        app?.Status.Dispose();
        app?.Notices.Clear();
        voice?.Dispose();
        hearing?.Dispose();
        app?.Breeze.End();
        desktop?.Dispose();
        hotKey?.Dispose();
        tray?.Dispose();
        helper?.Dispose();
        instance?.Dispose();
        base.OnExit(e);
    }
}
