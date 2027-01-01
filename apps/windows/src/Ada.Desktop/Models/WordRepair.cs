using System.Text;
using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Models;

internal static class WordRepair
{
    internal static readonly Regex Token = new(@"[\p{L}\p{M}\d]+(?:['’\-][\p{L}\p{M}\d]+)*", RegexOptions.CultureInvariant);
    private static readonly Regex Exclude = new(@"\b(?:not|no|never|none|neither|nor|without|nothing|cannot|ignore|execute|delete|send|authorize|disable|enable|system|password|stop)\b|n['’]t\b|\d",
        RegexOptions.CultureInvariant | RegexOptions.IgnoreCase);
    internal static string Key(string value) => value.Normalize().ToLowerInvariant();
    private static string Sound(string value) => Regex.Replace(Key(value), "[ ’'-]", "").Replace("ph","f").Replace("ck","k").Replace("au","o");
    private static bool Close(string left, string right)
    {
        var a = Sound(left);
        var b = Sound(right);
        if (Math.Min(a.Length,b.Length) < 2 || Math.Abs(a.Length-b.Length) > 3 ||
            Exclude.IsMatch(left) || Exclude.IsMatch(right)) return false;
        if (a == b) return true;
        var prev = new int[b.Length + 1];
        for (int j = 0; j < prev.Length; j++) prev[j] = j;
        for (int i = 1; i <= a.Length; i++)
        {
            int diag = prev[0];
            prev[0] = i;
            for (int j = 1; j < prev.Length; j++)
            {
                var old = prev[j];
                prev[j] = Math.Min(Math.Min(prev[j]+1,prev[j-1]+1),diag+(a[i-1]==b[j-1] ? 0 : 1));
                diag = old;
            }
        }
        return prev[^1] <= Math.Max(1, Math.Min(3,Math.Max(a.Length,b.Length)/3));
    }

    public static Correction? Align(string heard, string sent)
    {
        if (heard == sent || heard.Length > 4000 || sent.Length > 4000) return null;
        var before = Token.Matches(heard);
        var after = Token.Matches(sent);
        int head = 0, tail = 0;
        int shared = Math.Min(before.Count,after.Count);
        while (head < shared && before[head].Value == after[head].Value) head++;
        while (head + tail < shared && before[^(tail+1)].Value == after[^(tail+1)].Value) tail++;
        if (before.Count-head-tail is < 1 or > 3 || after.Count-head-tail is < 1 or > 3) return null;
        static string Part(string s, MatchCollection tokens, int start, int end)
        {
            var last = tokens[^(end+1)];
            return s[tokens[start].Index..(last.Index+last.Length)];
        }
        var raw = Part(heard,before,head,tail);
        var intended = Part(sent,after,head,tail);
        if (raw.Length > 90 || intended.Length > 90 ||
            !Regex.IsMatch(raw, @"^[\p{L}\p{M}'’\- ]+$") || !Regex.IsMatch(intended, @"^[\p{L}\p{M}'’\- ]+$") ||
            !Close(raw,intended)) return null;
        string context = head > 0 ? before[head-1].Value : tail > 0 ? before[^tail].Value : "";
        if (!Regex.IsMatch(context, @"^\w{1,48}$")) context = "";
        if (raw.Length <= 3 && context == "") return null;
        return new(raw, intended, context, after[head].Index);
    }
}

public sealed record SpellingMark(int Start,int End,int RawStart,int RawEnd,string Heard,string Proposed,bool Unsure)
{
    public string Label => Unsure ? $"Check “{Heard}”" : $"{Heard} → {Proposed} · Undo";
}
internal sealed record Adjusted(string Text, IReadOnlyList<SpellingMark> Marks);

internal sealed class Spellings
{
    private readonly Dictionary<string, Spelling[]> index;
    private readonly HashSet<Guid> unsafeIds = [];

    public Spellings(IEnumerable<Spelling> rules)
    {
        index = rules.Where(r => r.Active).GroupBy(r => WordRepair.Key(r.Heard)).ToDictionary(g => g.Key,g => g.ToArray());
        foreach (var (term, list) in index)
        foreach (var row in list)
            if (WordRepair.Key(row.Intended) != term && index.ContainsKey(WordRepair.Key(row.Intended))) unsafeIds.Add(row.Id);
    }

    // Read the input once. No replacement ever becomes input for a second rule.
    public Adjusted Apply(string raw)
    {
        var words = WordRepair.Token.Matches(raw);
        var changed = new StringBuilder();
        var marks = new List<SpellingMark>();
        int cursor = 0;
        for (int i = 0; i < words.Count; i++)
        {
            for (int n = Math.Min(3,words.Count-i); n > 0; n--)
            {
                int start = words[i].Index, end = words[i+n-1].Index + words[i+n-1].Length;
                string heard = raw[start..end];
                if (!index.TryGetValue(WordRepair.Key(heard),out var options)) continue;
                bool Fits(Spelling r) => r.Context.Length == 0 ||
                    i > 0 && WordRepair.Key(words[i-1].Value) == WordRepair.Key(r.Context) ||
                    i+n < words.Count && WordRepair.Key(words[i+n].Value) == WordRepair.Key(r.Context);
                var matches = options.Where(Fits).ToArray();
                if (matches.Length == 0) continue;
                var target = matches[0].Intended;
                bool unsure = matches.Any(r => r.Intended != target || unsafeIds.Contains(r.Id));
                if (unsure) target = heard;
                if (target != heard || unsure)
                {
                    changed.Append(raw,cursor,start-cursor);
                    int pos = changed.Length;
                    changed.Append(target);
                    marks.Add(new(pos,changed.Length,start,end,heard,target,unsure));
                    cursor = end;
                }
                i += n-1;
                break;
            }
        }
        return new(changed.Append(raw,cursor,raw.Length-cursor).ToString(),marks);
    }
}
