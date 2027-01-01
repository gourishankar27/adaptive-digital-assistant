using System.Windows;
using System.Windows.Input;
using System.Windows.Media.Animation;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

/// <summary>A small panel above the clock for one quick question. It closes when you click away, unless pinned.</summary>
public partial class QuickWindow : Window
{
    private long hiddenAt;

    public QuickWindow(AppModel app)
    {
        DataContext = app;
        InitializeComponent();
        HelpWindow.Attach(this, app, "quick");
        Deactivated += (_, _) => { if (Pin.IsChecked != true && !OwnedWindows.OfType<HelpWindow>().Any()) Hide(); };
        IsVisibleChanged += (_, e) => { if (e.NewValue is false) hiddenAt = Environment.TickCount64; };
        PreviewKeyDown += (_, e) => { if (e.Key == Key.Escape) { e.Handled = true; Hide(); } };
        Closing += (_, e) => { e.Cancel = true; Hide(); };
    }

    public event Action? OpenMain;

    /// <summary>Clicking the tray icon first takes focus away and hides the panel. That click must not reopen it.</summary>
    public bool JustHidden => Environment.TickCount64 - hiddenAt < 250;

    public void ShowByClock()
    {
        var area = SystemParameters.WorkArea;
        Height = Math.Min(600, area.Height - 24);
        Left = area.Right - Width - 12;
        Top = area.Bottom - Height - 12;
        Show();
        Activate();
        if (DisplayOptions.Motion)
        {
            var ease = new CubicEase { EasingMode = EasingMode.EaseOut };
            var slide = new DoubleAnimation(Top + 26, Top, TimeSpan.FromMilliseconds(180)) { EasingFunction = ease, FillBehavior = FillBehavior.Stop };
            BeginAnimation(TopProperty, slide);
        }
        Chat.FocusComposer();
    }

    private void OnOpenMain(object sender, RoutedEventArgs e) => OpenMain?.Invoke();
}
