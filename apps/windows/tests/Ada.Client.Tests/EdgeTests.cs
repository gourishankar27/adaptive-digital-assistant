using Ada.Desktop.Shell;
using System.Drawing;

namespace Ada.Client.Tests;

public sealed class EdgeTests
{
    [Theory]
    [InlineData(1.0)]
    [InlineData(1.5)]
    [InlineData(2.0)]
    public void ClampAcrossWorkAreasAndDpi(double scale)
    {
        foreach (var area in new[] { new Rectangle(-2000, 30, 1850, 960), new Rectangle(0, 0, 1260, 700) })
        foreach (var left in new[] { false, true })
        foreach (var fold in new[] { false, true })
        {
            var rect = EdgeLayout.Place(area, scale, left, fold);
            Assert.True(area.Contains(rect));
            Assert.Equal(left ? area.Left : area.Right, left ? rect.Left : rect.Right);
            Assert.Equal(fold ? 60 : 440, rect.Width / scale);
        }
    }

    [Fact]
    public void MissingOrUnsafeSignalsHoldThePanel()
    {
        Assert.False(EdgeLayout.Allowed(false, true, true, false));
        Assert.False(EdgeLayout.Allowed(true, null, true, false));
        Assert.False(EdgeLayout.Allowed(true, true, false, false));
        Assert.False(EdgeLayout.Allowed(true, true, true, true));
        Assert.True(EdgeLayout.Allowed(true, true, true, false));
        Assert.Equal(Rectangle.Empty, EdgeLayout.Place(Rectangle.Empty, 2, true, false));
    }
}
