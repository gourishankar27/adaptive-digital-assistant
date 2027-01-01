using System.ComponentModel;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using Ada.Desktop.Models;
using Page = Ada.Desktop.Models.Page;

namespace Ada.Desktop.Views;

public partial class HelpWindow : Window
{
    private readonly AppModel app;
    private readonly Window host;
    private readonly IInputElement? previous;
    private bool navigating;
    public static void Attach(Window window, AppModel app, string? surface = null)
    {
        window.PreviewKeyDown += (_, e) =>
        {
            if (e.Key != Key.F1 || app.Locked) return;
            e.Handled = true;
            var control = Keyboard.FocusedElement as Control;
            var label = (control as ContentControl)?.Content as string;
            string? context = surface;
            if (surface == null && control?.DataContext is OptionRow option)
                context = "grant." + option.Option.Feature;
            if (context == null && app.Page == Page.Settings)
            {
                if (control is ComboBox) label = System.Windows.Automation.AutomationProperties.GetName(control);
                context = app.Help.Topics().FirstOrDefault(x => x.Control != null && x.Control == label)?.Key;
            }
            ShowFor(window, app, context);
        };
    }

    internal static HelpWindow? ShowFor(Window owner, AppModel app, string? context = null)
    {
        if (app.Locked || !owner.IsVisible) return null;
        if (owner.OwnedWindows.OfType<HelpWindow>().FirstOrDefault() is { } active)
        {
            active.Select(context);
            if (app.Fixture == null) active.Activate();
            return active;
        }
        var help = new HelpWindow(owner, app, context);
        help.Show();
        return help;
    }

    private HelpWindow(Window owner, AppModel model, string? key)
    {
        app = model;
        host = owner;
        previous = Keyboard.FocusedElement;
        InitializeComponent();
        Owner = owner;
        if (app.Fixture != null)
        {
            WindowStartupLocation = WindowStartupLocation.Manual;
            ShowActivated = false;
            Left = Top = -10000;
        }
        else SourceInitialized += (_, _) => Shell.WindowEffects.Apply(this, true);
        app.PropertyChanged += Guard;
        host.IsVisibleChanged += VisibilityGuard;
        Closed += (_, _) =>
        {
            app.PropertyChanged -= Guard;
            host.IsVisibleChanged -= VisibilityGuard;
            Topics.ItemsSource = null;
            if (!navigating && !app.Locked && app.Fixture == null && previous is UIElement { IsVisible: true })
                Keyboard.Focus(previous);
        };
        PreviewKeyDown += (_, e) =>
        {
            if (e.Key == Key.Escape && !Topics.IsDropDownOpen) { e.Handled = true; Close(); }
        };
        Select(key);
    }

    private void Guard(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(AppModel.Locked) or nameof(AppModel.Link) && IsVisible) Close();
    }
    private void VisibilityGuard(object sender, DependencyPropertyChangedEventArgs e) { if (!host.IsVisible) Close(); }
    private void Select(string? context)
    {
        var rows = app.Help.Topics().ToArray();
        var key = context ?? (app.Finder.IsOpen ? "search" : app.IsSignedIn ? "page." + app.Page : "auth");
        Topics.ItemsSource = rows;
        Topics.SelectedItem = rows.FirstOrDefault(x => x.Key == key) ?? rows.First();
        SetButtons();
    }

    private void SetButtons()
    {
        bool enabled = host is MainWindow && !app.Locked && app.IsSignedIn;
        ShowPage.Visibility = Question.Visibility = enabled ? Visibility.Visible : Visibility.Collapsed;
        ShowPage.IsEnabled = Topics.SelectedItem is HelpTopic t && app.CanOpen(t.Page);
    }
    private void ChangedTopic(object sender, SelectionChangedEventArgs e)
    {
        if (Question == null) return;
        Message.Text = "";
        Article.ScrollToTop();
        SetButtons();
    }
    private void Dismiss(object sender, RoutedEventArgs e) => Close();
    private void Ask(object sender, RoutedEventArgs e)
    {
        if (host is not MainWindow || Topics.SelectedItem is not HelpTopic topic) return;
        if (!app.Help.PrepareQuestion(topic)) { Message.Text = "Finish the current turn or save the draft first."; return; }
        app.Finder.Close(restore: false);
        navigating = true;
        Close();
    }
    private void Navigate(object sender, RoutedEventArgs e)
    {
        if (host is not MainWindow main || Topics.SelectedItem is not HelpTopic topic || !app.CanOpen(topic.Page)) return;
        navigating = true;
        app.Finder.Close(restore: false);
        Close();
        main.Navigate(new DeskLink(topic.Title, topic.Page, topic.Control));
    }
}
