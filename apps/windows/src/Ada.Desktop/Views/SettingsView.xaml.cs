using System.Windows.Controls;

namespace Ada.Desktop.Views;

public partial class SettingsView : UserControl
{
    public SettingsView() => InitializeComponent();

    private async void ShowDemo(object sender,System.Windows.RoutedEventArgs e)
    {
        if(System.Windows.Window.GetWindow(this) is not MainWindow {DataContext:Models.AppModel app} main)return;
        if(app.Mind.State?.ScopeId is not Guid sid || !app.Mind.Enabled("demo",sid))
        {
            app.Notice="Enable Demo in Mind for this space first.";
            return;
        }
        await app.TryAsync(async client=>
        {
            var fresh=await client.FeaturesAsync(sid,default);
            if(app.Api!=client || app.Locked || app.Page!=Models.Page.Settings ||
                !app.Mind.Enabled("demo",sid) || !fresh.Features.Any(f=>f.Feature=="demo" && f.Effective))return;
            DemoWindow.Launch(main,app,sid);
        });
    }

    private void HelpClick(object sender, System.Windows.RoutedEventArgs e)
    {
        if (System.Windows.Window.GetWindow(this) is MainWindow { DataContext: Models.AppModel app } main)
            HelpWindow.ShowFor(main, app, (sender as Button)?.Tag as string);
    }
}
