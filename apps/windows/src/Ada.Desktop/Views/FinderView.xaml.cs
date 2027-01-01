using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Threading;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

public partial class FinderView : UserControl
{
    private IInputElement? previous;

    public FinderView()
    {
        InitializeComponent();
        DataContextChanged += (_, e) =>
        {
            if (e.OldValue is FinderModel old)
            {
                old.RequestFocus -= FocusInput;
                old.Restore -= Return;
                old.ResultsReady -= Jump;
            }
            if (e.NewValue is FinderModel model)
            {
                model.RequestFocus += FocusInput;
                model.Restore += Return;
                model.ResultsReady += Jump;
            }
        };
        IsVisibleChanged += (_, e) => { if (e.NewValue is false) { Input.IsUndoEnabled = false; Input.IsUndoEnabled = true; } };
    }

    private void FocusInput()
    {
        if (!IsKeyboardFocusWithin) previous = Keyboard.FocusedElement;
        Dispatcher.BeginInvoke(() => { if (IsVisible) Input.Focus(); }, DispatcherPriority.Input);
    }

    private void Return(DeskLink? link)
    {
        var target = previous;
        previous = null;
        if (link == null && target is UIElement { IsVisible: true }) Keyboard.Focus(target);
    }

    private void Jump()
    {
        Dispatcher.BeginInvoke(() =>
        {
            if (!IsVisible || DataContext is not FinderModel { Reading: true } model) return;
            var item = model.Passage.FirstOrDefault(x => x.Chosen);
            if (item != null && Context.ItemContainerGenerator.ContainerFromItem(item) is FrameworkElement row)
            {
                Reading.ScrollToVerticalOffset(Reading.VerticalOffset + row.TranslatePoint(new Point(), Reading).Y - 8);
                Reading.Focus();
            }
        }, DispatcherPriority.ContextIdle);
    }

    private void Keys(object sender, KeyEventArgs e)
    {
        if (DataContext is not FinderModel model || SpacePicker(e)) return;
        if (e.Key == Key.Escape) model.Dismiss.Execute(null);
        else if (!model.Reading && e.Key is Key.Up or Key.Down)
        {
            model.Step(e.Key == Key.Up ? -1 : 1);
            if (model.Selected != null) Choices.ScrollIntoView(model.Selected);
        }
        else if (e.Key == Key.Enter && !model.Reading && (Input.IsKeyboardFocused || Choices.IsKeyboardFocusWithin))
            model.Open.Execute(null);
        else return;
        e.Handled = true;
    }

    private static bool SpacePicker(KeyEventArgs e) =>
        e.OriginalSource is ComboBox box && (box.IsDropDownOpen || e.Key != Key.Escape);

    private void Activate(object sender, MouseButtonEventArgs e)
    {
        if (DataContext is FinderModel model && e.OriginalSource is DependencyObject element &&
            ItemsControl.ContainerFromElement(Choices, element) is ListBoxItem) model.Open.Execute(null);
    }
}
