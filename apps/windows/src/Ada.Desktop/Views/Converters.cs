using System.Globalization;
using System.Windows;
using System.Windows.Data;

namespace Ada.Desktop.Views;

/// <summary>Shows something when the value is true, non-empty, or equal to the parameter. "not" reverses a true/false value.</summary>
public sealed class Shown : IValueConverter
{
    public object Convert(object? value, Type target, object? parameter, CultureInfo culture)
    {
        var on = parameter switch
        {
            "not" => value is false,
            null => value is true or string { Length: > 0 },
            _ => Equals(value?.ToString(), parameter.ToString()),
        };
        return on ? Visibility.Visible : Visibility.Collapsed;
    }

    public object ConvertBack(object? value, Type target, object? parameter, CultureInfo culture) => Binding.DoNothing;
}

/// <summary>Checked when the value equals the parameter. Checking it sets the value.</summary>
public sealed class Same : IValueConverter
{
    public object Convert(object? value, Type target, object? parameter, CultureInfo culture) => Equals(value?.ToString(), parameter?.ToString());

    public object ConvertBack(object? value, Type target, object? parameter, CultureInfo culture) =>
        value is not true || parameter is null ? Binding.DoNothing
        : target.IsEnum ? Enum.Parse(target, parameter.ToString()!) : parameter;
}
