using Ada.Client;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    internal Func<IProcesses>? TestProcesses { get; set; }

    private async Task Processes(ReviewSession c)
    {
        if(app.Page!=Page.Laptop)return;
        IProcesses os=app.Fixture==null?new WindowsProcesses():
            TestProcesses?.Invoke()??throw new AdaException(Failure.Hidden);
        c.Stop.Register(os.Dispose);
        var flow=new FreeMemory(os,app.Fixture==null?null:_=>Task.CompletedTask);
        var selected=new HashSet<WindowIdentity>();
        var touched=new HashSet<WindowIdentity>();
        var captions=new Dictionary<WindowIdentity,string>();
        static string Size(long bytes)=>$"{bytes/1048576.0:0.0} MiB";
        bool Pinned(string name)=>app.Preferences.ProtectedApps?.Contains(name,StringComparer.OrdinalIgnoreCase)==true;
        async Task<bool> Current()
        {
            if(!Live(c))return false;
            var fresh=await c.Api.FeaturesAsync(c.Scope,c.Stop);
            if(!Live(c))return false;
            if(fresh.Revision!=c.State.Revision || fresh.Epoch!=c.State.Epoch ||
                !fresh.Features.Any(x=>x.Feature=="free_memory" && x.Effective))
            {
                Clear();
                return false;
            }
            return true;
        }
        async Task Guard(Func<Task> act)
        {
            try {await act();}
            catch(Exception ex) when(ex is System.ComponentModel.Win32Exception or InvalidOperationException
                or System.Runtime.InteropServices.ExternalException or UnauthorizedAccessException or NotSupportedException)
            {
                Show(c,"Check windows again","An app, session or reading changed. Check open windows before retrying.",
                    [new("No automatic retry","Resolve any prompts in the app.",Button(c,"Read again",Load))]);
            }
        }
        Task Load()=>Guard(async ()=>
        {
            if(!await Current())return;
            var snapshot=await Task.Run(os.Read,c.Stop);
            if(!Live(c))return;
            if(!snapshot.Unlocked || snapshot.FreeBytes<0)throw new InvalidOperationException();
            var apps=FreeMemory.Ordinary(snapshot).ToArray();
            var eligible=FreeMemory.Eligible(snapshot).Where(x=>!Pinned(x.Name)).ToArray();
            selected.IntersectWith(eligible.Select(x=>x.Id));
            foreach(var target in eligible)
            {
                if(selected.Count>=10)break;
                if(!touched.Contains(target.Id) && FreeMemory.Recommend(target,true))selected.Add(target.Id);
            }
            captions.Clear();
            foreach(var group in apps.GroupBy(x=>x.Name))
            {
                int number=0;
                foreach(var x in group)captions[x.Id]=group.Count()>1?$"{x.Name} · window {++number}":x.Name;
            }
            var actions=new List<PanelButton>{Button(c,"Measure again",Load)};
            if(selected.Count>0)actions.Add(Button(c,"Free up",Review));
            var items=new List<PanelItem>{
                new($"{Size(snapshot.FreeBytes)} free · {selected.Count} selected",
                    "Large apps left idle for 15 minutes are selected for review. Nothing closes until you confirm.",actions.ToArray())};
            foreach(var target in apps)
            {
                var id=target.Id;
                var pinned=Pinned(target.Name);
                var tools=new List<PanelButton>();
                if(!pinned && eligible.Any(x=>x.Id==id))
                {
                    tools.Add(Button(c,selected.Contains(id)?"Unselect":"Select",async ()=>
                    {
                        touched.Add(id);
                        if(!selected.Remove(id) && selected.Count<10)selected.Add(id);
                        await Load();
                    }));
                }
                tools.Add(Button(c,pinned?"Unpin":"Protect here",async ()=>
                {
                    if(!await Current())return;
                    app.Update(p=>p with {ProtectedApps=pinned?
                        (p.ProtectedApps??[]).Where(n=>!string.Equals(n,target.Name,StringComparison.OrdinalIgnoreCase)).ToArray():
                        [..p.ProtectedApps??[],target.Name]});
                    selected.Remove(id);
                    touched.Add(id);
                    await Load();
                }));
                string gpu=target.GraphicsBytes.HasValue?Size(target.GraphicsBytes.Value):"unavailable";
                var note=pinned?"Protected on this laptop":target.Foreground?"In use":target.Playing==true?"Playback is active":
                    FreeMemory.Recommend(target,true)?
                    "Suggested · idle for 15 minutes":target.Playing==null?"Audio unknown · check playback first":
                    "Save any work first";
                items.Add(new(captions[id],$"{Size(target.PrivateBytes)} for this app · Graphics {gpu} · {note}",tools.ToArray()));
            }
            if(apps.Length==0)items.Add(new("No eligible window","Audio, multiple windows, active dialogs or missing measurements can keep an app out of this list."));
            Show(c,"Laptop memory","App details stay on this laptop. Windows of the same app may share memory.",items);
        });
        Task Review()=>Guard(async ()=>
        {
            if(!await Current())return;
            var targets=selected.ToArray();
            var plan=await Task.Run(()=>flow.Preview(targets),c.Stop);
            var details=string.Join(Environment.NewLine,plan.Targets.Select(id=>captions[id]));
            Show(c,"Review windows",plan.Browser?"Browser tabs or forms may close. Save unsaved work first.":"Save your work. A close request may open a save dialog.",
                [new("Only these windows",details,
                 Button(c,"Keep open",Load),
                 Button(c,"Confirm close",()=>Guard(async ()=>
                 {
                     Show(c,"Checking windows…","ADA stops if the apps changed or a prompt appears.",[]);
                     var change=await flow.ConfirmAsync(plan,Current,c.Stop);
                     var measured=change.Delta is long delta?$"Free memory change {delta/1048576.0:+0.0;-0.0;0.0} MiB":"Memory change unavailable";
                     selected.Clear();
                     Show(c,"Window check",measured,
                        [new(change.Closed == 1 ? "1 window closed" : $"{change.Closed} windows closed",change.Status switch
                        {
                            CloseResult.Closed=>"Measured again after five seconds. Other apps may affect the result.",
                            CloseResult.Dialog=>"Handle the dialog in the app. Other requests stopped.",
                            CloseResult.Timeout=>"No confirmed response after ten seconds. Check the window before trying again.",
                            _=>"The selection or access changed. Further requests stopped."
                        },Button(c,"Measure again",Load))]);
                 })))]);
        });
        await Load();
    }
}
