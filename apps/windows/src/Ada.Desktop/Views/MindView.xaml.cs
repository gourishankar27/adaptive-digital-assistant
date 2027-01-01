using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

namespace Ada.Desktop.Views;

public partial class MindView : UserControl
{
    public MindView() => InitializeComponent();

    private void PageShown(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (!IsVisible) return;
        Dispatcher.BeginInvoke(DispatcherPriority.Input, () =>
        {
            if (IsVisible && !IsKeyboardFocusWithin && Area.IsEnabled) Area.Focus();
        });
    }
}
