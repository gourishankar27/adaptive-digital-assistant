using System.ComponentModel;
using System.Windows;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

public partial class MainWindow : Window
{
    private readonly AppModel app;

    public MainWindow(AppModel app)
    {
        this.app = app;
        DataContext = app;
        Width = Math.Clamp(app.Preferences.Width, 880, Math.Max(880, SystemParameters.WorkArea.Width));
        Height = Math.Clamp(app.Preferences.Height, 600, Math.Max(600, SystemParameters.WorkArea.Height));
        InitializeComponent();
        if (app.Fixture is not null) Title = "ADA · Isolated test profile";
        Deactivated += (_, _) => { if (app.Coach.Offered) app.Coach.Clear(); };
        Deactivated += (_, _) => app.Ideas.Clear();
        Deactivated += (_, _) => app.Review.Clear();
        StateChanged += (_, _) =>
        {
            if (WindowState == WindowState.Minimized) app.Listener.Finish(); // No microphone behind a hidden window.
            var big = WindowState == WindowState.Maximized;
            Root.Margin = big ? new Thickness(7) : new Thickness(0); // A borderless window overhangs the screen when maximized.
            Size.Content = big ? "\uE923" : "\uE922";
        };
    }

    public void Remember()
    {
        if (WindowState == WindowState.Normal) app.Update(p => p with { Width = ActualWidth, Height = ActualHeight });
    }

    protected override void OnClosing(CancelEventArgs e)
    {
        if (app.Fixture is not null)
        {
            base.OnClosing(e);
            Application.Current?.Shutdown();
            return;
        }
        e.Cancel = true; // The app keeps running by the clock.
        Remember();
        Hide();
        base.OnClosing(e);
    }

    private void Minimize(object sender, RoutedEventArgs e) => WindowState = WindowState.Minimized;
    private void Maximize(object sender, RoutedEventArgs e) => WindowState = WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
    private void Close(object sender, RoutedEventArgs e) => Close();
}
