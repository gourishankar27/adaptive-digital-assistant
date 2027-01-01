using System.ComponentModel;
using System.Windows;

namespace Ada.Desktop.Views;

/// <summary>Mirror Windows preferences without changing system or profile settings.</summary>
internal static class DisplayOptions
{
    private static readonly string[] Paper = ["Night", "Pane", "Surface", "Glass", "Raised", "CardFill", "Selected", "Hover", "Mine", "PopupSurface"];
    private static readonly string[] Ink = ["Text", "Muted", "Faint", "Accent", "Good", "Danger", "Rose", "Cyan", "Stroke", "StrokeSoft", "Edge", "SelectedText", "GripBrush"];
    private static readonly string[] Keys = [..Paper, ..Ink, "PrimaryFill", "AccentInk", "Sky"];
    internal static bool Motion { get; private set; } = SystemParameters.ClientAreaAnimation && !SystemParameters.HighContrast;
    internal static event Action? Updated;

    internal static void Listen()
    {
        Apply(SystemParameters.HighContrast, SystemParameters.ClientAreaAnimation);
        SystemParameters.StaticPropertyChanged += Preferences;
    }

    internal static void Release() => SystemParameters.StaticPropertyChanged -= Preferences;

    private static void Preferences(object? sender, PropertyChangedEventArgs args)
    {
        if (args.PropertyName is nameof(SystemParameters.ClientAreaAnimation) or nameof(SystemParameters.HighContrast))
            Application.Current?.Dispatcher.InvokeAsync(() => Apply(SystemParameters.HighContrast, SystemParameters.ClientAreaAnimation));
    }

    internal static void Apply(bool contrast, bool motion)
    {
        var resources = Application.Current.Resources;
        Motion = motion && !contrast;
        foreach (var key in Keys) resources.Remove(key);
        if (contrast)
        {
            foreach (var k in Paper) resources[k] = SystemColors.WindowBrush;
            foreach (var k in Ink) resources[k] = SystemColors.WindowTextBrush;
            resources["PrimaryFill"] = SystemColors.WindowTextBrush;
            resources["AccentInk"] = SystemColors.WindowBrush;
            resources["Sky"] = Visibility.Hidden;
        }
        Updated?.Invoke();
    }
}
