namespace Ada.Desktop.Shell;

internal sealed record WindowIdentity(int Pid,long Start,nint Handle,string Owner,int Session,int Integrity,string Image);
internal sealed record AppWindow(WindowIdentity Id,string Name,long PrivateBytes,long? GraphicsBytes,
    TimeSpan Idle,bool Trusted,bool? Playing,bool Foreground,bool Dialog);
internal sealed record ProcessList(long FreeBytes,bool Unlocked,AppWindow[] Windows);
internal sealed record ClosePreview(System.Collections.Immutable.ImmutableArray<WindowIdentity> Targets,bool Browser,long Created);
internal enum CloseResult { Closed, Dialog, Timeout, Changed, Declined }
internal sealed record MemoryChange(CloseResult Status,int Closed,long? Delta);
internal interface IProcesses:IDisposable
{
    ProcessList Read();
    Task<CloseResult> RequestAsync(WindowIdentity id,CancellationToken token);
}
internal interface IGraphics { IReadOnlyDictionary<int,long> Measure(); }
internal interface IPresence { bool Unlocked {get;} }

/// <summary>Device-local explicit selection. There is no network representation of this action.</summary>
internal sealed class FreeMemory(IProcesses os,Func<CancellationToken,Task>? settle=null)
{
    private ClosePreview? pending;
    private static readonly HashSet<string> Browsers=new(StringComparer.OrdinalIgnoreCase)
        {"chrome","msedge","firefox","brave","opera","vivaldi"};
    // Names are a second check. WindowsProcesses also checks the image path, owner,
    // desktop, protection level and the ancestry of build and service processes.
    private static readonly HashSet<string> Protected=new(StringComparer.OrdinalIgnoreCase)
    {
        "ada","ada.desktop","ada.server","ada.client","ada.preview","ada-host","ada-tray","python","pythonw","py","uv","uvicorn",
        "ollama","ollama app","postgres","pg_ctl","node","java","javaw","dotnet","msbuild","gradle","ninja","cmake",
        "wsl","wslhost","docker","docker desktop","codex","claude","cmd","powershell","powershell_ise","pwsh",
        "windowsterminal","windowsterminalpreview","openconsole","conhost","wezterm-gui","mintty","alacritty","bash",
        "wt","putty","hyper","tabby","conemu","conemu64","ssh","mstsc","explorer","sihost","ctfmon","svchost",
        "shellexperiencehost","startmenuexperiencehost","applicationframehost","runtimebroker","taskmgr","dwm",
        "searchhost","searchapp","textinputhost","systemsettings","lockapp","system","winlogon","lsass",
        "msmpeng","smartscreen","securityhealthsystray","sechealthui","mpcmdrun","mssecurityapp","sense",
        "avp","avpui","egui","mbamtray","mcuihost","avgui","avastui","nortonsecurity","keepass","1password","bitwarden",
        "tailscale-ipn","tailscale","nordvpn","unknown"
    };
    internal static bool Recognized(string name)=>!string.IsNullOrWhiteSpace(name) &&
        !Protected.Contains(name) && !name.StartsWith("ada.",StringComparison.OrdinalIgnoreCase) &&
        !name.StartsWith("ada-",StringComparison.OrdinalIgnoreCase) &&
        !name.StartsWith("python3",StringComparison.OrdinalIgnoreCase) &&
        !name.StartsWith("securityhealth",StringComparison.OrdinalIgnoreCase);

    internal static IEnumerable<AppWindow> Ordinary(ProcessList list)
    {
        if(!list.Unlocked || list.FreeBytes<0)return [];
        return list.Windows.GroupBy(x=>x.Id.Pid)
            .Where(g=>g.All(a=>a.Trusted && !a.Dialog && a.PrivateBytes>0 && a.Id.Pid>0 &&
                a.Id.Handle!=0 && a.Id.Start>0 && a.Id.Session>0 && a.Id.Integrity==8192 &&
                !string.IsNullOrEmpty(a.Id.Owner) && Recognized(a.Name) &&
                string.Equals(System.IO.Path.GetFileNameWithoutExtension(a.Id.Image),a.Name,StringComparison.OrdinalIgnoreCase))
                && g.All(a=>a.Id with {Handle=g.First().Id.Handle}==g.First().Id)
                && g.DistinctBy(a=>a.Id.Handle).Count()==g.Count())
            .SelectMany(g=>g).OrderByDescending(a=>a.PrivateBytes).ThenBy(a=>a.Name).ThenBy(a=>a.Id.Handle);
    }
    internal static IEnumerable<AppWindow> Eligible(ProcessList list)=>
        Ordinary(list).Where(a=>!a.Foreground && a.Playing!=true);

    internal static bool Recommend(AppWindow app,bool approved)=>approved && app.Trusted &&
        !app.Dialog && !app.Foreground && app.Playing==false && app.PrivateBytes>300L*1024*1024 &&
        app.Idle>=TimeSpan.FromMinutes(15);

    internal ClosePreview Preview(WindowIdentity[] selected)
    {
        pending=null;
        var allowed=Eligible(os.Read()).ToDictionary(x=>x.Id);
        if(selected.Length is <1 or >10 || selected.Distinct().Count()!=selected.Length ||
            selected.Any(id=>!allowed.ContainsKey(id)))throw new InvalidOperationException();
        return pending=new([..selected],selected.Any(i=>Browsers.Contains(allowed[i].Name)),Environment.TickCount64);
    }

    internal async Task<MemoryChange> ConfirmAsync(ClosePreview review,Func<Task<bool>> fresh,CancellationToken token)
    {
        if(!ReferenceEquals(Interlocked.Exchange(ref pending,null),review))throw new InvalidOperationException();
        var targets=review.Targets.ToArray();
        int count=0;
        var result=CloseResult.Changed;
        var before=await Task.Run(os.Read,token);
        if(!before.Unlocked || before.FreeBytes<0)return new(CloseResult.Changed,0,null);
        var start=before.FreeBytes;
        foreach(var id in targets)
        {
            token.ThrowIfCancellationRequested();
            if(Environment.TickCount64-review.Created>30000 || !await fresh())
            {
                result=CloseResult.Changed;
                break;
            }
            var live=Eligible(await Task.Run(os.Read,token)).Select(x=>x.Id).ToHashSet();
            if(!targets.Skip(count).All(live.Contains))
            {
                result=CloseResult.Changed;
                break;
            }
            token.ThrowIfCancellationRequested();
            result=await Task.Run(()=>os.RequestAsync(id,token),token);
            if(result!=CloseResult.Closed)break;
            count++;
        }
        if(settle!=null)await settle(token);
        else await Task.Delay(5000,token);
        var after=await Task.Run(os.Read,token);
        if(!after.Unlocked || after.FreeBytes<0)return new(CloseResult.Changed,count,null);
        return new(result,count,after.FreeBytes-start);
    }
}
