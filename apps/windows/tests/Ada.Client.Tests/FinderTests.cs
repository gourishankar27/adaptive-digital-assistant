using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class FinderTests
{
    [Fact]
    public void FoldAndBoundScalarOffsets()
    {
        Assert.Equal("CAFE", FinderModel.Fold("Café"));
        var item = new FoundItem(Guid.NewGuid(), null, Guid.NewGuid(), "Synthetic", "chat", "🌊 سلام 😀", 2, 6, 0);
        Assert.Equal(("🌊 ", "سلام", " 😀"), item.Parts());
        Assert.Throws<AdaException>(() => (item with { End = 100 }).Parts());
    }

    [Fact]
    public void MoreCountsExcludeAlreadyDisplayedItems()
    {
        var row = new MoveItem(Guid.NewGuid(), "work", Guid.NewGuid(), "stamp", "Open", "today", null, false, 0);
        var page = new MoveList(Guid.NewGuid(), 1, 0, "UTC", [row], new() { ["work"] = 7, ["review"] = 1 }, 8, 3, [], []);
        Assert.Equal(2, MoveModel.Links(page, null).Length);
        Assert.Contains(MoveModel.Links(page, null), r => r.Label == "6 more Tasks");
        Assert.Equal(3, MoveModel.Links(page, "work")[1].Cursor);
    }
}
