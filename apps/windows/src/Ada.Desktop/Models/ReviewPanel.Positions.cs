using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    public Command Viewpoint {get;}
    private Task PositionFor(MessageRow answer)
    {
        if(answer.Mine || answer.State!=RowState.Settled || app.Chat.Selected is not {} chat || !app.Chat.Messages.Contains(answer))
            return Task.CompletedTask;
        return Start("opinions",chat.ScopeId,c=>Consider(c,answer.RequestId,"argument"));
    }
    private async Task Consider(ReviewSession c,Guid evidence,string resolver)
    {
        var page=await c.Api.PositionsAsync(c.State,c.Scope,c.Stop,evidence,resolver:resolver);
        if(!Live(c))return;
        var d=page.Draft!;
        var ask=Button(c,"Consider this evidence",async()=>
        {
            var changed=await c.Api.PositionsAsync(c.State,c.Scope,c.Stop,action:"consider",target:d.Id,stamp:d.Stamp,resolver:resolver);
            if(Live(c))await Positions(c,changed);
        });
        Show(c,"Your view",d.Duplicate?"This origin has already been considered or withdrawn.":
            "Review the argument. My interpretation stays separate from your memories and preferences.",
            [new(d.Category+" · "+d.Claim,d.Basis,d.Duplicate?[]:[ask])]);
    }
    private const string ArgumentGuide="My views can change as I learn. Open an answer’s More menu to ask for my view. You can also withdraw a reason here.";
    private static string Stance(string value)=>value switch
    {
        "supports"=>"I lean toward this", "challenges"=>"I have doubts", _=>"I’m still unsure"
    };
    private async Task Positions(ReviewSession c,PositionsPage? result=null)
    {
        var page=result??await c.Api.PositionsAsync(c.State,c.Scope,c.Stop);
        var items=new List<PanelItem>();
        foreach(var v in page.Items)
        {
            var counter=v.Changes.FirstOrDefault(x=>x.Id==v.Counter);
            var heading=v.Category=="taste"?"My taste":"My interpretation";
            items.Add(new(heading+" · "+Stance(v.Position),v.Claim+"\n"+
                (counter==null?"No opposing observation yet.":"Strongest counterexample · "+counter.Basis),
                Button(c,"I see it differently",()=>
                {
                    Show(c,"What would change my view?","I can still help with your choice. Offer a different observation for the same claim.",
                        [new(v.Claim,v.Changes.Last().Test+"\n"+ArgumentGuide,Button(c,"Back to positions",()=>Positions(c)))]);
                    return Task.CompletedTask;
                }),
                Button(c,"View history",()=>Evolution(c,v)),
                Button(c,"Drop this view",()=>RemoveView(c,v,null))));
        }
        Show(c,"Positions",items.Count==0?ArgumentGuide:"These interpretations can change. Each distinct argument counts at most once.",items);
    }
    private Task Evolution(ReviewSession c,PositionItem v)
    {
        var items=v.Changes.Select(x=>new PanelItem(Date(x.At)+" · "+Stance(x.Position),
            x.Basis+" · "+Date(x.Dated)+"\n"+x.Limitation+"\nPossible check · "+x.Test,
            Button(c,"Withdraw reason",()=>RemoveView(c,v,x)))).ToList();
        items.Add(new("Review complete","",Button(c,"Back to positions",()=>Positions(c))));
        Show(c,"Position history",v.Claim,items);
        return Task.CompletedTask;
    }
    private Task RemoveView(ReviewSession c,PositionItem v,ViewStep? step)
    {
        var action=step==null?"drop":"withdraw";
        Show(c,"Confirm removal",step==null?"Remove this interpretation and all its revisions. The original sources remain.":
            "Remove only this argument and recalculate the view. The original source remains.",
            [new(v.Claim,step?.Basis??v.Changes.Length+" revision(s)",
            Button(c,"Confirm removal",async()=>
            {
                var changed=await c.Api.PositionsAsync(c.State,c.Scope,c.Stop,action:action,target:step?.Id??v.Id,stamp:v.Stamp);
                if(Live(c))await Positions(c,changed);
            }),Button(c,"Cancel",()=>Positions(c)))]);
        return Task.CompletedTask;
    }
}
