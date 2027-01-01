using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task NewCard(ReviewSession c,Import file,Passage p)
    {
        if(await Permission(c,"study",cc=>NewCard(cc,file,p)) is not {} a)return;
        if(p.ScopeId!=c.Scope || p.SourceVersionId!=file.SourceVersionId || p.QuoteHash.Length!=64)
            throw new AdaException(Failure.Changed);
        string topic=file.Filename.Length<=60?file.Filename:"Document practice";
        void Review(string title,string? question,string answer)
        {
            if(answer.Length is <1 or >80 || p.Quote.IndexOf(answer,StringComparison.Ordinal)<0 ||
                p.Quote.LastIndexOf(answer,StringComparison.Ordinal)!=p.Quote.IndexOf(answer,StringComparison.Ordinal))
            {app.Notice="Choose a single exact occurrence of up to 80 characters.";return;}
            Show(c,"Review card",$"{title} · v{file.Version} · {Locator(p)} · personal practice for 28 days · {CalendarZone} · no unsolicited quizzes",[
                new(question??p.Quote.Replace(answer,"[…]",StringComparison.Ordinal),"Answer · "+answer),
                new("Check against the source",p.Quote,Button(c,"Save my card",async ()=>
                {
                    var card=await Desk(c).CreateCard(a,p,title,question,answer,CalendarZone);
                    await Practice(c,a,card,"open");
                }),Button(c,"Edit card",()=>NewCard(c,file,p)))]);
        }
        List<PanelButton> actions=[Button(c,"Review card",()=>{Review(topic,null,Input.Trim());return Task.CompletedTask;})];
        if(c.Api.Session.Capabilities.StudyQuestions=="ada-study-writer-v1")
            actions.Add(Button(c,"Suggest questions",async ()=>
            {
                var ideas=await Desk(c).Suggest(a,p);
                Show(c,"Question drafts","Check every proposed answer against the passage before saving.",
                    ideas.Items.Select(x=>new PanelItem(x.Question,x.Answer,Button(c,"Check this draft",()=>
                    {Review(x.Topic,x.Question,x.Answer);return Task.CompletedTask;})))
                    .Append(new("Passage",p.Quote,Button(c,"Write my own",()=>NewCard(c,file,p)))));
            }));
        Show(c,"Make a card","Choose an exact short answer. The question hides it from view.",
            [new(topic,p.Quote,actions.ToArray())],"Answer to hide");
    }

    private async Task Cards(ReviewSession c,string message="")
    {
        if(await Permission(c,"study",cc=>Cards(cc)) is not {} a)return;
        var rows=await Desk(c).Cards();
        Watch(c,async ()=>await Desk(c).Access("study")==a && (await Desk(c).Cards()).Items.SequenceEqual(rows.Items));
        var items=new List<PanelItem>();
        foreach(var card in rows.Items)
        {
            var actions=new List<PanelButton>();
            if(card.Active)actions.Add(Button(c,"Practice",()=>Practice(c,a,card,"open")));
            actions.Add(Button(c,"Remove card",()=>
            {
                Show(c,"Remove this card?",card.Topic,[new("Erase personal practice history for this card","The original file stays in Documents.",
                    Button(c,"Confirm card removal",()=>Practice(c,a,card,"erase")))]);
                return Task.CompletedTask;
            }));
            items.Add(new(card.Topic,card.Active?$"Due {Date(card.DueAt)} · level {card.Difficulty} · {card.Outcome}":
                "Inactive. The source may be withdrawn, replaced, retired or expired.",actions.ToArray()));
        }
        var controls=new List<PanelButton>{DisableConsent(c,a)};
        if(c.Api.Session.Capabilities.DebateProtocol=="ada-debate-v1" && app.Chat.Selected is {} chat && chat.ScopeId==c.Scope)
            controls.Add(Button(c,"Review debate quotes",()=>StudyQuotes(c,chat.Id)));
        items.Add(new("Personal grades","Choose Study this passage in Documents to add a card. ADA studies separately.",controls.ToArray()));
        Show(c,"My study cards",message+" "+rows.Items.Length+" cards · "+a.Warning,items);
    }
    private async Task StudyQuotes(ReviewSession c,Guid id)
    {
        if(app.Chat.Selected?.Id!=id || app.Chat.ScopeId!=c.Scope)throw new AdaException(Failure.Changed);
        var quotes=await Desk(c).Evidence(id,CalendarZone);
        Show(c,"Debate evidence","Typed statements in the selected chat. Withdrawing excludes the entire source version from debate and leaves your chat intact.",
            quotes.Items.Select(x=>new PanelItem(x.Date,x.Quote,Button(c,"Review withdrawal",()=>
            {
                Show(c,"Withdraw from debate?",x.Date,[new("Statement",x.Quote,Button(c,"Confirm withdrawal",async ()=>
                {
                    if(app.Chat.Selected?.Id!=id)throw new AdaException(Failure.Changed);
                    await Desk(c).Withdraw(id,x.VersionId);
                    await StudyQuotes(c,id);
                }))]);
                return Task.CompletedTask;
            }))));
    }
    private async Task Practice(ReviewSession c,SourceConsent a,PracticeCard card,string action)
    {
        if(action=="check" && string.IsNullOrWhiteSpace(Input)){app.Notice="Enter your answer first.";return;}
        PracticeResult result;
        try {result=await Desk(c).Practice(a,card,action,action=="check"?Input:null);}
        catch(AdaException e)when(e.Status==409)
        {
            await Cards(c,"This card changed. Refreshed without applying another grade.");
            return;
        }
        if(action is not ("open" or "check" or "source" or "hint"))
        {
            await Cards(c,action=="erase"?"Card removed.":"Recorded "+action+". "+result.Clue);
            return;
        }
        if(result.Card is not {Active:true} current || current.RecordId!=card.RecordId || current.Revision!=card.Revision)
            throw new AdaException(Failure.Changed);
        Watch(c,async ()=>await Desk(c).Access("study")==a && (await Desk(c).Cards()).Items.Contains(current));
        PanelButton Act(string label,string op)=>Button(c,label,()=>Practice(c,a,current,op));
        var rows=new List<PanelItem>{new(current.Question??current.Topic,
            result.Clue??(result.Check+" "+result.Rubric).Trim(),Act("Check answer","check"),Act("Hint","hint"),Act("See source","source"))};
        if(result.Citation is {} quote)rows.Add(new($"Version {quote.Version} · characters {quote.Start}–{quote.End} · {quote.VersionId}",quote.Quote));
        rows.Add(new("Your assessment","Use Tab, then Space or Enter to record a grade.",
            Act("Correct","correct"),Act("With help","helped"),Act("Try again","retry"),Act("Incorrect key","wrong_key"),
            Act("Skip","skip"),Act("Not today","today"),Button(c,"Back without grading",()=>Cards(c))));
        Show(c,"Personal practice",current.Topic+" · level "+current.Difficulty,rows,"Your answer",action=="open"?"":Input);
    }
}
