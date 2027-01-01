using System.Windows;
using System.Windows.Input;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

public partial class EdgeWindow : Window
{
    private bool releasing;

    internal EdgeWindow(AppModel app)
    {
        InitializeComponent();
        Topmost = app.Fixture == null;
        DataContext = app;
        HelpWindow.Attach(this, app, "setting.edge");
        PreviewKeyDown += (_, e) =>
        {
            if (e.Key != Key.Escape || app.Chat.Composing || app.Listener.On) return;
            e.Handled = true;
            app.Edge.Toggle.Execute(null);
        };
        Closing += (_, e) =>
        {
            if (releasing) return;
            e.Cancel = true;
            if (IsVisible) app.Edge.Toggle.Execute(null);
        };
    }

    internal void FocusDraft()
    {
        Activate();
        Box.FocusComposer();
    }

    internal void Release()
    {
        releasing = true;
        DataContext = null;
        Close();
    }
}
