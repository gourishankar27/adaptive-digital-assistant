using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

/// <summary>The conversation, used by both the main window and the quick panel.</summary>
public partial class ChatView : UserControl
{
    private bool follow = true;
    private char next = '?';
    private int editSequence;

    private void Library(object sender, RoutedEventArgs e)
    {
        if (DataContext is not ChatModel chat || chat.Host.Locked) return;
        if (chat.Host.Api is not { HasLibrary: true } api)
        {
            chat.Host.Notice = "Chat library is unavailable on this server. No conversation was started.";
            return;
        }
        new LibraryWindow(chat, api) { Owner = Window.GetWindow(this) }.ShowDialog();
    }

    public ChatView()
    {
        InitializeComponent();
        WordMarks.Attach(Composer);
        DataContextChanged += (_, e) =>
        {
            if (e.OldValue is ChatModel old) { old.Grew -= Down; old.DraftReplaced -= ResetUndo; }
            if (e.NewValue is ChatModel chat) { chat.Grew += Down; chat.DraftReplaced += ResetUndo; }
        };
        Composer.PreviewTextInput += (_, _) => Expect('T');
        Composer.SelectionChanged += (_, _) =>
        {
            if (Composer.IsKeyboardFocused && DataContext is ChatModel model && Composer.Text == model.Draft)
            {
                model.Caret = Composer.SelectionStart;
                model.Selection = Composer.SelectionLength;
            }
        };
        TextCompositionManager.AddPreviewTextInputStartHandler(Composer, (_, _) =>
        {
            if (DataContext is ChatModel model) model.Composing = true;
        });
        Composer.PreviewTextInput += (_, _) => { if (DataContext is ChatModel model) model.Composing = false; };
        Composer.LostKeyboardFocus += (_, _) => { if (DataContext is ChatModel model) model.Composing = false; };
        DataObject.AddPastingHandler(Composer, (_, _) => Expect('P'));
        IsVisibleChanged += (_, e) =>
        {
            if (e.NewValue is true) Down(true);
            else (DataContext as ChatModel)?.Listener.Finish();
        };
        // The Stop button needs the app's busy state, which lives one level above the chat.
        SetBinding(TagProperty, new System.Windows.Data.Binding("DataContext")
        {
            RelativeSource = new System.Windows.Data.RelativeSource(System.Windows.Data.RelativeSourceMode.FindAncestor, typeof(Window), 1),
        });
    }

    private async void IdeaShown(object sender, DependencyPropertyChangedEventArgs e)
    {
        IdeaMore.IsExpanded=false;
        if (sender is not FrameworkElement { IsVisible: true, DataContext: IdeaModel ideas } box) return;
        await System.Windows.Threading.Dispatcher.Yield(System.Windows.Threading.DispatcherPriority.ContextIdle);
        if (box.IsVisible && box.DataContext == ideas) await ideas.RenderedAsync();
    }

    /// <summary>Tighter spacing for the quick panel.</summary>
    public bool Compact
    {
        set
        {
            if (!value) return;
            Header.Visibility = Visibility.Collapsed;
            OptionalCoach.Visibility = Visibility.Collapsed;
            OptionalIdea.Visibility = Visibility.Collapsed;
            AssessmentPanel.Visibility = Visibility.Collapsed;
            Scroll.Padding = new Thickness(18, 12, 10, 4);
            ComposerFrame.Margin = new Thickness(14, 0, 14, 14);
            BigOrb.Width = BigOrb.Height = 92;
            SpaceLabel.Visibility = Visibility.Collapsed;
        }
    }

    public void FocusComposer()
    {
        var model = DataContext as ChatModel;
        if (model?.Composing == true) return;
        int start = Math.Clamp(model?.Caret ?? Composer.Text.Length, 0, Composer.Text.Length);
        int count = Math.Clamp(model?.Selection ?? 0, 0, Composer.Text.Length - start);
        if (model?.Host.Fixture == null) Composer.Focus();
        Composer.Select(start, count);
    }

    private void Down(bool force)
    {
        if (!force && !follow) return;
        follow = true;
        Dispatcher.BeginInvoke(Scroll.ScrollToEnd, System.Windows.Threading.DispatcherPriority.Loaded);
    }

    private void OnScroll(object sender, ScrollChangedEventArgs e)
    {
        // Reading earlier text pauses following. Returning to the end resumes it.
        if (e.ExtentHeightChange == 0 && e.ViewportHeightChange == 0) follow = Scroll.VerticalOffset >= Scroll.ScrollableHeight - 40;
    }

    // Enter must end the recording and then send, not press the microphone button again.
    private void ToComposer(object sender, RoutedEventArgs e) => FocusComposer();

    private void ResetUndo()
    {
        next = '?';
        Composer.IsUndoEnabled = false;
        Composer.IsUndoEnabled = true;
    }

    private void Expect(char origin)
    {
        next = origin;
        var mark = ++editSequence;
        Dispatcher.BeginInvoke(System.Windows.Threading.DispatcherPriority.Normal, () =>
        {
            if (editSequence == mark) next = '?';
        });
    }

    private void OnWords(object sender, TextChangedEventArgs e)
    {
        var origin = next;
        next = '?';
        if (DataContext is not ChatModel chat) return;
        if (chat.Listener.On)
        {
            Composer.CaretIndex = Composer.Text.Length;
            Composer.ScrollToEnd();
            return;
        }
        if (Composer.Text == chat.Draft) return;
        var delta = e.Changes.Count == 1 ? e.Changes.First() : null;
        chat.Edit(Composer.Text, delta?.Offset ?? -1, delta?.RemovedLength ?? 0, delta?.AddedLength ?? 0,
            origin, e.UndoAction == UndoAction.Undo, e.UndoAction == UndoAction.Redo);
    }

    private void OnKey(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter && (Keyboard.Modifiers & ModifierKeys.Shift) != 0) Expect('T');
        if (e.Key is Key.Enter or Key.Escape && DataContext is ChatModel { Listener.On: true } listening)
        {
            // The first Enter ends the recording. The words are sent by the next one, after they were seen.
            e.Handled = true;
            if (!e.IsRepeat) listening.Listener.Finish();
            return;
        }
        if (e.IsRepeat && e.Key == Key.Enter && (Keyboard.Modifiers & ModifierKeys.Shift) == 0) { e.Handled = true; return; }
        if (e.Key != Key.Enter || e.ImeProcessedKey != Key.None || (Keyboard.Modifiers & ModifierKeys.Shift) != 0) return;
        e.Handled = true;
        if (DataContext is ChatModel chat && chat.Send.CanExecute(null)) chat.Send.Execute(null);
    }

    private void Copy(object sender, RoutedEventArgs e)
    {
        if ((sender as FrameworkElement)?.DataContext is not MessageRow row) return;
        try { Clipboard.SetDataObject(row.Text, true); }
        catch (COMException) { /* Another app is holding the clipboard. */ }
    }
}
