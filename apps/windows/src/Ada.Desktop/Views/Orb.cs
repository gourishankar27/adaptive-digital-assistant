using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Animation;

namespace Ada.Desktop.Views;

/// <summary>ADA's presence: a violet orb with one orbiting light. It moves only while visible, and only if Windows animations are on.</summary>
public sealed class Orb : FrameworkElement
{
    public static readonly DependencyProperty ActiveProperty = Register(nameof(Active), false);
    public static readonly DependencyProperty DimProperty = Register(nameof(Dim), false);
    public static readonly DependencyProperty RestsProperty = Register(nameof(Rests), false);
    private static readonly DependencyProperty AngleProperty = Register("Angle", 40.0);
    private static readonly DependencyProperty BreathProperty = Register("Breath", 0.0);

    private static DependencyProperty Register<T>(string name, T value) => DependencyProperty.Register(name, typeof(T), typeof(Orb),
        new FrameworkPropertyMetadata(value, FrameworkPropertyMetadataOptions.AffectsRender,
            (d, e) => { if (e.Property == ActiveProperty || e.Property == RestsProperty) ((Orb)d).Move(); }));

    public Orb()
    {
        IsHitTestVisible = false;
        IsVisibleChanged += (_, _) => Move();
        Loaded += (_, _) => { DisplayOptions.Updated += Move; Move(); };
        Unloaded += (_, _) => { DisplayOptions.Updated -= Move; Still(); };
    }

    /// <summary>Faster orbit while ADA is answering.</summary>
    public bool Active { get => (bool)GetValue(ActiveProperty); set => SetValue(ActiveProperty, value); }
    /// <summary>Grey when ADA can't be reached.</summary>
    public bool Dim { get => (bool)GetValue(DimProperty); set => SetValue(DimProperty, value); }

    /// <summary>Moves only while <see cref="Active"/>. A long chat has one orb for every answer.</summary>
    public bool Rests { get => (bool)GetValue(RestsProperty); set => SetValue(RestsProperty, value); }

    private void Move()
    {
        if (!IsVisible || (Rests && !Active) || !DisplayOptions.Motion) { Still(); return; }
        var from = (double)GetValue(AngleProperty) % 360;
        var orbit = new DoubleAnimation(from, from + 360, TimeSpan.FromSeconds(Active ? 2.4 : 18)) { RepeatBehavior = RepeatBehavior.Forever };
        var breath = new DoubleAnimation(0, 1, TimeSpan.FromSeconds(Active ? 0.9 : 3.6))
        {
            AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever, EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut },
        };
        Timeline.SetDesiredFrameRate(orbit, Active ? 60 : 24);
        Timeline.SetDesiredFrameRate(breath, 24);
        BeginAnimation(AngleProperty, orbit);
        BeginAnimation(BreathProperty, breath);
    }

    private void Still()
    {
        BeginAnimation(AngleProperty, null);
        BeginAnimation(BreathProperty, null);
    }

    protected override Size MeasureOverride(Size available) =>
        new(double.IsInfinity(available.Width) ? 40 : available.Width, double.IsInfinity(available.Height) ? 40 : available.Height);

    protected override void OnRender(DrawingContext dc)
    {
        var size = Math.Min(ActualWidth, ActualHeight);
        if (size <= 0) return;
        var center = new Point(ActualWidth / 2, ActualHeight / 2);
        var breath = (double)GetValue(BreathProperty);
        var angle = (double)GetValue(AngleProperty) * Math.PI / 180;
        var r = size * 0.29;
        var (light, main, deep, dot) = Dim
            ? (Hex(0xB8BDD3), Hex(0x6B7090), Hex(0x3A3E58), Hex(0xB8BDD3))
            : (Hex(0xE9E2FF), Hex(0x8A6CFF), Hex(0x3B2A8F), Hex(0x68D8FF));

        var glow = new RadialGradientBrush(Fade(main, (byte)(70 + 45 * breath)), Fade(main, 0));
        dc.DrawEllipse(glow, null, center, size * (0.46 + 0.04 * breath), size * (0.46 + 0.04 * breath));

        var tilt = new RotateTransform(-24, center.X, center.Y);
        double rx = size * 0.45, ry = size * 0.165;
        var pen = new Pen(new SolidColorBrush(Fade(Hex(0xD4C8FF), 150)), Math.Max(1, size * 0.018));
        var spot = new Point(center.X + rx * Math.Cos(angle), center.Y + ry * Math.Sin(angle));
        var behind = Math.Sin(angle) < 0;

        dc.PushTransform(tilt);
        dc.DrawGeometry(null, pen, Half(center, rx, ry, back: true));
        if (behind) Light(dc, spot, size, dot);
        dc.Pop();

        var body = new RadialGradientBrush { GradientOrigin = new Point(0.34, 0.28), Center = new Point(0.45, 0.42), RadiusX = 0.66, RadiusY = 0.66 };
        body.GradientStops.Add(new GradientStop(light, 0));
        body.GradientStops.Add(new GradientStop(main, 0.42));
        body.GradientStops.Add(new GradientStop(deep, 1));
        dc.DrawEllipse(body, null, center, r, r);

        dc.PushTransform(tilt);
        dc.DrawGeometry(null, pen, Half(center, rx, ry, back: false));
        if (!behind) Light(dc, spot, size, dot);
        dc.Pop();
    }

    private static void Light(DrawingContext dc, Point at, double size, Color color)
    {
        var halo = size * 0.1;
        dc.DrawEllipse(new RadialGradientBrush(Fade(color, 150), Fade(color, 0)), null, at, halo, halo);
        dc.DrawEllipse(new SolidColorBrush(color), null, at, size * 0.036, size * 0.036);
    }

    private static StreamGeometry Half(Point c, double rx, double ry, bool back)
    {
        var shape = new StreamGeometry();
        using var draw = shape.Open();
        draw.BeginFigure(new Point(c.X - rx, c.Y), false, false);
        draw.ArcTo(new Point(c.X + rx, c.Y), new Size(rx, ry), 0, false, back ? SweepDirection.Clockwise : SweepDirection.Counterclockwise, true, false);
        return shape;
    }

    private static Color Hex(int rgb) => Color.FromRgb((byte)(rgb >> 16), (byte)(rgb >> 8), (byte)rgb);
    private static Color Fade(Color c, byte alpha) => Color.FromArgb(alpha, c.R, c.G, c.B);
}
