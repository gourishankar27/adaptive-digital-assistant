using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Security.Principal;
using Microsoft.Win32.SafeHandles;

namespace Ada.Desktop.Shell;

/// <summary>Visible application windows only. No titles, command lines or process termination handles.</summary>
internal sealed class WindowsProcesses : IProcesses
{
    private readonly IPresence presence=new InputDesktop();
    private readonly IGraphics graphics=new GraphicsCounters();
    private readonly ConcurrentDictionary<int,long> away=new();
    private readonly Foreground changed;
    private readonly nint hook;
    private volatile bool stopped;
    private readonly int session;
    private readonly string? owner;
    private delegate bool WindowCallback(nint handle,nint data);
    private delegate void Foreground(nint hook,uint evt,nint hwnd,int obj,int child,uint thread,uint when);

    [DllImport("user32")] private static extern nint SetWinEventHook(uint min,uint max,nint dll,Foreground callback,uint pid,uint thread,uint flags);
    [DllImport("user32")] private static extern bool UnhookWinEvent(nint hook);
    [DllImport("user32")] private static extern bool EnumWindows(WindowCallback callback,nint data);
    [DllImport("user32")] private static extern bool IsWindowVisible(nint handle);
    [DllImport("user32")] private static extern bool IsWindowEnabled(nint handle);
    [DllImport("user32")] private static extern bool IsHungAppWindow(nint handle);
    [DllImport("user32")] private static extern nint GetForegroundWindow();
    [DllImport("user32")] private static extern nint GetWindow(nint window,uint command);
    [DllImport("user32")] private static extern uint GetWindowThreadProcessId(nint handle,out int pid);
    [DllImport("user32")] private static extern bool PostMessageW(nint handle,uint msg,nint w,nint l);
    [DllImport("dwmapi")] private static extern int DwmGetWindowAttribute(nint hwnd,int attribute,out int data,int size);
    [DllImport("kernel32")] private static extern bool IsProcessCritical(SafeProcessHandle process,out bool critical);
    [DllImport("kernel32")] private static extern bool GetProcessInformation(SafeProcessHandle process,int info,out uint data,int size);
    [DllImport("kernel32")] private static extern SafeProcessHandle OpenProcess(int access,bool inherit,int pid);
    [DllImport("advapi32")] private static extern bool OpenProcessToken(SafeProcessHandle process,int access,out SafeAccessTokenHandle token);
    [DllImport("advapi32")] private static extern bool GetTokenInformation(SafeAccessTokenHandle token,int info,nint data,int size,out int length);
    [DllImport("advapi32")] private static extern nint GetSidSubAuthority(nint sid,uint index);
    [DllImport("advapi32")] private static extern nint GetSidSubAuthorityCount(nint sid);
    [DllImport("psapi")] private static extern bool GetProcessMemoryInfo(SafeProcessHandle process,nint data,uint size);
    [DllImport("kernel32")] private static extern bool GlobalMemoryStatusEx(nint data);

    internal WindowsProcesses()
    {
        using var self=Process.GetCurrentProcess();
        session=self.SessionId;
        using var identity=WindowsIdentity.GetCurrent();
        owner=identity.User?.Value;
        changed=(_,_,hwnd,_,_,_,_)=>
        {
            if(!stopped && GetWindowThreadProcessId(hwnd,out int pid)!=0 && away.ContainsKey(pid))
                away[pid]=Environment.TickCount64;
        };
        // This object lives only while the local memory panel is open.
        hook=SetWinEventHook(3,3,0,changed,0,0,0);
    }
    public void Dispose()
    {
        if(stopped)return;
        stopped=true;
        if(hook!=0)UnhookWinEvent(hook);
        away.Clear();
    }

    private static unsafe long Free()
    {
        long* buffer=stackalloc long[8];
        buffer[0]=64;
        return GlobalMemoryStatusEx((nint)buffer)?buffer[2]:-1;
    }

    private static unsafe long Private(SafeProcessHandle handle)
    {
        // PROCESS_MEMORY_COUNTERS_EX2 on the desktop's x64 target.
        if(!Environment.Is64BitProcess)return 0;
        long* buffer=stackalloc long[12];
        buffer[0]=96;
        buffer[10]=0;
        return GetProcessMemoryInfo(handle,(nint)buffer,96)?buffer[10]:0;
    }

    private static unsafe bool MediumOwner(SafeProcessHandle handle,string owner)
    {
        if(!IsProcessCritical(handle,out var critical) || critical ||
            !GetProcessInformation(handle,7,out uint level,4) || level!=0xfffffffe ||
            !OpenProcessToken(handle,8,out var token))return false;
        using(token)
        {
            byte* buffer=stackalloc byte[512];
            if(!GetTokenInformation(token,1,(nint)buffer,512,out _) ||
                new SecurityIdentifier(*(nint*)buffer).Value!=owner ||
                !GetTokenInformation(token,20,(nint)buffer,512,out _) || *(int*)buffer!=0 ||
                !GetTokenInformation(token,25,(nint)buffer,512,out _))return false;
            var sid=*(nint*)buffer;
            uint n=Marshal.ReadByte(GetSidSubAuthorityCount(sid));
            return n>0 && Marshal.ReadInt32(GetSidSubAuthority(sid,n-1))==8192;
        }
    }

    private static Dictionary<int,List<nint>> Visible()
    {
        var byPid=new Dictionary<int,List<nint>>();
        if(!EnumWindows((hwnd,_)=>
        {
            if(IsWindowVisible(hwnd) && GetWindowThreadProcessId(hwnd,out var pid)!=0 && pid!=Environment.ProcessId)
            {
                if(!byPid.TryGetValue(pid,out var windows))byPid.Add(pid,windows=[]);
                windows.Add(hwnd);
            }
            return true;
        },0))throw new InvalidOperationException();
        return byPid;
    }

    private static bool Ordinary(nint window)=>window!=0 && IsWindowVisible(window) && IsWindowEnabled(window) &&
        GetWindow(window,4)==0 && !IsHungAppWindow(window) &&
        DwmGetWindowAttribute(window,14,out var cloaked,4)==0 && cloaked==0;

    private static bool ForegroundNow(int pid)=>GetWindowThreadProcessId(GetForegroundWindow(),out var current)==0 || current==pid;

    [DllImport("kernel32",SetLastError=true)] private static extern SafeFileHandle CreateToolhelp32Snapshot(uint flags,uint pid);
    [DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)] private static extern bool Process32FirstW(SafeFileHandle snapshot,ref ProcessEntry entry);
    [DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)] private static extern bool Process32NextW(SafeFileHandle snapshot,ref ProcessEntry entry);
    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    private struct ProcessEntry
    {
        public uint Size,Usage;
        public int Pid;
        public nuint Heap;
        public uint Module,Threads;
        public int Parent,Priority;
        public uint Flags;
        [MarshalAs(UnmanagedType.ByValTStr,SizeConst=260)] public string Image;
    }

    internal static HashSet<int> BuildHosts(IReadOnlyDictionary<int,(int Parent,string Image)> table)
    {
        var hosts=new HashSet<int>();
        foreach(var (pid,item) in table)
        {
            var name=Path.GetFileNameWithoutExtension(item.Image).ToLowerInvariant();
            if(name is not ("ada" or "uvicorn" or "python" or "pythonw" or "node" or "java" or "javaw" or
                "dotnet" or "msbuild" or "ninja" or "cargo" or "gradle" or "cmake" or "rustc" or "cl" or "link" or
                "gcc" or "g++" or "clang" or "make" or "postgres" or "ollama") && !name.StartsWith("python3",StringComparison.Ordinal))
                continue;
            var current=pid;
            while(table.TryGetValue(current,out var parent) && current>0 &&
                  !string.Equals(parent.Image,"explorer.exe",StringComparison.OrdinalIgnoreCase) && hosts.Add(current))
                current=parent.Parent;
        }
        return hosts;
    }
    private static HashSet<int> ProtectedHosts()
    {
        using var snapshot=CreateToolhelp32Snapshot(2,0);
        var entry=new ProcessEntry{Size=(uint)Marshal.SizeOf<ProcessEntry>(),Image=""};
        if(snapshot.IsInvalid || !Process32FirstW(snapshot,ref entry))throw new InvalidOperationException();
        var table=new Dictionary<int,(int,string)>();
        do { table[entry.Pid]=(entry.Parent,entry.Image); } while(Process32NextW(snapshot,ref entry));
        if(Marshal.GetLastWin32Error()!=18)throw new InvalidOperationException();
        return BuildHosts(table);
    }

    private static bool OrdinaryImage(string image)
    {
        if(!Path.IsPathFullyQualified(image) || image.StartsWith(@"\\",StringComparison.Ordinal))return false;
        var windows=Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        if(windows.Length==0 || image.StartsWith(windows+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))return false;
        var product=FileVersionInfo.GetVersionInfo(image);
        var name=Path.GetFileNameWithoutExtension(product.OriginalFilename);
        if(!string.IsNullOrEmpty(name) && !FreeMemory.Recognized(name))return false;
        var identity=string.Join(' ',product.ProductName,product.FileDescription,image);
        return !new[]{"Windows Security","Windows Defender","antivirus","antimalware","anti-malware","endpoint security",
            "endpoint protection","firewall","CrowdStrike","McAfee","Malwarebytes","Bitdefender","Sophos","Kaspersky",
            "SentinelOne","Microsoft Windows Operating System","Windows Terminal","OpenConsole","Terminal Emulator",
            "Adaptive Digital Assistant"}.Any(x=>identity.Contains(x,StringComparison.OrdinalIgnoreCase));
    }

    public ProcessList Read()
    {
        if(stopped || !presence.Unlocked || owner==null)return new(-1,false,[]);
        var windows=Visible();
        var protectedHosts=ProtectedHosts();
        var gpu=graphics.Measure();
        var audio=RenderSessions.Playing();
        var result=new List<AppWindow>();
        foreach(var (pid,handles) in windows)
        {
            try
            {
                if(protectedHosts.Contains(pid))continue;
                using var handle=OpenProcess(0x1000,false,pid); // query limited information
                if(handle.IsInvalid || !MediumOwner(handle,owner))continue;
                using var app=Process.GetProcessById(pid);
                var name=app.ProcessName;
                if(app.SessionId!=session || !FreeMemory.Recognized(name))continue;
                var image=app.MainModule?.FileName;
                if(image==null || !OrdinaryImage(image))continue;
                var active=ForegroundNow(pid);
                long now=Environment.TickCount64;
                if(active || hook==0)away[pid]=now;
                var idle=TimeSpan.FromMilliseconds(Math.Max(0,now-away.GetOrAdd(pid,now)));
                foreach(var hwnd in handles)
                {
                    var identity=new WindowIdentity(pid,app.StartTime.ToUniversalTime().Ticks,hwnd,owner,session,8192,image);
                    result.Add(new(identity,name,Private(handle),gpu.TryGetValue(pid,out var bytes)?bytes:null,
                        idle,true,audio,active,!Ordinary(hwnd)));
                }
            }
            catch(Exception ex) when(ex is System.ComponentModel.Win32Exception or InvalidOperationException
                or ArgumentException or NotSupportedException or UnauthorizedAccessException){ }
        }
        foreach(int pid in away.Keys.Where(k=>result.All(r=>r.Id.Pid!=k)))away.TryRemove(pid,out _);
        return new(Free(),!stopped && presence.Unlocked,result.ToArray());
    }

    public async Task<CloseResult> RequestAsync(WindowIdentity id,CancellationToken token)
    {
        using var process=OpenProcess(0x1000,false,id.Pid);
        if(process.IsInvalid || !MediumOwner(process,id.Owner) ||
            !FreeMemory.Eligible(Read()).Any(a=>a.Id==id))return CloseResult.Changed;
        token.ThrowIfCancellationRequested();
        if(stopped || !presence.Unlocked || ForegroundNow(id.Pid) || !Ordinary(id.Handle) ||
            GetWindowThreadProcessId(id.Handle,out var before)==0 || before!=id.Pid)return CloseResult.Changed;
        if(!Visible().TryGetValue(id.Pid,out var known) || !known.Contains(id.Handle) || known.Any(h=>!Ordinary(h)))
            return CloseResult.Changed;
        if(!PostMessageW(id.Handle,0x0010,0,0))return CloseResult.Declined;
        long end=Environment.TickCount64+10000;
        while(Environment.TickCount64<end)
        {
            await Task.Delay(125,token).ConfigureAwait(false);
            if(stopped || !presence.Unlocked)return CloseResult.Changed;
            var remaining=Visible();
            if(!remaining.TryGetValue(id.Pid,out var group))return CloseResult.Closed;
            if(group.Any(h=>!known.Contains(h)||!Ordinary(h)))return CloseResult.Dialog;
            if(!group.Contains(id.Handle))return CloseResult.Closed;
        }
        return CloseResult.Timeout;
    }
}
