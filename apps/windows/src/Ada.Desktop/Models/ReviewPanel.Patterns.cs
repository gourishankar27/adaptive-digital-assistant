using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Patterns(ReviewSession c)
    {
        var reply=await c.Api.PatternsAsync(c.State,c.Scope,c.Stop);
        if(!Live(c))return;
        string space=app.Today.Target?.Name??"selected space";
        if(reply.Item is not {} offer)
        {
            Show(c,"Possible routines",space+" · Nothing to suggest today. Only distinct days with approved evidence count.",[]);
            return;
        }
        async Task Decide(string action)
        {
            await c.Api.PatternsAsync(c.State,c.Scope,c.Stop,action,offer);
            if(!Live(c))return;
            if(action!="yes")
            {
                Clear();
                app.Notice=action switch{"later"=>"Deferred for a week.","no"=>"I won't suggest this topic again.","keep"=>"The suggestion stays on file.",_=>"Suggestion shelved. Existing goals are unchanged."};
                return;
            }
            if(offer.Kind=="routine")
            {
                if(!app.Mind.Enabled("scheduling",c.Scope)){app.Notice="Allow reminder review in Mind first.";return;}
                await app.Schedules.DraftAsync(c.Scope,offer.Text,()=>Live(c));
                if(Live(c) && app.Schedules.IsOpen)Clear();
                return;
            }
            var preview=await c.Api.PreviewGoalAsync(c.State,c.Scope,offer,c.Stop);
            Show(c,"Create this goal?",space+" · Planned, with no deadline or reminder.",[
                new(offer.Text,"Saved only when you confirm.",Button(c,"Back",()=>Patterns(c)),Button(c,"Confirm goal",async()=>
                {
                    await c.Api.ConfirmGoalAsync(c.State,c.Scope,offer,preview,c.Stop);
                    if(!Live(c))return;
                    Clear();
                    app.Notice="Goal saved in "+space+".";
                    await app.Today.LoadAsync();
                }))]);
        }
        string days=offer.Observed>0?$"{offer.Days} of {offer.Observed} observed days":$"{offer.Days} days";
        string title=offer.Shelve?"Shelve this suggestion?":offer.Kind=="goal"?"Make this a goal?":"Would a reminder help?";
        Show(c,"Possible routines",space+" · "+title,[
            new(offer.Text,days+" · "+offer.Details,offer.Shelve?
                [Button(c,"Shelve suggestion",()=>Decide("shelve")),Button(c,"Keep for now",()=>Decide("keep"))]:
                [Button(c,"Yes, review",()=>Decide("yes")),Button(c,"Not now",()=>Decide("later")),Button(c,"No, don't suggest again",()=>Decide("no"))])]);
    }
}
