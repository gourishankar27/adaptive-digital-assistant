using Ada.Client;
using System.Text.RegularExpressions;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    // Match a complete question about attribution. Never consume a general "why?" or an embedded request.
    [GeneratedRegex(@"^(?:please |hey ada |ada )?(?:how (?:do|did|would) you know(?: (?:that|this|it|that about me|about me|that was true))?|(?:where|when) (?:did|do) you (?:get|learn|hear|read|find|see|pick up) (?:this|that|it|that detail)(?: from| about me)?|(?:what|which) (?:is |was )?(?:your |the )?(?:source|evidence|reference|basis)(?: for (?:that|this|it|your answer))?|what did you base (?:that|this|your answer) on|(?:show|tell|give) me (?:your |the )?(?:source|evidence|quote|citation)(?: for (?:that|this|it|your answer))?|(?:when|where) did I (?:say|mention|tell you|write) (?:that|this|it)|why do you (?:believe|think|remember) (?:that|this))$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant|RegexOptions.NonBacktracking)]
    internal static partial Regex SourceQuestion();

    internal static bool AsksForSource(string text)=>text.Length<=128 &&
        SourceQuestion().IsMatch(string.Join(' ',text.Trim().TrimEnd('?', '.', '!').Replace(",","").Split(' ',StringSplitOptions.RemoveEmptyEntries)));
    public bool CanAge=>Available("sureness");
    public Command Age {get;}
    public Command How {get;}

    internal async Task<bool> AskSource(string text)
    {
        if(app.Page!=Page.Chat || !app.Mind.Enabled("sureness",app.Chat.ScopeId) || !AsksForSource(text))return false;
        if(app.Chat.Messages.LastOrDefault() is {Mine:false,State:RowState.Settled} row)await Explain(row);
        else app.Notice="Under a saved answer, open More and choose How sure.";
        return true;
    }

    private Task Explain(MessageRow answer)
    {
        if(answer.Mine || answer.State!=RowState.Settled || app.Chat.Selected is not {} chat || !app.Chat.Messages.Contains(answer))
            return Task.CompletedTask;
        return Start("sureness",chat.ScopeId,async c=>
        {
            var items=await c.Api.AttributionAsync(c.State,c.Scope,chat.Id,answer.RequestId,c.Stop);
            if(!Live(c) || app.Chat.Selected?.Id!=chat.Id || !app.Chat.Messages.Contains(answer))return;
            Show(c,"How do you know?",items.Length==0?"No verified citation remains for this answer.":
                "Citations from the selected answer. Current facts are rechecked now. An imported passage is a quotation only.",
                items.Select(item=>new PanelItem("["+item.Citation+"] "+Heading(item),Wording(item))));
        });
    }
    private static string Heading(SourceAge item)=>(item.Historical?"Historical · ":"")+item.Label+
        " · effective "+Date(item.Effective)+(item.Confirmed.HasValue?" · confirmed "+Date(item.Confirmed.Value):"");
    private static string Wording(SourceAge item)=>"Source dated "+Date(item.Recorded)+Environment.NewLine+item.Quote;
    private async Task Source(ReviewSession c, Guid id, Guid? stamp=null)
    {
        var age=await c.Api.SourceAgeAsync(c.State,c.Scope,id,c.Stop,stamp);
        var notice=age.CanConfirm?"Still true records today's confirmation. The original source and date stay unchanged.":
            "This fact conflicts with another statement. Review both before making a correction.";
        PanelButton[] actions=age.CanConfirm && stamp==null ? [Button(c,"Still true",()=>Source(c,id,age.Stamp))] : [];
        Show(c,"Source age",notice,[new(Heading(age),Wording(age),actions)]);
    }
}
