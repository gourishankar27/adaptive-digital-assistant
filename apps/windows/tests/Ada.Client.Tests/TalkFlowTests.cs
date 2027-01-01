using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public sealed class TalkFlowTests
{
    [Fact]
    public void A_withdrawn_or_partial_answer_has_no_review_actions()
    {
        var row = new MessageRow { Mine = false };
        Assert.False(row.HasAnswer);
        row.Text = "A draft with a label [M1]";
        Assert.True(row.HasAnswer && row.HasSources);
        foreach (var state in Enum.GetValues<RowState>().Where(value => value != RowState.Settled))
        {
            row.State = state;
            Assert.False(row.HasAnswer);
            Assert.False(row.HasSources);
        }
        row.State = RowState.Settled;
        Assert.True(row.HasAnswer);
        row.Text = "";
        Assert.False(row.HasAnswer);
        Assert.False(new MessageRow { Mine = true, Text = "Owner words" }.HasAnswer);
    }

    [Fact]
    public void Forty_unfinished_and_forty_finished_endings()
    {
        string[] parts=["between","because","and","or","but","the","with","so","if","when"];
        string[] prompts=["Explain the distinction","Help me understand","I was wondering","The rover moved"];
        foreach(var prompt in prompts)
        foreach(var connector in parts)
        {
            Assert.True(TalkFlow.Joinable(prompt+" "+connector,"a control and a feedback loop",1025));
            Assert.False(TalkFlow.Joinable(prompt+" "+connector+" that.","and the feedback loop",1025));
        }
        Assert.False(TalkFlow.Joinable("What is latency?","how much is the offset?",400));
        Assert.False(TalkFlow.Joinable("What if","Where do I buy it?",400));
        Assert.False(TalkFlow.Joinable("Tell me something","more detail",25));
        Assert.False(TalkFlow.Joinable("Tell me about","the motor",60000));
        Assert.False(TalkFlow.Joinable("Open the file and","the terminal",100));
        Assert.True(TalkFlow.Joinable("Explain the difference between","cogs and gears",20000));
        Assert.False(TalkFlow.Joinable("Explain the difference between","cogs and gears",20001));
        Assert.False(TalkFlow.Joinable("I think that","yes",1000));
    }
    [Fact]
    public void Spacing_origins_noise_and_terminal_proof()
    {
        foreach(var sound in new[]{"", "   ","...","uh, um...", "[cough]", "(music)", "hmm."})
            Assert.False(TalkFlow.Words(sound));
        foreach(var word in new[]{"yes","No.","tomorrow","I hear a cough","um, try again","🎛 dial"})
            Assert.True(TalkFlow.Words(word));
        var joined=TalkFlow.Combine(DraftOrigins.From("  One 🌿 and   ",'T'),DraftOrigins.From(" two",'D'));
        Assert.Equal("One 🌿 and two",joined.Text);
        Assert.Equal("typed",joined.Ranges()[0].Origin);
        Assert.Equal("dictated",joined.Ranges()[^1].Origin);
        Assert.Equal("One, two",TalkFlow.Append("One",", two"));
        Assert.Equal("One two",TalkFlow.Append("One  "," two"));
        var id=Guid.NewGuid();var cid=Guid.NewGuid();
        var status=new StreamStatus(id,cid,1,true,"cancelled",4,1,"",new Reply(id,cid,"failed",null,"request_cancelled",1));
        Assert.True(TalkFlow.Cancelled(status,cid,id));
        foreach(var bad in new[]{status with{Attempt=2},status with{Available=false},status with{StreamState="running"},
            status with{Provisional="late"},status with{ConversationId=Guid.NewGuid()},status with{Result=status.Result with {ErrorCode="provider_timeout"}}})
            Assert.False(TalkFlow.Cancelled(bad,cid,id));
    }
}
