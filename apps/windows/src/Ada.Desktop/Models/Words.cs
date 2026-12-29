using System.Globalization;

namespace Ada.Desktop.Models;

/// <summary>Dates, times and titles as people say them.</summary>
public static class Words
{
    public static string Now => DateTime.Now.ToString("t", CultureInfo.CurrentCulture);

    public static string Time(long milliseconds)
    {
        var when = Local(milliseconds);
        var time = when.ToString("t", CultureInfo.CurrentCulture);
        return when.Date == DateTime.Today ? time : $"{Day(milliseconds)}, {time}";
    }

    public static string Day(long milliseconds)
    {
        var day = Local(milliseconds).Date;
        return (DateTime.Today - day).Days switch
        {
            0 => "Today",
            1 => "Yesterday",
            -1 => "Tomorrow",
            > 1 and < 7 => day.ToString("dddd", CultureInfo.CurrentCulture),
            _ => day.ToString(day.Year == DateTime.Today.Year ? "d MMM" : "d MMM yyyy", CultureInfo.CurrentCulture),
        };
    }

    public static DateTime Local(long milliseconds) => DateTimeOffset.FromUnixTimeMilliseconds(milliseconds).LocalDateTime;

    /// <summary>A short title from the first message, cut between words.</summary>
    public static string TitleFrom(string text)
    {
        var line = string.Join(' ', text.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));
        if (line.Length <= 48) return line;
        var cut = line.LastIndexOf(' ', 47);
        var end = cut > 20 ? cut : 47;
        if (char.IsHighSurrogate(line[end - 1])) end--;
        return line[..end].TrimEnd(',', '.', ';', ':') + "…";
    }

    public static string Greeting => DateTime.Now.Hour switch
    {
        >= 5 and < 12 => "Good morning",
        >= 12 and < 17 => "Good afternoon",
        >= 17 => "Good evening",
        _ => "Hello",
    };
}
