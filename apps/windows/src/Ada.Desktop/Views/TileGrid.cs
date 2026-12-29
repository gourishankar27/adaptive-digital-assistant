using System.Windows;
using System.Windows.Controls;

namespace Ada.Desktop.Views;

/// <summary>As many equal columns as fit. Tiles in one row share a height.</summary>
public sealed class TileGrid : Panel
{
    public double MinTileWidth { get; set; } = 300;

    private int Columns(double width) => Math.Max(1, (int)(width / MinTileWidth));

    protected override Size MeasureOverride(Size available)
    {
        var width = double.IsInfinity(available.Width) ? MinTileWidth : available.Width;
        var columns = Columns(width);
        foreach (UIElement child in InternalChildren) child.Measure(new Size(width / columns, double.PositiveInfinity));
        return new Size(width, Rows(columns).Sum());
    }

    protected override Size ArrangeOverride(Size size)
    {
        var columns = Columns(size.Width);
        var tile = size.Width / columns;
        double top = 0;
        var at = 0;
        foreach (var height in Rows(columns))
        {
            for (var column = 0; column < columns && at < InternalChildren.Count; column++, at++)
                InternalChildren[at].Arrange(new Rect(column * tile, top, tile, height));
            top += height;
        }
        return size;
    }

    private IEnumerable<double> Rows(int columns) =>
        InternalChildren.Cast<UIElement>().Chunk(columns).Select(row => row.Max(child => child.DesiredSize.Height));
}
