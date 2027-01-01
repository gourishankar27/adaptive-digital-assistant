using System.Text;
using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Models;

// Each code covers one UTF-16 unit while editing. Only normalized scalar positions leave Windows.
internal sealed record DraftOrigins(string Text, string Codes)
{
    public static DraftOrigins From(string value, char code = '?') => new(value, new string(code, value.Length));

    public DraftOrigins Edit(string next, int start, int removed, int added, char origin)
    {
        if (start < 0 || added < 0 || removed < 0 || start + added > next.Length ||
            start + removed > Text.Length || !Text.AsSpan(0, start).SequenceEqual(next.AsSpan(0, start)) ||
            !Text.AsSpan(start + removed).SequenceEqual(next.AsSpan(start + added))) return From(next);
        return new(next, Codes.Remove(start, removed).Insert(start, new string(origin, added)));
    }

    public DraftOrigins Dictate(string next, int keep)
    {
        var prefix = Math.Min(keep, Math.Min(next.Length, Text.Length));
        if (!next.AsSpan(0, prefix).SequenceEqual(Text.AsSpan(0, prefix))) return From(next);
        return new(next, Codes[..prefix] + new string('D', next.Length - prefix));
    }

    private static string Label(char marker) => marker switch
    {
        'T' => "typed", 'P' => "pasted", 'D' => "dictated", 'V' => "reviewed_voice",
        'Q' => "quoted", 'B' => "suggested", 'R' => "restored", _ => "unknown"
    };

    public OriginRange[] Ranges()
    {
        var message = Text.Trim();
        var offset = Text.Length - Text.TrimStart().Length;
        var chars = Codes.AsSpan(offset, message.Length).ToArray();
        // Isolate only the sentence containing an unresolved name.
        if (chars.Contains('U'))
        {
            int begin = 0;
            for (int i = 0; i < chars.Length; i++)
                if (i == chars.Length-1 || ".!?。！？".Contains(message[i]))
                {
                    if (chars.AsSpan(begin, i-begin+1).Contains('U'))
                        for (int j = begin; j <= i; j++) if (chars[j] is 'V' or 'U') chars[j] = '?';
                    begin = i + 1;
                }
        }
        foreach (Match quote in Regex.Matches(message, """“[^”]*”|"[^"]*"|‘[^’]*’|(?<!\w)'[^']*'(?!\w)|`[^`]*`|^>.*$""", RegexOptions.Multiline))
            for (var i = quote.Index; i < quote.Index + quote.Length; ++i)
                if (chars[i] is 'T' or 'V') chars[i] = 'Q';
        var spans = new List<OriginRange>();
        int pos = 0, scalar = 0;
        foreach (var rune in message.EnumerateRunes())
        {
            var value = chars[pos];
            if (rune.Utf16SequenceLength == 2 && chars[pos + 1] != value) value = '?';
            pos += rune.Utf16SequenceLength;
            var label = Label(value);
            if (spans.Count > 0 && spans[^1].Origin == label)
                spans[^1] = spans[^1] with { End = scalar + 1 };
            else spans.Add(new OriginRange(scalar, scalar + 1, label));
            scalar++;
        }
        return spans.Count > 1024 ? [new OriginRange(0, scalar, "unknown")] : spans.ToArray();
    }
}

/// <summary>Bound undo to the current editor and conversation. An unfamiliar edit loses trust.</summary>
internal sealed class DraftHistory
{
    private readonly List<DraftOrigins> undo = [], redo = [];

    public DraftOrigins Change(DraftOrigins before, DraftOrigins after, bool reverse, bool forward)
    {
        var from = reverse ? undo : redo;
        var to = reverse ? redo : undo;
        if (reverse || forward)
        {
            var index = from.FindLastIndex(old => old.Text == after.Text);
            if (index < 0) { Clear(); return DraftOrigins.From(after.Text); }
            var result = from[index];
            from.RemoveRange(index, from.Count - index);
            to.Add(before);
            return result;
        }
        redo.Clear();
        undo.Add(before);
        if (undo.Count > 64) undo.RemoveAt(0);
        return after;
    }

    public void Clear() { undo.Clear(); redo.Clear(); }
}
