using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Media;
using Ada.Desktop.Models;

namespace Ada.Desktop.Views;

internal sealed class WordMarks(TextBox editor) : Adorner(editor)
{
    protected override void OnRender(DrawingContext dc)
    {
        if (editor.DataContext is not ChatModel chat || chat.Draft != editor.Text || !editor.IsLoaded) return;
        var pen = new Pen(editor.TryFindResource("Accent") as Brush ?? editor.Foreground, 1.7)
            { DashStyle = DashStyles.Dot };
        dc.PushClip(new RectangleGeometry(new Rect(editor.RenderSize)));
        foreach (var mark in chat.Vocabulary.Marks)
        {
            if (mark.End > editor.Text.Length || mark.Start < 0) continue;
            double start = 0, y = -1, last = 0;
            for (int pos = mark.Start; pos < mark.End; ++pos)
            {
                var left = editor.GetRectFromCharacterIndex(pos);
                var right = editor.GetRectFromCharacterIndex(pos, true);
                if (left.IsEmpty || right.IsEmpty) continue;
                if (y != left.Bottom)
                {
                    if (y >= 0) dc.DrawLine(pen, new Point(start,y),new Point(last,y));
                    start = left.Left;
                    y = left.Bottom;
                }
                last = right.Right;
            }
            if (y >= 0) dc.DrawLine(pen, new Point(start,y), new Point(last,y));
        }
        dc.Pop();
    }

    internal static void Attach(TextBox editor)
    {
        var marks = new WordMarks(editor) { IsHitTestVisible = false, Focusable = false };
        VocabularyModel? source = null;
        AdornerLayer? layer = null;
        void Changed(object? sender, System.ComponentModel.PropertyChangedEventArgs e) => marks.InvalidateVisual();
        void Bind(ChatModel? chat)
        {
            if (source != null) source.PropertyChanged -= Changed;
            source = chat?.Vocabulary;
            if (source != null) source.PropertyChanged += Changed;
            marks.InvalidateVisual();
        }
        editor.Loaded += (_, _) =>
        {
            layer?.Remove(marks);
            layer = AdornerLayer.GetAdornerLayer(editor);
            layer?.Add(marks);
            Bind(editor.DataContext as ChatModel);
        };
        editor.Unloaded += (_, _) =>
        {
            layer?.Remove(marks);
            layer = null;
            Bind(null);
        };
        editor.DataContextChanged += (_, _) => { if (editor.IsLoaded) Bind(editor.DataContext as ChatModel); };
        editor.AddHandler(ScrollViewer.ScrollChangedEvent, new ScrollChangedEventHandler((_,_) => marks.InvalidateVisual()));
        editor.SizeChanged += (_, _) => marks.InvalidateVisual();
    }
}
