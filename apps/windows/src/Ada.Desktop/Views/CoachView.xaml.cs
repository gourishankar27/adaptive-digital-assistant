using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

public partial class CoachView : UserControl
{
    public CoachView() => InitializeComponent();

    private async void Shown(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (!IsVisible || DataContext is not CoachModel coach) return;
        await Dispatcher.Yield(DispatcherPriority.ContextIdle);
        if (!IsVisible || DataContext != coach) return;
        if (coach.Offered) await coach.RenderedAsync();
        else if (coach.IsOpen) Exit.Focus();
    }
}
