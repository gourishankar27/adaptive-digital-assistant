using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task FollowBoard(ReviewSession c)
    {
        var api=c.Api;
        var m=await api.ModeAsync(c.Scope,c.Stop);
        var list=await api.FollowPageAsync(c.Scope,c.Stop);
        if(!Live(c))return;

        async Task Change(string action,FollowItem? row=null,WorkItem? work=null,bool? enable=null)
        {
            await api.FollowAsync(c.State,m,action,c.Stop,row?.Id??work?.Id,stamp:row?.Stamp,workRevision:work?.Revision,enabled:enable);
            if(!Live(c))return;
            app.Follow.Clear(true);
            await FollowBoard(c);
        }
        async Task Configure(bool enabled,bool speech)
        {
            var zone=m.Revision==0?(await api.ClockAsync(c.Scope,c.Stop)).Zone??m.Zone:m.Zone;
            string Hour(int n)=>$"{n/60:00}:{n%60:00}";
            Show(c,"Confirm shared outreach","This changes outreach across devices, including existing topics. It does not enroll another space.",[
                new($"Mode · {m.Selected} · {zone} · quiet {Hour(m.QuietStart)} to {Hour(m.QuietEnd)}",
                    $"Outreach and notifications {(enabled?"on":"off")} · paused {(!enabled?"yes":"no")} · home speech {(speech?"on":"off")}",
                    Button(c,"Confirm shared settings",async()=>
                    {
                        await api.OutreachAsync(m,enabled,speech,zone,c.Stop);
                        if(Live(c))await FollowBoard(c);
                    }),Button(c,"Go back",()=>FollowBoard(c)))]);
        }
        bool on=m.Enabled && !m.Paused && m.Notices;
        var rows=new List<PanelItem>{
            new(list.Stopped?"Invitations stopped":"Invitation timing",list.Hold>DateTimeOffset.UtcNow.AddYears(1).ToUnixTimeMilliseconds()?"Waiting until you end this hold.":list.Hold>0?"Hold recorded until "+Date(list.Hold):
                "At most one every two hours. Later waits three hours. Ignoring an invitation has no effect on what ADA learns.",
                Button(c,list.Stopped?"Resume invitations":"Stop invitations",()=>Change(list.Stopped?"resume":"stop"))),
            new("Shared outreach · "+m.Effective,(on?"Enabled":"Off or paused")+" · choose Home or Work in the mode selector. Public stays quiet.",
                Button(c,on?"Review disabling outreach":"Review enabling outreach",()=>Configure(!on,on?false:m.Speech)))
        };
        if(list.Hold>DateTimeOffset.UtcNow.ToUnixTimeMilliseconds())
            rows.Add(new("You asked for space","Clear the optional hold only.",Button(c,"End this hold",()=>Change("release"))));
        if(!app.Preferences.Notify)
            rows.Add(new("Desktop notifications are off","Turn on notifications in Settings to allow a quiet invitation."));
        if(on)
        {
            rows.Add(new("Speak up at home",list.Speak?"Only the neutral invitation. Confirm a private audio route each session.":"Off for invitations.",
                Button(c,list.Speak?"Keep invitations silent":"Allow a spoken invitation",()=>Change("speech",enable:!list.Speak))));
            if(list.Speak && !m.Speech)rows.Add(new("Home speech is off","Review the shared switch first.",
                Button(c,"Review home speech",()=>Configure(true,true))));
            if(list.Speak && m.Speech && m.Effective=="home")
                rows.Add(new("Private output",app.Follow.OwnSpace?"Clears when this window loses focus.":"Only confirm when alone and on a private audio route.",
                    Button(c,app.Follow.OwnSpace?"Clear private route":"I am alone on private audio",()=>
                    {
                        app.Follow.OwnSpace=!app.Follow.OwnSpace;
                        return FollowBoard(c);
                    })));
        }
        rows.Add(new("Dated plans","A question is optional and does not complete a plan.",
            Button(c,"Choose a dated plan",async()=>
            {
                var work=await api.WorkAsync(c.Scope,c.Stop);
                var plans=work.Where(w=>w.Fields.Status=="planned" && w.DueAt>DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()).ToList();
                Show(c,"Dated plans",plans.Count==0?"No upcoming plans in this space.":"Invite me after the due time for this version only.",
                    plans.Select(w=>new PanelItem(w.Fields.Description,Date(w.DueAt!.Value),Button(c,"Ask me afterward",()=>Change("plan",work:w)))));
            })));
        foreach(var x in list.Items)
        {
            string timing=x.Rest>DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()?"Resting until "+Date(x.Rest):$"timing weight {x.Weight:0.##}";
            rows.Add(new(x.Category+" · "+x.Status,Date(x.Earliest)+" · "+timing,
                x.Status is "waiting" or "invited" or "open"?[Button(c,"Retire invitation",()=>Change("retire",x))]:[]));
        }
        rows.AddRange(list.Decisions.Select(d=>new PanelItem(d.Category+" · "+d.Action.Replace('_',' '),Date(d.At)+" · "+d.Status)));
        Show(c,"Follow-ups","I ask whether you have time before showing a topic. Try “Ask me about my interview tomorrow at 3 pm.” Includes the last 20 decisions.",rows);
        Watch(c,async()=>
        {
            var now=await api.FollowPageAsync(c.Scope,c.Stop);
            return now.Items.SequenceEqual(list.Items) && now.Decisions.SequenceEqual(list.Decisions)
                && now.Stopped==list.Stopped && now.Speak==list.Speak && now.Hold==list.Hold && m==(await api.ModeAsync(c.Scope,c.Stop));
        });
    }
}
