using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    public Command Rate {get;}
    private Task RateAnswer(MessageRow answer)
    {
        if(answer.Mine || answer.State!=RowState.Settled || app.Chat.Selected is not {} chat || !app.Chat.Messages.Contains(answer))
            return Task.CompletedTask;
        return Start("style",chat.ScopeId,async c=>
        {
            var page=await c.Api.MethodsAsync(c.State,c.Scope,c.Stop,answer.RequestId);
            if(!Live(c) || app.Chat.Selected?.Id!=chat.Id || !app.Chat.Messages.Contains(answer))return;
            var vote=page.Feedback!;
            PanelButton Vote(string signal,string label)=>Button(c,label,()=>MethodAction(c,vote,"vote",signal));
            var buttons=new List<PanelButton>{Vote("helped","Helpful"),Vote("unhelpful","Didn't help"),
                Vote("bad_timing","Bad timing"), Vote("wrong","Factual issue")};
            if(vote.Progress)buttons.Add(Vote("progress","I completed the matching task"));
            if(vote.Signal is not ("none" or "withdrawn"))buttons.Add(Vote("withdrawn","Withdraw feedback"));
            Show(c,"How did this help?","Choose one outcome. A timing issue pauses the method for one day. Report factual errors separately to correct a memory.",
                [new(vote.Setting+" · "+vote.Signal,page.Items.FirstOrDefault(x=>x.Id==vote.Trial)?.Method??"No teaching experiment was applied.",buttons.ToArray())]);
        });
    }

    private async Task MethodAction(ReviewSession c,MethodEntry entry,string action,string? signal=null)
    {
        var result=await c.Api.MethodsAsync(c.State,c.Scope,c.Stop,target:entry,action:action,signal:signal);
        if(Live(c))await Methods(c,result);
    }

    private async Task Methods(ReviewSession c,MethodPage? result=null)
    {
        var page=result??await c.Api.MethodsAsync(c.State,c.Scope,c.Stop);
        var lines=new List<PanelItem>();
        foreach(var entry in page.Suggestions)
            lines.Add(new("A different way to "+entry.Setting,"Suggested by "+entry.Origin+". Try a new approach in chats with the optional prompt.",
                Button(c,"Try a method",()=>MethodAction(c,entry,"propose"))));
        foreach(var item in page.Items.Reverse())
        {
            var buttons=new List<PanelButton>();
            void Add(string text,string action)=>buttons.Add(Button(c,text,()=>MethodAction(c,item,action)));
            if(item.Recommend && item.State=="review")Add("Keep this habit","keep");
            if(item.State!="superseded" && item.Decision is not ("discard" or "revise" or "stop"))
            {
                Add("Try something else","revise");
                Add("Discard","discard");
                Add("Stop this","stop");
            }
            if(item.CanUndo)Add("Undo decision","undo");
            var log=string.Join(" · ",item.History.Select(x=>x.Split(' ',2)).Where(x=>x.Length==2 && long.TryParse(x[0],out _))
                .Select(x=>Date(long.Parse(x[0]))+" "+x[1]));
            lines.Add(new(item.State+" · "+item.Setting+" · "+item.Method,
                item.Expectation+"\n"+item.Reason+"\nReview by "+Date(item.Review)+" · from "+item.Cue+(log.Length==0?"":"\n"+log),buttons.ToArray()));
        }
        foreach(var v in page.Votes)
            lines.Add(new(v.Date+" · "+v.Setting+" · "+v.Signal,
                page.Items.FirstOrDefault(x=>x.Id==v.Trial)?.Method??"No method applied.",
                Button(c,"Withdraw feedback",()=>MethodAction(c,v,"vote","withdrawn"))));
        Show(c,"What I am trying","Rate a typed explanation, debugging or planning reply in Chat. I review at six outcomes or 30 days. A habit needs support on three tasks across three days.",lines);
    }
}
