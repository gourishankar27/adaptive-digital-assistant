using System.Runtime.InteropServices;

namespace Ada.Desktop.Shell;

internal sealed record Sound(string Device,int Level,bool Muted);
internal interface ISound
{
    Sound Read();
    void Set(Sound expected,int level,bool muted);
}
internal static class SoundControl
{
    internal static bool Change(ISound output,Sound before,int level,bool muted)
    {
        if(level is <0 or >100 || output.Read()!=before)return false;
        output.Set(before,level,muted);
        return output.Read()==before with{Level=level,Muted=muted};
    }
}

/// <summary>Only the displayed default multimedia output. No synthetic keys, unmute or restore by inference.</summary>
internal sealed class WindowsSound:ISound
{
    [ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
    private class MMDevices {}
    [ComImport,Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Devices {void Enum();void GetDefaultAudioEndpoint(int flow,int role,out Endpoint endpoint);}
    [ComImport,Guid("D666063F-1587-4E43-81F1-B948E807363F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Endpoint
    {
        void Activate(ref Guid id,uint context,nint parameters,out Volume volume);
        void Properties();
        void GetId([MarshalAs(UnmanagedType.LPWStr)]out string id);
    }
    [ComImport,Guid("5CDF2C82-841E-4546-9722-0CF74078229A"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    private interface Volume
    {
        void Register();void Unregister();void ChannelCount();void SetDb();
        void SetLevel(float level,nint context);
        void GetDb();void GetLevel(out float level);
        void SetChannel();void SetChannelScalar();void GetChannel();void GetChannelScalar();
        void SetMute(int value,nint context);void GetMute(out int value);
    }
    private Sound Use(Action<Volume,Sound>? change)
    {
        var devices=(Devices)new MMDevices();
        try
        {
            devices.GetDefaultAudioEndpoint(0,1,out var device);
            try
            {
                device.GetId(out var key);
                var type=typeof(Volume).GUID;
                device.Activate(ref type,23,0,out var volume);
                try
                {
                    volume.GetLevel(out float level);
                    volume.GetMute(out int mute);
                    var current=new Sound(key,(int)Math.Round(level*100),mute!=0);
                    change?.Invoke(volume,current);
                    return current;
                }
                finally {Marshal.ReleaseComObject(volume);}
            }
            finally {Marshal.ReleaseComObject(device);}
        }
        finally {Marshal.ReleaseComObject(devices);}
    }
    public Sound Read()=>Use(null);
    public void Set(Sound expected,int level,bool muted)=>Use((api,actual)=>
    {
        if(actual!=expected)throw new InvalidOperationException();
        if(level!=actual.Level)api.SetLevel(level/100f,0);
        else if(muted!=actual.Muted)api.SetMute(muted?1:0,0);
    });
}
