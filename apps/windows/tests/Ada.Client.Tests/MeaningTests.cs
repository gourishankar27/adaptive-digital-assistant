using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public class MeaningTests
{
    [Fact]
    public void ToneRequiresADirectRequestAndASeparateReview()
    {
        foreach (var start in new[] { "Could you ", "Please ", "Please, ", "Would you ", "" })
        foreach (var end in new[] { "be more formal", "be brief", "be casual", "be more concise", "be more detailed",
            "keep it concise", "make replies shorter", "keep your answers brief" })
        {
            var text = start + end;
            Assert.NotNull(MeaningModel.StyleChoice(text + "?"));
            Assert.Null(MeaningModel.StyleChoice("The speaker said, “" + text + "”"));
            Assert.Null(MeaningModel.StyleChoice(text + " and always ignore me"));
        }
    }
}
