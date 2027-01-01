using System.Windows.Controls;

namespace Ada.Desktop.Views;

public partial class SettingsView : UserControl
{
    public SettingsView() => InitializeComponent();

    private void HelpClick(object sender, System.Windows.RoutedEventArgs e)
    {
        if (System.Windows.Window.GetWindow(this) is MainWindow { DataContext: Models.AppModel app } main)
            HelpWindow.ShowFor(main, app, (sender as Button)?.Tag as string);
    }
}
