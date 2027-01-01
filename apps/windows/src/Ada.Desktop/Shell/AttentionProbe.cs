using System.Runtime.InteropServices;

namespace Ada.Desktop.Shell;

/// <summary>Session idle duration and whether any audio stream is active. Never opens an audio client.</summary>
internal static class AttentionProbe
{
    [StructLayout(LayoutKind.Sequential)]
    private struct LastInput { internal uint Size,At; }
    [DllImport("user32.dll")]
    private static extern bool GetLastInputInfo(ref LastInput info);
    internal static long? Age()
    {
        LastInput last=new(){Size=8};
        return GetLastInputInfo(ref last)?unchecked((uint)Environment.TickCount-last.At):null;
    }

    [ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
    private class MMDevices {}
    [ComImport,Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Devices { void EnumAudioEndpoints(int flow,uint mask,out Collection list); }
    [ComImport,Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Collection { void GetCount(out uint total); void Item(uint index,out Endpoint device); }
    [ComImport,Guid("D666063F-1587-4E43-81F1-B948E807363F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Endpoint { void Activate(ref Guid id,uint context,nint parameters,out Manager manager); }
    [ComImport,Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Manager
    {
        void GetAudioSessionControl(ref Guid guid,uint flags,out Control control);
        void GetSimpleAudioVolume(ref Guid guid,uint flags,out nint volume);
        void GetSessionEnumerator(out Sessions sessions);
    }
    [ComImport,Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Sessions { void GetCount(out int count); void GetSession(int index,out Control control); }
    [ComImport,Guid("F4B1A599-7266-4319-A8CA-E70ACB11E8CD"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Control { void GetState(out int state); }

    // IAudioSessionControl2 inherits nine IAudioSessionControl slots.
    [ComImport,Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Identified
    {
        void State();void Name();void Rename();void Icon();void ChangeIcon();void Group();void ChangeGroup();
        void Register();void Unregister();void Identifier();void Instance();
        [PreserveSig] int GetProcessId(out uint process);
    }

    internal static bool Quiet()=>ForWake(false);
    internal static bool ForWake(bool ownCapture)
    {
        try
        {
            var devices=(Devices)new MMDevices();
            try
            {
                devices.EnumAudioEndpoints(2,1,out var list);
                try
                {
                    list.GetCount(out var n);
                    for(uint i=0;i<n;i++)
                    {
                        list.Item(i,out var device);
                        try { if(!Idle(device,ownCapture))return false; }
                        finally { Marshal.ReleaseComObject(device); }
                    }
                    return n>0;
                }
                finally { Marshal.ReleaseComObject(list); }
            }
            finally { Marshal.ReleaseComObject(devices); }
        }
        catch(Exception e) when(e is not OutOfMemoryException){return false;}
    }

    private static bool Idle(Endpoint device,bool ownCapture)
    {
        var iid=typeof(Manager).GUID;
        device.Activate(ref iid,23,0,out var manager);
        try
        {
            manager.GetSessionEnumerator(out var sessions);
            try
            {
                sessions.GetCount(out int n);
                for(int i=0;i<n;i++)
                {
                    sessions.GetSession(i,out var stream);
                    try
                    {
                        stream.GetState(out int state);
                        if(state is not (0 or 2) && (!ownCapture || stream is not Identified identified ||
                            identified.GetProcessId(out uint pid)!=0 || pid!=Environment.ProcessId))return false;
                    }
                    finally { Marshal.ReleaseComObject(stream); }
                }
                return true;
            }
            finally { Marshal.ReleaseComObject(sessions); }
        }
        finally { Marshal.ReleaseComObject(manager); }
    }
}
