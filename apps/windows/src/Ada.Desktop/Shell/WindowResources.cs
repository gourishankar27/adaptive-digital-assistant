using System.Runtime.InteropServices;

namespace Ada.Desktop.Shell;

internal sealed class GraphicsCounters : IGraphics
{
    [DllImport("pdh.dll")] private static extern uint PdhOpenQueryW(nint path,nint data,out nint query);
    [DllImport("pdh.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    private static extern uint PdhAddEnglishCounterW(nint query,string path,nint data,out nint counter);
    [DllImport("pdh.dll")] private static extern uint PdhCollectQueryData(nint query);
    [DllImport("pdh.dll")] private static extern uint PdhGetFormattedCounterArrayW(nint counter,uint format,ref uint size,out uint count,nint buffer);
    [DllImport("pdh.dll")] private static extern uint PdhCloseQuery(nint query);

    [DllImport("user32")] private static extern nint GetForegroundWindow();
    [DllImport("user32")] private static extern uint GetWindowThreadProcessId(nint h,out int pid);
    [DllImport("user32")] private static extern bool GetWindowRect(nint h,out Rect area);
    [StructLayout(LayoutKind.Sequential)]
    private struct Rect {internal int Left,Top,Right,Bottom;}

    private static (nint Window,int Process)? FullDisplay()
    {
        var h=GetForegroundWindow();
        if(h==0 || GetWindowThreadProcessId(h,out var pid)==0 || pid<=0 || pid==Environment.ProcessId ||
            !GetWindowRect(h,out var area))return null;
        var screen=System.Windows.Forms.Screen.FromHandle(h).Bounds;
        return area.Left<=screen.Left && area.Top<=screen.Top && area.Bottom>=screen.Bottom && area.Right>=screen.Right?
            (h,pid):null;
    }

    public static int? BusyDisplay()
    {
        if(FullDisplay() is not {} full)return null;
        var values=Read(true);
        return values.TryGetValue(full.Process,out var percent) && FullDisplay()==full?(int)percent:null;
    }

    public IReadOnlyDictionary<int,long> Measure()=>Read(false);
    private static IReadOnlyDictionary<int,long> Read(bool engines)
    {
        var report=new Dictionary<int,long>();
        if(!Environment.Is64BitProcess || PdhOpenQueryW(0,0,out var query)!=0)return report;
        nint buffer=0;
        try
        {
            var path=engines?@"\GPU Engine(*)\Utilization Percentage":@"\GPU Process Memory(*)\Dedicated Usage";
            uint format=engines?0x200u:0x400u;
            if(PdhAddEnglishCounterW(query,path,0,out var counter)!=0 || PdhCollectQueryData(query)!=0)return report;
            if(engines)
            {
                Thread.Sleep(250);
                if(PdhCollectQueryData(query)!=0)return report;
            }
            uint size=0;
            PdhGetFormattedCounterArrayW(counter,format,ref size,out _,0);
            if(size==0 || size>4*1024*1024)return report;
            buffer=Marshal.AllocHGlobal((int)size);
            if(PdhGetFormattedCounterArrayW(counter,format,ref size,out var count,buffer)!=0 || count>size/24)return report;
            for(int i=0;i<count;i++)
            {
                // x64 PDH_FMT_COUNTERVALUE_ITEM_W, padded 64-bit union.
                var p=buffer+i*24;
                if(Marshal.ReadInt32(p,8) is not (0 or 1))continue;
                var name=Marshal.PtrToStringUni(Marshal.ReadIntPtr(p))?.Split('_');
                if(name is not ["pid",var key,..] || !int.TryParse(key,out int pid))continue;
                long bytes=Marshal.ReadInt64(p,16);
                if(engines)
                {
                    var value=BitConverter.Int64BitsToDouble(bytes);
                    if(value is >=0 and <=100)report[pid]=Math.Max(report.GetValueOrDefault(pid),(long)value);
                    continue;
                }
                if(bytes>=0 && report.GetValueOrDefault(pid)<=long.MaxValue-bytes)report[pid]=report.GetValueOrDefault(pid)+bytes;
            }
            return report;
        }
        catch(ExternalException){return new Dictionary<int,long>();}
        finally
        {
            if(buffer!=0)Marshal.FreeHGlobal(buffer);
            PdhCloseQuery(query);
        }
    }
}

internal sealed class InputDesktop : IPresence
{
    [DllImport("user32")] private static extern nint OpenInputDesktop(uint flags,bool inherit,uint access);
    [DllImport("user32")] private static extern nint GetThreadDesktop(uint thread);
    [DllImport("user32")] private static extern bool CloseDesktop(nint desktop);
    [DllImport("kernel32")] private static extern uint GetCurrentThreadId();
    [DllImport("user32",CharSet=CharSet.Unicode,ExactSpelling=true)]
    private static extern bool GetUserObjectInformationW(nint h,int index,System.Text.StringBuilder data,int length,out int needed);
    private static string? Name(nint h)
    {
        var name=new System.Text.StringBuilder(256);
        return h!=0 && GetUserObjectInformationW(h,2,name,512,out _)?name.ToString():null;
    }
    public bool Unlocked
    {
        get
        {
            nint active=OpenInputDesktop(0,false,1);
            if(active==0)return false;
            try {return Name(active)=="Default" && Name(GetThreadDesktop(GetCurrentThreadId()))=="Default";}
            finally {CloseDesktop(active);}
        }
    }
}

/// <summary>Render-session state only. Never opens a capture device or reads samples.</summary>
internal static class RenderSessions
{
    [ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] private class Devices {}
    [ComImport,Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Enumerator { void EnumAudioEndpoints(int flow,uint mask,out Collection devices); }
    [ComImport,Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Collection { void Count(out uint n); void Item(uint i,out Device d); }
    [ComImport,Guid("D666063F-1587-4E43-81F1-B948E807363F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Device { void Activate(ref Guid type,uint context,nint parameters,[MarshalAs(UnmanagedType.Interface)]out object result); }
    [ComImport,Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Manager {void Unused1();void Unused2();void Sessions(out Sessions sessions);}
    [ComImport,Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Sessions {void Count(out int n);void Session(int i,out Session s);}
    [ComImport,Guid("F4B1A599-7266-4319-A8CA-E70ACB11E8CD"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Session {void State(out int state);}

    public static bool? Playing()
    {
        // Be conservative when a browser uses a separate audio utility process.
        // Any active render stream suppresses automatic recommendations.
        var references=new Stack<object>();
        try
        {
            object devices=new Devices();references.Push(devices);
            ((Enumerator)devices).EnumAudioEndpoints(0,1,out var list);references.Push(list);
            list.Count(out uint n);
            if(n is 0 or >64)return null;
            for(uint i=0;i<n;i++)
            {
                list.Item(i,out var output);references.Push(output);
                var iid=typeof(Manager).GUID;
                output.Activate(ref iid,1,0,out var manager);references.Push(manager);
                ((Manager)manager).Sessions(out var sessions);references.Push(sessions);
                sessions.Count(out int count);
                if(count is <0 or >512)return null;
                for(int j=0;j<count;j++)
                {
                    sessions.Session(j,out var session);references.Push(session);
                    session.State(out int state);
                    if(state==1)return true;
                    if(state is not (0 or 2))return null;
                }
            }
            return false;
        }
        catch(Exception ex) when(ex is ExternalException or InvalidCastException or InvalidOperationException){return null;}
        finally {foreach(var item in references)Marshal.ReleaseComObject(item);}
    }
}
