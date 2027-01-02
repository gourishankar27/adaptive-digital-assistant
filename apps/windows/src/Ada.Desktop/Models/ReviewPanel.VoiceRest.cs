using Ada.Client;
using Ada.Desktop.Shell;
using System.Security.Cryptography;
using System.Text;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private bool sampling;
    private long serial, applied;

    private static string Proof(string box)
    {
        try
        {
            var bytes=ProtectedData.Unprotect(Convert.FromBase64String(box),
                Encoding.ASCII.GetBytes("ADA Windows resource lease v1"),DataProtectionScope.CurrentUser);
            try
            {
                if(bytes.Length!=32)throw new AdaException(Failure.Invalid);
                return Convert.ToHexStringLower(SHA256.HashData(bytes));
            }
            finally { CryptographicOperations.ZeroMemory(bytes); }
        }
        catch(Exception e) when(e is FormatException or CryptographicException){throw new AdaException(Failure.Invalid);}
    }

    private async Task<SharedVoice> QueryVoice(ReviewSession c,string action,long revision,bool sample=false,int? gpu=null)
    {
        var ticket=++serial;
        var link=await c.Api.VoiceProofAsync(c.State,c.Scope,c.Stop);
        c.Stop.ThrowIfCancellationRequested();
        var state=await c.Api.ResourcesAsync(c.State,c.Scope,link,Proof(link.Box),action,revision,Guid.NewGuid(),c.Stop,sample,gpu);
        if(ticket>applied && !c.Stop.IsCancellationRequested && !app.Locked && app.Api==c.Api &&
            app.Mind.State?.Revision==c.State.Revision && app.Mind.Enabled("step_aside",c.Scope))
        {
            applied=ticket;
            app.Breeze.Rest(state);
        }
        return state;
    }

    internal async Task SampleVoiceAsync()
    {
        if(sampling || app.Fixture!=null || app.Locked || app.Link!=Link.Online || app.Api is not {} api)return;
        if(app.Mind.State is not {ScopeId: Guid sid} state || !app.Mind.Enabled("step_aside",sid))
        {
            if(app.Mind.State!=null)app.Breeze.Rest(null);
            return;
        }
        sampling=true;
        using var expiry=new CancellationTokenSource(TimeSpan.FromSeconds(8));
        try
        {
            var gpu=await Task.Run(GraphicsCounters.BusyDisplay,expiry.Token);
            if(!app.Locked && app.Link==Link.Online && app.Api==api && app.Mind.Enabled("step_aside",sid))
                await QueryVoice(new(api,state,sid,expiry.Token),"check",0,true,gpu);
        }
        catch(Exception error) when(error is not OutOfMemoryException) { /* Hints expire at the host. */ }
        finally { sampling=false; }
    }

    internal Task ReleaseReview(Guid scope)=>Start("step_aside",scope,async c=>
    {
        var v=await QueryVoice(c,"check",0);
        if(!Live(c))return;
        if(v.Manual=="none"){Result(c,"There’s no manual pause to release.");return;}
        Show(c,"Resume background work?","ADA will still wait for enough free memory.",[
            new("This laptop","You can pause again from Laptop.",Button(c,"Release pause",async ()=>
            {
                if(await CurrentGrant(c,"step_aside"))await VoiceRest(c,"release",v.PolicyRevision);
            }))]);
    });
    private Task VoiceRest(ReviewSession c)=>VoiceRest(c,"check",0);
    private async Task VoiceRest(ReviewSession c,string action,long revision)
    {
        var v=await QueryVoice(c,action,revision);
        if(!Live(c))return;
        var until=v.Expires is long end?$"Until {DateTimeOffset.FromUnixTimeMilliseconds(end).LocalDateTime:g} on this PC":
            v.Manual=="none"?"No manual pause here":"Until you release it";
        var buttons=new List<PanelButton>{Button(c,"One hour",()=>VoiceRest(c,"hour",v.PolicyRevision))};
        if(app.Mind.Enabled("time_sense",c.Scope))
            buttons.Add(Button(c,"Next 6 pm",()=>VoiceRest(c,"tonight",v.PolicyRevision)));
        buttons.Add(Button(c,"Until released",()=>VoiceRest(c,"hold",v.PolicyRevision)));
        if(v.Manual!="none")buttons.Add(Button(c,"Release pause",()=>VoiceRest(c,"release",v.PolicyRevision)));
        var detail=v.Reason=="available"?"No resource hold":v.Reason.Replace('_',' ');
        if(v.CooldownSeconds>0)detail+=$" · at least {v.CooldownSeconds}s before recovery";
        if(v.ResidentMib is int mib)detail+=$" · {mib} MiB reserved at startup";
        Show(c,"Shared voice",app.Breeze.Status,[
            new("Breeze · "+v.State+(v.Active?" · speaking":""),detail+". Recovery needs stable free memory and AC power.",
                Button(c,"Check again",()=>VoiceRest(c))),
            new(until,"Pause intensive background work and rest shared speech after the current answer. Your settings stay the same. A pause elsewhere still applies.",buttons.ToArray())
        ]);
    }
}
