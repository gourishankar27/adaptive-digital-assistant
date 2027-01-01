using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

namespace Ada.Desktop.Views;

public partial class MindView : UserControl
{
    public MindView() => InitializeComponent();

    private void ReasonVisible(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (sender is not TextBlock { IsVisible: true } text) return;
        Dispatcher.BeginInvoke(DispatcherPriority.Loaded, () =>
        {
            if (text.IsVisible && !string.IsNullOrWhiteSpace(text.Text)) text.BringIntoView();
        });
    }

    private void PageShown(object sender, DependencyPropertyChangedEventArgs e)
    {
        if (!IsVisible) return;
        Dispatcher.BeginInvoke(DispatcherPriority.Input, () =>
        {
            if (IsVisible && !IsKeyboardFocusWithin && Area.IsEnabled) Area.Focus();
        });
    }
}
