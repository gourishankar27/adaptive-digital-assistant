using Ada.Desktop.Shell;
using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Models;

internal sealed record WeatherChoice(Town Town,bool Imperial,int Threshold,Forecast? Cached);

public sealed class WeatherModel:Observable
{
    private readonly AppModel app;
    private WeatherChoice? saved;
    private Guid? scope;
    private string text="",report="",setup="";
    private Town? selected;
    private bool american,busy;
    private int threshold=50;
    private CancellationTokenSource? request;
    internal IWeather? Provider {get;set;}
    internal Func<DateTimeOffset> Now {get;set;}=()=>DateTimeOffset.UtcNow;
    public bool Enabled=>scope is Guid sid && app.Mind.Enabled("weather",sid);
    public bool HasTown=>Enabled && saved!=null;
    public bool Busy {get=>busy;private set=>Set(ref busy,value);}
    public string TownText
    {
        get=>text;
        set {if(Set(ref text,value)) {End();Places=[];Selected=null;Raise(nameof(Places));}}
    }
    public Town[] Places {get;private set;}=[];
    public Town? Selected {get=>selected;set=>Set(ref selected,value);}
    public string Report {get=>report;private set=>Set(ref report,value);}
    public string Setup {get=>setup;private set=>Set(ref setup,value);}
    public bool Fahrenheit {get=>american;set=>Set(ref american,value);}
    public int[] Thresholds=>[20,30,40,50,60,70,80];
    public int Threshold {get=>threshold;set{if(Thresholds.Contains(value))Set(ref threshold,value);}}
    public Command Search {get;}
    public Command Use {get;}
    public Command Refresh {get;}
    public Command Forget {get;}

    internal WeatherModel(AppModel app)
    {
        this.app=app;
        if(app.Fixture==null && !app.Temporary)Provider=new OpenMeteo();
        app.Actions.Register("weather",Read,async (sid,cmd)=>
        {
            if(sid!=scope)return;
            if(saved==null){app.Page=Page.Settings;app.Notice="Choose your town in Weather.";return;}
            app.Page=Page.Today;
            await Fetch(cmd.Action);
        });
        Search=new Command(Find,()=>Enabled && !Busy && OpenMeteo.ValidTown(TownText.Trim()));
        Use=new Command(Choose,()=>Enabled && !Busy && selected!=null && Places.Contains(selected));
        Refresh=new Command(()=>Fetch("today"),()=>HasTown && !Busy);
        Forget=new Command(Erase,()=>Enabled);
    }

    internal static LocalIntent? Read(string body)
    {
        var match=Regex.Match(body.ToLowerInvariant(),
            @"^(?:what(?:'s| is) the weather(?: like)?|weather|show (?:the )?forecast|will it rain|do i need (?:a jacket|an umbrella)|should i (?:bring an umbrella|wear a jacket))(?: (?:on )?(today|tomorrow|monday|tuesday|wednesday|thursday|friday|saturday|sunday))?$");
        return match.Success?new("weather",match.Groups[1].Success?match.Groups[1].Value:"today"):null;
    }

    internal void Source()
    {
        if(!Enabled || app.Fixture!=null || app.Temporary)return;
        try {System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo("https://open-meteo.com/"){UseShellExecute=true});}
        catch(Exception e) when(e is not OutOfMemoryException){app.Notice="See https://open-meteo.com/ for the source.";}
    }
    internal void Options()
    {
        var state=app.Mind.State;
        if(state?.ScopeId is not Guid sid || !app.Mind.Enabled("weather",sid))
        {
            if(app.Link==Link.Online && !app.Locked && state?.ScopeId is Guid old &&
                state.Features.Any(f=>f.Feature=="weather" && !f.Enabled))
            {
                try {app.Store<WeatherChoice>("weather",old).Clear();}
                catch(Exception e) when(e is not OutOfMemoryException){app.Notice="Could not clear weather settings. Retry Forget town.";}
            }
            Clear();return;
        }
        if(scope==sid)return;
        Clear();
        scope=sid;
        try
        {
            saved=app.Store<WeatherChoice>("weather",sid).Load();
            if(saved is {} local)
            {
                Places=[local.Town];Selected=local.Town;
                Fahrenheit=local.Imperial;Threshold=local.Threshold;
                Setup="Saved · "+local.Town.Label;
                Cached("today");
            }
            else Report="Choose a town in Settings to see weather.";
        }
        catch(Exception e) when(e is not OutOfMemoryException){saved=null;Setup="Unreadable weather settings. Forget the town and choose again.";}
        Notify();
    }

    private void Cached(string when)
    {
        if(saved is not {} choice)return;
        var now=Now();
        Report=choice.Cached is {} prior?prior.Report(now,when,choice.Threshold,!prior.Fresh(choice.Town,choice.Imperial,now)):
            choice.Town.Label+" · request a forecast to see weather.";
    }
    internal void Today(){if(HasTown && !busy){lastDay="today";Cached("today");}}
    internal void CheckAge()
    {
        if(!busy && app.Page==Page.Today && saved is {Cached: {} prior} local && !prior.Fresh(local.Town,local.Imperial,Now()))
            Cached(lastDay);
    }

    private void End()
    {
        var old=request;
        request=null;
        old?.Cancel();
        Busy=false;
    }

    private async Task WithAccess(Func<CancellationToken,Task> run)
    {
        if(!Enabled || scope is not Guid sid || app.Api is not {} api || Busy || Provider==null)return;
        using var live=request=new();
        Busy=true;
        try
        {
            var grants=await api.FeaturesAsync(sid,live.Token);
            if(!Enabled || live!=request || api!=app.Api || grants.Revision!=app.Mind.State?.Revision ||
                !grants.Features.Any(x=>x.Feature=="weather" && x.Effective))return;
            await run(live.Token);
        }
        catch(Exception ex) when(ex is not OutOfMemoryException)
        {
            if(live==request && Enabled)
            {
                if(ex is AdaException{Failure:Failure.SignedOut} expired){app.Failed(expired);return;}
                Setup="No new data. Check the town or wait before retrying.";
                if(saved?.Cached is {} prior)Report=prior.Report(Now(),lastDay,saved.Threshold,true);
                else Report="Weather unavailable. Try later.";
            }
        }
        finally {if(request==live){request=null;Busy=false;}}
    }
    private string lastDay="today";
    private Task Find()=>WithAccess(async stop=>
    {
        var name=TownText.Trim();
        Places=[];Selected=null;Notify();
        Setup="Looking up the town…";
        var results=await Provider!.Towns(name,stop);
        stop.ThrowIfCancellationRequested();
        Places=results;
        Setup=Places.Length==0?"No match. Try another town.":"Select the right region, then confirm.";
        Notify();
    });

    private Task Choose()=>WithAccess(stop=>
    {
        if(Selected==null || !Places.Contains(Selected))return Task.CompletedTask;
        var choice=new WeatherChoice(Selected,Fahrenheit,Threshold,null);
        Save(choice);
        Setup="Saved · "+choice.Town.Label;
        Cached("today");
        return Task.CompletedTask;
    });

    private Task Fetch(string day)=>WithAccess(async stop=>
    {
        if(saved is not {} current)return;
        lastDay=day;
        if(current.Cached?.Fresh(current.Town,current.Imperial,Now())==true){Cached(day);return;}
        Report="Checking the forecast…";
        var next=await Provider!.Days(current.Town,current.Imperial,Now(),stop);
        stop.ThrowIfCancellationRequested();
        if(saved!=current || scope==null || !Enabled)return;
        Save(current with{Cached=next});
        Cached(day);
    });

    private void Save(WeatherChoice choice)
    {
        app.Store<WeatherChoice>("weather",scope!.Value).Save(choice);
        saved=choice;
        Notify();
    }

    private void Erase()
    {
        if(scope is not Guid sid)return;
        Clear();
        scope=sid;
        try
        {
            app.Store<WeatherChoice>("weather",sid).Clear();
            Setup="This town and forecast have been cleared.";
        }
        catch(Exception e) when(e is not OutOfMemoryException){Setup="Could not clear the town. Retry Forget town.";}
        Notify();
    }

    private void Notify()
    {
        Raise(nameof(Enabled));Raise(nameof(Places));Raise(nameof(HasTown));
    }

    internal void Clear()
    {
        End();
        scope=null;saved=null;
        Places=[];Selected=null;TownText="";
        Setup=Report="";
        lastDay="today";
        Threshold=50;Fahrenheit=false;
        Notify();
    }
}
