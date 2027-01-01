using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Media.Imaging;
using System.Xml.Linq;
using Microsoft.Win32;
using Windows.Data.Xml.Dom;
using Windows.UI.Notifications;

namespace Ada.Desktop.Shell;

/// <summary>
/// Notices through the Windows notification center. Windows discards an icon balloon while Do not disturb
/// is on. It keeps these, and its own "Show reminders" choice decides whether a reminder may still appear.
/// </summary>
public sealed class WindowsNotices(string folder)
{
    internal const string AppId = "Ada.Desktop";
    private const string ReminderTag = "reminder";
    private const string Group = "ada"; // Windows refuses to remove a notice that has no group.
    private ToastNotifier? notifier;
    // Windows calls back only while the notice object is alive.
    private readonly Dictionary<string, ToastNotification> shown = [];

    /// <summary>The notice Windows draws. Callers pass only general wording.</summary>
    internal static string Content(string title, string text, bool reminder)
    {
        var toast = new XElement("toast",
            new XElement("visual", new XElement("binding", new XAttribute("template", "ToastGeneric"),
                new XElement("text", title), new XElement("text", text))));
        if (reminder)
        {
            // Windows honours the reminder kind only when the notice has a button.
            toast.Add(new XAttribute("scenario", "reminder"),
                new XElement("actions", Button("Open ADA", "open", "foreground"), Button("Close", "dismiss", "system")));
        }
        return toast.ToString(SaveOptions.DisableFormatting);

        static XElement Button(string label, string argument, string kind) => new("action",
            new XAttribute("content", label), new XAttribute("arguments", argument), new XAttribute("activationType", kind));
    }

    /// <summary>False when Windows would not take the notice, so the caller can use the icon instead.</summary>
    public bool Show(string title, string text, bool reminder, Action onClick)
    {
        try
        {
            notifier ??= Register();
            var document = new XmlDocument();
            document.LoadXml(Content(title, text, reminder));
            var tag = reminder ? ReminderTag : "notice";
            var notice = new ToastNotification(document) { Tag = tag, Group = Group,
                ExpirationTime = reminder ? DateTimeOffset.Now.AddDays(1) : DateTimeOffset.Now.AddMinutes(1) };
            notice.Activated += (_, _) => onClick();
            shown[tag] = notice;
            notifier.Show(notice);
            return true; // If the owner switched ADA off in Windows, that choice stands.
        }
        catch (Exception error) when (error is COMException or IOException or UnauthorizedAccessException or InvalidOperationException)
        {
            return false;
        }
    }

    /// <summary>Takes a reminder notice away once nothing is waiting, for example after it was handled on the phone.</summary>
    public void ClearReminder()
    {
        if (!shown.Remove(ReminderTag)) return;
        try { ToastNotificationManager.History.Remove(ReminderTag, Group, AppId); }
        catch (Exception error) when (error is COMException or InvalidOperationException) { /* It is already gone. */ }
    }

    /// <summary>Tells Windows the name and picture to show. One entry for this Windows account.</summary>
    private ToastNotifier Register()
    {
        using (var key = Registry.CurrentUser.CreateSubKey($@"Software\Classes\AppUserModelId\{AppId}"))
        {
            key.SetValue("DisplayName", "ADA");
            if (Picture() is { } picture) key.SetValue("IconUri", picture);
        }
        return ToastNotificationManager.CreateToastNotifier(AppId);
    }

    private string? Picture()
    {
        try
        {
            using var source = System.Windows.Application.GetResourceStream(new Uri("pack://application:,,,/ADA;component/Assets/ada.ico"))!.Stream;
            var frame = BitmapDecoder.Create(source, BitmapCreateOptions.None, BitmapCacheOption.OnLoad).Frames.MaxBy(f => f.PixelWidth)!;
            var encoder = new PngBitmapEncoder();
            encoder.Frames.Add(BitmapFrame.Create(frame));
            Directory.CreateDirectory(folder);
            var path = Path.Combine(folder, "ada.png");
            using var file = File.Create(path);
            encoder.Save(file);
            return path;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or NotSupportedException) { return null; }
    }
}
