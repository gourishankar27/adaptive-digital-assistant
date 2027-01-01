using System.Runtime.InteropServices;
using Ada.Desktop.Voice;
using Forms=System.Windows.Forms;

namespace Ada.Desktop.Shell;

internal sealed class WakeProbe
{
    [DllImport("kernel32.dll")] private static extern bool GetSystemTimes(out long idle,out long kernel,out long user);
    private long lastIdle,total;

    internal WakeSignals Read(bool clear,bool ownCapture)
    {
        bool? spare=null;
        if(GetSystemTimes(out var idle,out var kernel,out var user))
        {
            var elapsed=kernel+user-total;
            if(total!=0 && elapsed>0 && idle>=lastIdle)spare=idle-lastIdle>elapsed*.12;
            lastIdle=idle;
            total=kernel+user;
        }
        return new(Forms.SystemInformation.PowerStatus.PowerLineStatus==Forms.PowerLineStatus.Online,clear,
            AttentionProbe.ForWake(ownCapture),AttentionProbe.Age(),spare);
    }
}
