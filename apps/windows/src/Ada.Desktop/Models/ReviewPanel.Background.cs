namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task WorkStatus(ReviewSession c)
    {
        var data=await c.Api.BackgroundAsync(c.State,c.Scope,c.Stop);
        var when=data.NextWindow is long ms && ms>0 && ms<253402300799999L ?
            $"Window opens {DateTimeOffset.FromUnixTimeMilliseconds(ms).LocalDateTime:g} in laptop time." :
            "Choose your time zone in Mind.";
        var fresh=data.ObservationAgeMs is long age?$"Reading from {age/1000} seconds ago.":"No recent resource reading.";
        var text=data.Reason switch
        {
            "working"=>$"Running {data.Kind} · up to {data.LeaseMs/1000}s left in this unit",
            "foreground"=>"Waiting for 20 quiet minutes",
            "scheduler_off"=>"The server scheduler or worker is off",
            "outside_window"=>"Waiting for quiet hours",
            "zone_required"=>"Your time zone is missing",
            "battery"=>"Waiting for AC power",
            "paused"=>"Background work paused across spaces",
            "choices_paused"=>"Optional choices paused",
            "ready"=>"Ready for the next eligible job",
            "observation_stale"=>"Waiting for a fresh resource reading",
            _=>"On hold · "+data.Reason.Replace('_',' ')
        };
        Show(c,"Background work",text,
           [new("1 am to 6 am in your selected zone",when+" "+fresh,
             Button(c,"Update status",()=>WorkStatus(c))),
            new("Last check",data.Last?.Replace('_',' ')??"No result in this session."),
            new("Across all spaces","Pausing keeps direct requests, existing reminders and backup checks available.",
             Button(c,data.Paused?"Resume overnight work":"Pause overnight work",async ()=>
             {
                 await c.Api.PauseAsync(data,c.Stop);
                 if(!Live(c))return;
                 Clear();
                 await app.Mind.LoadAsync();
                 if(!app.Locked && app.Page==Page.Today && app.Mind.Enabled("background",c.Scope))
                     await Start("background",c.Scope,WorkStatus);
             }))]);
    }
}
