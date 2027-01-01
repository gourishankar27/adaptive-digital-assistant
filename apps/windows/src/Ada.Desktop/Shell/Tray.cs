using System.Drawing;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Interop;
using Ada.Desktop.Models;
using Forms = System.Windows.Forms;

namespace Ada.Desktop.Shell;

/// <summary>The icon by the clock. Its tooltip and notices never contain private text.</summary>
public sealed partial class Tray : IDisposable
{
    private readonly Forms.NotifyIcon icon = new();
    private readonly AppModel app;
    private readonly ContextMenu menu = new() { Placement = PlacementMode.MousePoint, StaysOpen = false };
    private readonly HwndSource owner;
    private Icon? current;
    private Action? clicked;
    private readonly WindowsNotices notices;

    public event Action? Quick;
    public event Action? Open;
    public event Action? Quit;

    internal void RequestQuick() => Quick?.Invoke();
    internal void RequestOpen() => Open?.Invoke();

    [LibraryImport("user32")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool DestroyIcon(nint icon);
    [LibraryImport("user32")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static partial bool SetForegroundWindow(nint window);

    public Tray(AppModel app, HwndSource owner, WindowsNotices notices)
    {
        this.notices = notices;
        this.app = app;
        this.owner = owner;
        icon.MouseClick += (_, e) =>
        {
            if (e.Button == Forms.MouseButtons.Left) RequestQuick();
            else if (e.Button == Forms.MouseButtons.Right) ShowMenu();
        };
        icon.MouseDoubleClick += (_, e) => { if (e.Button == Forms.MouseButtons.Left) RequestOpen(); };
        icon.BalloonTipClicked += (_, _) => clicked?.Invoke();
        app.Status.PropertyChanged += AppChanged;
        app.Moves.PropertyChanged += AppChanged;
        app.Wake.PropertyChanged += AppChanged;
        Refresh();
        icon.Visible = true;
    }

    private void AppChanged(object? sender, System.ComponentModel.PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(StatusModel.Current) or nameof(MoveModel.Dot) or nameof(WakeModel.Active)) Refresh();
    }

    private void Refresh()
    {
        var snapshot = app.Status.Current;
        icon.Text = app.Wake.Active?"ADA · microphone on for wake":snapshot.TrayText;
        var next = Draw(app.Link == Link.Online && !app.Locked, snapshot.Active, Forms.SystemInformation.SmallIconSize.Width, app.Moves.Dot,app.Wake.Active);
        icon.Icon = next;
        Release(current);
        current = next;
    }

    /// <summary>Shows a short notice. Callers pass only general wording.</summary>
    public void Notice(string title, string text, bool reminder, Action onClick, bool fallback = true)
    {
        if (notices.Show(title, text, reminder, () => owner.Dispatcher.BeginInvoke(onClick))) return;
        if (!fallback) return;
        clicked = onClick;
        icon.ShowBalloonTip(6000, title, text, Forms.ToolTipIcon.None);
    }

    private void ShowMenu()
    {
        menu.Items.Clear();
        Add("Open ADA", "", RequestOpen);
        if(app.Wake.Requested)
        {
            Add("Turn wake off","",()=>app.Wake.Off.Execute(null));
            Add("Pause for an hour","",()=>app.Wake.Pause.Execute(null));
        }
        if (!app.Locked && app.Panel.CanYield)
            Add("I'm busy", "", () =>
            {
                RequestOpen();
                if (app.Locked) return;
                app.Page=Models.Page.Laptop;
                if (app.Page==Models.Page.Laptop) app.Panel.Open.Execute("step_aside");
            });
        Add("Quick ask", app.Preferences.Shortcut ? HotKey.Label : "", RequestQuick);
        menu.Items.Add(new Separator());
        Check("Notifications", app.Settings.Notify, on => app.Settings.Notify = on);
        Check("Start with Windows", app.Settings.StartWithWindows, on => app.Settings.StartWithWindows = on);
        menu.Items.Add(new Separator());
        Add("Quit ADA", "", () => Quit?.Invoke());
        SetForegroundWindow(owner.Handle); // Without this the menu stays open when clicking elsewhere.
        menu.IsOpen = true;
    }

    private void Add(string text, string keys, Action action)
    {
        var item = new MenuItem { Header = text, InputGestureText = keys };
        item.Click += (_, _) => action();
        menu.Items.Add(item);
    }

    private void Check(string text, bool on, Action<bool> set)
    {
        var item = new MenuItem { Header = text, IsCheckable = true, IsChecked = on };
        item.Click += (_, _) => set(item.IsChecked);
        menu.Items.Add(item);
    }

    /// <summary>ADA's orb and orbit, drawn at the exact tray size so it stays sharp.</summary>
    internal static Icon Draw(bool online, bool busy, int size, bool waiting = false,bool microphone=false)
    {
        using var bitmap = new Bitmap(size, size);
        using (var g = Graphics.FromImage(bitmap))
        {
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.ScaleTransform(size / 32f, size / 32f);
            var (outer, inner, ring, dot) = online
                ? (Color.FromArgb(0x8A, 0x6C, 0xFF), Color.FromArgb(0xC4, 0xB4, 0xFF), Color.FromArgb(0xE4, 0xDC, 0xFF), Color.FromArgb(0x68, 0xD8, 0xFF))
                : (Color.FromArgb(0x5A, 0x5F, 0x78), Color.FromArgb(0x8D, 0x93, 0xAD), Color.FromArgb(0xB8, 0xBD, 0xD3), Color.FromArgb(0xB8, 0xBD, 0xD3));
            using (var body = new LinearGradientBrush(new RectangleF(5, 5, 22, 22), inner, outer, 60f)) g.FillEllipse(body, 6, 6, 20, 20);
            var state = g.Save();
            g.TranslateTransform(16, 16);
            g.RotateTransform(-28);
            using (var pen = new Pen(ring, 2.4f)) g.DrawEllipse(pen, -14.5f, -6f, 29f, 12f);
            g.Restore(state);
            using (var brush = new SolidBrush(busy ? Color.FromArgb(0xEF, 0xA5, 0xC8) : dot)) g.FillEllipse(brush, 22, 20, 8, 8);
            if (online && waiting) g.FillEllipse(Brushes.Gold, 3, 3, 8, 8);
            if(microphone)g.FillEllipse(Brushes.OrangeRed,1,17,13,13);
        }
        return Icon.FromHandle(bitmap.GetHicon());
    }

    private static void Release(Icon? old)
    {
        if (old is null) return;
        DestroyIcon(old.Handle);
        old.Dispose();
    }

    public void Dispose()
    {
        app.Status.PropertyChanged -= AppChanged;
        app.Moves.PropertyChanged -= AppChanged;
        app.Wake.PropertyChanged -= AppChanged;
        clicked = null;
        menu.IsOpen = false;
        icon.Visible = false;
        icon.Dispose();
        Release(current);
    }
}
