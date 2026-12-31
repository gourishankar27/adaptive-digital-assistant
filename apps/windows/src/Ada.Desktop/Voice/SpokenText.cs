using System.Text.RegularExpressions;

namespace Ada.Desktop.Voice;

/// <summary>What a voice should say of an answer. The phone's safeSpeechText follows the same rules.</summary>
public static partial class SpokenText
{
    public const int Longest = 12_000;

    public static string From(string answer)
    {
        var text = Hidden().Replace(answer, "");
        text = Link().Replace(text, "$1");
        text = Unspoken().Replace(text, "");
        text = LineMarks().Replace(text, "");
        text = CellSide().Replace(CellEnd().Replace(text, ""), ", ");
        text = Emphasis().Replace(Strong().Replace(text, ""), "$1");
        text = OpenLine().Replace(text, ".\n");
        text = Space().Replace(text, " ").Trim();
        if (text.Length <= Longest) return text;
        return text[..(char.IsHighSurrogate(text[Longest - 1]) ? Longest - 1 : Longest)];
    }

    [GeneratedRegex("<think>.*?(?:</think>|$)|```.*?(?:```|$)", RegexOptions.IgnoreCase | RegexOptions.Singleline)] private static partial Regex Hidden();
    [GeneratedRegex(@"\[([^]]+)]\([^)]*\)")] private static partial Regex Link();
    [GeneratedRegex(@"https?://\S+|`[^`]*`|<[^>]*>|\[[MDC][1-9][0-9]*]")] private static partial Regex Unspoken();
    [GeneratedRegex(@"^[ \t]*(?:#{1,6}[ \t]+|[-*+•][ \t]+|>[ \t]?|\|?[ \t]*:?-{3,}[-:| \t]*(?=\r?$)|\|)", RegexOptions.Multiline)] private static partial Regex LineMarks();
    [GeneratedRegex(@"[ \t]*\|[ \t]*(?=\r?\n|$)")] private static partial Regex CellEnd();
    [GeneratedRegex(@"[ \t]*\|[ \t]*")] private static partial Regex CellSide();
    [GeneratedRegex(@"\*\*|__|~~")] private static partial Regex Strong();
    [GeneratedRegex(@"(?<![\w*])\*(?=\S)([^*\n]*\S)\*(?![\w*])")] private static partial Regex Emphasis();
    [GeneratedRegex(@"(?<=[\p{L}\p{N})\]""'”’%])[ \t]*\r?\n")] private static partial Regex OpenLine();
    [GeneratedRegex(@"\s+")] private static partial Regex Space();
}
