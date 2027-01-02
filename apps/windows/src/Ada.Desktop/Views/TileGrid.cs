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
        return new Size(width, Rows(columns).Sum(HeightOfRow));
    }

    protected override Size ArrangeOverride(Size size)
    {
        var columns = Columns(size.Width);
        var tile = size.Width / columns;
        double top = 0;
        foreach (var row in Rows(columns))
        {
            var height = HeightOfRow(row);
            for (var column = 0; column < row.Length; column++)
                row[column].Arrange(new Rect(column * tile, top, tile, height));
            top += height;
        }
        return size;
    }

    private IEnumerable<UIElement[]> Rows(int columns) =>
        InternalChildren.Cast<UIElement>().Where(c => c.Visibility != Visibility.Collapsed).Chunk(columns);

    private static double HeightOfRow(UIElement[] row) => row.Max(c => c.DesiredSize.Height);
}
