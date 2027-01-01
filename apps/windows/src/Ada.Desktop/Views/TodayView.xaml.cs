using System.Windows.Controls;

namespace Ada.Desktop.Views;

public partial class TodayView : UserControl
{
    public TodayView() => InitializeComponent();

    private void ShowDecision(object sender, System.Windows.DependencyPropertyChangedEventArgs e)
    {
        if (sender is not StackPanel { IsVisible: true } details) return;
        Dispatcher.BeginInvoke(() => { if (details.IsVisible) details.BringIntoView(); },
            System.Windows.Threading.DispatcherPriority.Loaded);
    }
}
