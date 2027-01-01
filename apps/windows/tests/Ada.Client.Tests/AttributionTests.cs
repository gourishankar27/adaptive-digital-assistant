using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public class AttributionTests
{
    [Fact]
    public void Unknown_zone_never_guesses_the_owners_location()
    {
        Assert.Equal("UTC", MindModel.MapZone("UTC"));
        Assert.Null(MindModel.MapZone("unknown synthetic clock"));
        Assert.Equal("America/New_York", MindModel.MapZone("Eastern Standard Time"));
    }

    [Fact]
    public void Scalar_offsets_trim_emoji_and_combining_marks_without_trusting_partially_edited_paste()
    {
        var first = DraftOrigins.From("  I like 🌱. ", 'T');
        var mixed = first.Edit(first.Text + "cafe\u0301  ", first.Text.Length, 0, 7, 'P');
        var result = mixed.Ranges();
        Assert.Equal([new OriginRange(0, 10, "typed"), new OriginRange(10, 15, "pasted")], result);
        var next = mixed.Edit(mixed.Text.Replace("caf", "cam"), first.Text.Length + 2, 1, 1, 'T');
        Assert.Equal(["typed", "pasted", "typed", "pasted"], next.Ranges().Select(s => s.Origin));
        Assert.Equal("unknown", first.Edit("unrecognized change", 0, 0, 2, 'T').Ranges().Single().Origin);
    }

    [Fact]
    public void Undo_and_redo_restore_the_prior_origin_and_reset_forget_it()
    {
        var history = new DraftHistory();
        var original = DraftOrigins.From("I like mint.", 'P');
        var replacement = DraftOrigins.From("I like tea.", 'T');
        history.Change(original, replacement, false, false);
        Assert.Equal(original, history.Change(replacement, DraftOrigins.From(original.Text), true, false));
        Assert.Equal(replacement, history.Change(original, DraftOrigins.From(replacement.Text), false, true));
        history.Clear();
        Assert.Equal("unknown", history.Change(replacement, DraftOrigins.From(original.Text), true, false)
            .Ranges().Single().Origin);
    }

    [Fact]
    public void Quotation_and_voice_do_not_become_typed()
    {
        var clause = DraftOrigins.From("First “quoted text”", 'T');
        Assert.Equal(["typed", "quoted", "dictated"],
            clause.Dictate(clause.Text + " more", clause.Text.Length).Ranges().Select(r => r.Origin));
    }
}
