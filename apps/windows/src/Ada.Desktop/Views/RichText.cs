using System.Text;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Input;
using System.Windows.Media;

namespace Ada.Desktop.Views;

/// <summary>
/// Read-only, selectable text with the small part of Markdown that answers use. Everything is drawn as
/// text: no images, no HTML, no clickable links, nothing that can run.
/// </summary>
public sealed partial class RichText : RichTextBox
{
    public static readonly DependencyProperty SourceProperty = DependencyProperty.Register(nameof(Source), typeof(string), typeof(RichText),
        new PropertyMetadata("", (d, _) => ((RichText)d).Render()));
    public static readonly DependencyProperty PlainProperty = DependencyProperty.Register(nameof(Plain), typeof(bool), typeof(RichText),
        new PropertyMetadata(false, (d, _) => ((RichText)d).Render()));

    private static readonly FontFamily Mono = new("Cascadia Mono, Consolas");
    private static readonly Brush CodeFill = Frozen(0x99070816), Chip = Frozen(0x33A48CFF), ChipInk = Frozen(0xFFD4C8FF), Rule = Frozen(0xFF2A2D4A);

    public RichText()
    {
        IsReadOnly = true;
        IsDocumentEnabled = false;
        IsTabStop = false;
        IsUndoEnabled = false;
        Background = Brushes.Transparent;
        BorderThickness = new Thickness(0);
        Padding = new Thickness(0);
        SelectionBrush = Frozen(0xFF8A6CFF);
        VerticalScrollBarVisibility = HorizontalScrollBarVisibility = ScrollBarVisibility.Disabled;
        FocusVisualStyle = null;
        Cursor = Cursors.IBeam;
    }

    public string Source { get => (string)GetValue(SourceProperty); set => SetValue(SourceProperty, value); }
    /// <summary>The owner's own words are shown exactly as typed.</summary>
    public bool Plain { get => (bool)GetValue(PlainProperty); set => SetValue(PlainProperty, value); }

    protected override void OnPreviewMouseWheel(MouseWheelEventArgs e)
    {
        // Let the conversation scroll instead of this one message.
        e.Handled = true;
        (Parent as UIElement ?? VisualTreeHelper.GetParent(this) as UIElement)?.RaiseEvent(
            new MouseWheelEventArgs(e.MouseDevice, e.Timestamp, e.Delta) { RoutedEvent = MouseWheelEvent, Source = this });
    }

    private void Render()
    {
        var document = new FlowDocument { PagePadding = new Thickness(0), TextAlignment = TextAlignment.Left };
        Follow(FlowDocument.FontFamilyProperty, nameof(FontFamily));
        Follow(FlowDocument.FontSizeProperty, nameof(FontSize));
        Follow(FlowDocument.ForegroundProperty, nameof(Foreground));
        if (Plain) document.Blocks.Add(Line([new Run(Source ?? "")], 0));
        else foreach (var block in Blocks(Source ?? "")) document.Blocks.Add(block);
        if (document.Blocks.LastBlock is { } last) last.Margin = new Thickness(last.Margin.Left, last.Margin.Top, 0, 0);
        Document = document;

        void Follow(DependencyProperty property, string mine) => document.SetBinding(property, new System.Windows.Data.Binding(mine) { Source = this });
    }

    private static Paragraph Line(IEnumerable<Inline> text, double after, double indent = 0)
    {
        var p = new Paragraph { Margin = new Thickness(indent, 0, 0, after), LineHeight = 23 };
        p.Inlines.AddRange(text);
        return p;
    }

    private static IEnumerable<Block> Blocks(string text)
    {
        var lines = text.Replace("\r\n", "\n").Split('\n');
        var run = new List<string>();
        for (var i = 0; i < lines.Length; i++)
        {
            var line = lines[i];
            var trimmed = line.TrimStart();
            var fence = trimmed.StartsWith("```", StringComparison.Ordinal);
            var table = trimmed.StartsWith('|');
            var heading = Headings().Match(line);
            var item = Items().Match(line);
            if (run.Count > 0 && (fence || table || trimmed.Length == 0 || heading.Success || item.Success))
            {
                yield return Line(Inlines(string.Join('\n', run)), 10);
                run.Clear();
            }
            if (fence)
            {
                var code = new StringBuilder();
                while (++i < lines.Length && !lines[i].TrimStart().StartsWith("```", StringComparison.Ordinal)) code.AppendLine(lines[i]);
                yield return Code(code.ToString().TrimEnd());
            }
            else if (table)
            {
                var rows = new List<string>();
                for (; i < lines.Length && lines[i].TrimStart().StartsWith('|'); i++) rows.Add(lines[i].Trim());
                i--;
                yield return Grid(rows);
            }
            else if (heading.Success)
            {
                var p = Line(Inlines(heading.Groups[2].Value), 6);
                p.FontWeight = FontWeights.SemiBold;
                p.FontSize = heading.Groups[1].Length switch { 1 => 20, 2 => 18, _ => 16 };
                p.LineHeight = 28;
                p.Margin = new Thickness(0, 6, 0, 6);
                yield return p;
            }
            else if (item.Success)
            {
                var depth = Math.Min(4, item.Groups[1].Value.Replace("\t", "  ").Length / 2);
                var mark = item.Groups[2].Value is "-" or "*" or "+" ? "•" : item.Groups[2].Value;
                var p = Line([], 5, 20 + depth * 18);
                p.TextIndent = -18;
                p.Inlines.Add(new Run(mark + (mark == "•" ? "   " : "  ")) { Foreground = ChipInk });
                p.Inlines.AddRange(Inlines(item.Groups[3].Value));
                yield return p;
            }
            else if (trimmed.Length > 0) run.Add(line);
        }
        if (run.Count > 0) yield return Line(Inlines(string.Join('\n', run)), 10);
    }

    private static Paragraph Code(string text) => new(new Run(text))
    {
        FontFamily = Mono, FontSize = 13, LineHeight = 20, Background = CodeFill, Padding = new Thickness(14, 12, 14, 12),
        Margin = new Thickness(0, 2, 0, 12), BorderBrush = Rule, BorderThickness = new Thickness(1),
    };

    private static Block Grid(List<string> rows)
    {
        var cells = rows.Where(r => !Dividers().IsMatch(r)).Select(r => r.Trim('|').Split('|').Select(c => c.Trim()).ToArray()).ToList();
        if (cells.Count == 0) return Line([], 0);
        var table = new Table { CellSpacing = 0, Margin = new Thickness(0, 2, 0, 12), BorderBrush = Rule, BorderThickness = new Thickness(1) };
        var group = new TableRowGroup();
        for (var r = 0; r < cells.Count; r++)
        {
            var row = new TableRow();
            foreach (var text in cells[r])
                row.Cells.Add(new TableCell(Line(Inlines(text), 0))
                {
                    Padding = new Thickness(10, 6, 10, 6), BorderBrush = Rule, BorderThickness = new Thickness(0, r == 0 ? 0 : 1, 0, 0),
                    FontWeight = r == 0 && rows.Count > cells.Count ? FontWeights.SemiBold : FontWeights.Normal,
                });
            group.Rows.Add(row);
        }
        table.RowGroups.Add(group);
        return table;
    }

    private static List<Inline> Inlines(string text)
    {
        var result = new List<Inline>();
        var at = 0;
        foreach (Match m in Marks().Matches(text))
        {
            if (m.Index > at) result.Add(new Run(text[at..m.Index]));
            at = m.Index + m.Length;
            if (m.Groups["code"].Success) result.Add(new Run(m.Groups["code"].Value) { FontFamily = Mono, FontSize = 13, Background = CodeFill });
            else if (m.Groups["bold"].Success) result.Add(new Bold(new Run(m.Groups["bold"].Value)));
            else if (m.Groups["soft"].Success) result.Add(new Italic(new Run(m.Groups["soft"].Value)));
            else if (m.Groups["cite"].Success) result.Add(new Run(" " + m.Groups["cite"].Value + " ") { FontSize = 11, Background = Chip, Foreground = ChipInk, FontWeight = FontWeights.SemiBold });
            else result.Add(new Run($"{m.Groups["name"].Value} ({m.Groups["link"].Value})"));
        }
        if (at < text.Length) result.Add(new Run(text[at..]));
        return result;
    }

    private static SolidColorBrush Frozen(uint argb)
    {
        var brush = new SolidColorBrush(Color.FromArgb((byte)(argb >> 24), (byte)(argb >> 16), (byte)(argb >> 8), (byte)argb));
        brush.Freeze();
        return brush;
    }

    [GeneratedRegex(@"^(#{1,4})\s+(.+?)\s*#*$")] private static partial Regex Headings();
    [GeneratedRegex(@"^(\s*)([-*+]|\d{1,3}[.)])\s+(.*)$")] private static partial Regex Items();
    [GeneratedRegex(@"^\|?[\s:|-]+\|?$")] private static partial Regex Dividers();
    [GeneratedRegex(@"`(?<code>[^`\n]+)`|\*\*(?<bold>[^*\n]+)\*\*|(?<![\w*])\*(?<soft>[^*\s][^*\n]*)\*(?![\w*])|\[(?<cite>[MDC][1-9]\d*)\]|\[(?<name>[^\]\n]+)\]\((?<link>[^)\s]+)\)", RegexOptions.CultureInvariant, 200)]
    private static partial Regex Marks();
}
