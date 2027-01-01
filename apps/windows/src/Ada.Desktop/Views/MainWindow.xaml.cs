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
        app.Finder.Restore += Navigate;
        Activated += (_, _) => app.Breeze.Interest();
        HelpWindow.Attach(this, app);
        IsVisibleChanged += (_, e) => { if (e.NewValue is false) {app.Input.Clear();app.Finder.Close(restore: false);} };
        if (app.Fixture is not null) Title = "ADA · Isolated test profile";
        Deactivated += (_, _) => { if (app.Coach.Offered) app.Coach.Clear(); };
        Deactivated += (_, _) => app.Ideas.Clear();
        Deactivated += (_, _) => app.Review.Clear();
        if(app.Fixture is null)
        {
            app.Follow.Foreground=()=>IsActive && IsVisible && WindowState!=WindowState.Minimized;
            Deactivated+=(_,_)=>app.Follow.Clear(true);
        }
        StateChanged += (_, _) =>
        {
            if (WindowState == WindowState.Minimized) app.Listener.Finish(); // No microphone behind a hidden window.
            if (WindowState == WindowState.Minimized) app.Finder.Close(restore: false);
            if(WindowState==WindowState.Minimized)app.Input.Clear();
            var big = WindowState == WindowState.Maximized;
            Root.Margin = big ? new Thickness(7) : new Thickness(0); // A borderless window overhangs the screen when maximized.
            Size.Content = big ? "\uE923" : "\uE922";
        };
    }

    internal static IEnumerable<T> Descendants<T>(DependencyObject root) where T : DependencyObject
    {
        for (int i = 0; i < System.Windows.Media.VisualTreeHelper.GetChildrenCount(root); i++)
        {
            var item = System.Windows.Media.VisualTreeHelper.GetChild(root, i);
            if (item is T typed) yield return typed;
            foreach (var nested in Descendants<T>(item)) yield return nested;
        }
    }

    private void HelpClick(object sender, RoutedEventArgs e) => HelpWindow.ShowFor(this, app);
    internal void Navigate(DeskLink? link)
    {
        if (link == null || app.Locked || !app.CanOpen(link.Page)) return;
        if (link.Help != null) { HelpWindow.ShowFor(this, app, link.Help); return; }
        app.Page = link.Page;
        Dispatcher.BeginInvoke(() =>
        {
            if (app.Locked || app.Page != link.Page) return;
            var element = Descendants<System.Windows.Controls.Control>(Root).FirstOrDefault(c => c.IsVisible && c.Focusable &&
                (link.Setting == null ? c is System.Windows.Controls.RadioButton r && Equals(r.Content, link.Page.ToString()) :
                c is System.Windows.Controls.CheckBox b && Equals(b.Content, link.Setting) ||
                c is System.Windows.Controls.ComboBox box && System.Windows.Automation.AutomationProperties.GetName(box) == link.Setting ||
                c is System.Windows.Controls.Button button && (Equals(button.Content, link.Setting) ||
                    button.DataContext is OptionRow option && option.Option.Label == link.Setting ||
                    link.Setting == "{Binding Reader.Try}" && button.Command == app.Reader.Try)));
            element?.BringIntoView();
            if (element?.IsEnabled == true) element.Focus();
            else if (link.Setting != null) app.Notice = "This control is currently unavailable. No access changed.";
        }, System.Windows.Threading.DispatcherPriority.ContextIdle);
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
