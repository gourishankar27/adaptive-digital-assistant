using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

/// <summary>Transient local diagnostics. Never included in the server check-up report.</summary>
public sealed class InputModel : Observable
{
    private readonly AppModel app;
    private readonly IInputTools? tools;
    private CancellationTokenSource? capture;
    private CaptureDevice? device;
    private string status="";
    private bool expanded,sentence;
    private int misses;

    internal InputModel(AppModel app,IInputTools? tools)
    {
        this.app=app;
        this.tools=tools;
        if(tools!=null)tools.Preferred=app.Preferences.InputDevice;
        Inspect=new Command(Show,()=>Enabled && !Busy);
        Test=new Command(Run,()=>CanTest);
        Choose=new Command(Save,()=>Enabled && !Busy && Device!=null);
        Cancel=new Command(Clear);
    }

    public bool Enabled=>app.Mind.Enabled("mic_check",app.Mind.State?.ScopeId);
    public bool Expanded {get=>expanded;private set=>Set(ref expanded,value);}
    public bool Busy=>capture!=null;
    public bool CanTest=>Enabled && Expanded && tools!=null && !Busy && Device!=null && !app.Reader.Playing && !app.Listener.On;
    public bool Sentence {get=>sentence;set=>Set(ref sentence,value);}
    public string Prompt=>Calibration.Sentence;
    public string Status {get=>status;private set=>Set(ref status,value);}
    public Command Inspect {get;}
    public Command Test {get;}
    public Command Choose {get;}
    public Command Cancel {get;}
    public IReadOnlyList<CaptureDevice> Inputs {get;private set;}=[];
    public CaptureDevice? Device
    {
        get=>device;
        set
        {
            if(!Set(ref device,value))return;
            if(Busy)End();
            Status="";
        }
    }
    internal void Options()
    {
        if(!Enabled)Clear();
        Raise(nameof(Enabled));
    }

    internal void Heard(bool empty)
    {
        misses=empty && Enabled ? misses+1:0;
        if(misses==2)app.Notice="Two empty drafts. Try Check my microphone in Settings.";
    }

    private void Show()
    {
        Clear();
        Expanded=true;
        var list=tools?.Devices()??[];
        if(list.Count==0) {Status=Microphone.Error(2);return;}
        Inputs=[new("","Windows default",uint.MaxValue),..list];
        Raise(nameof(Inputs));
        Device=Inputs.FirstOrDefault(x=>x.Id==(app.Preferences.InputDevice??""));
        if(Device==null)Status="Saved input unavailable. Choose a connected device.";
    }

    private void Save()
    {
        if(tools==null || Device is not {} d || !Inputs.Contains(d))return;
        if(d.Id!="")
        {
            try {CaptureDevice.Resolve(d.Id,tools.Devices());}
            catch(MicrophoneException ex) {Status=ex.Message;return;}
        }
        string? id=d.Id==""?null:d.Id;
        if(!app.SaveInput(id)){Status="This preference could not be saved.";return;}
        tools.Preferred=id;
        Status="Input preference saved on this PC.";
    }

    private async Task Run()
    {
        if(!CanTest || tools==null || Device is not {} input || app.Page!=Page.Settings)return;
        using var mine=capture=new CancellationTokenSource();
        app.Wake.Interrupt();
        app.Recordings.Silence();
        var scope=app.Mind.State?.ScopeId;
        bool Current()=>mine==capture && Enabled && app.Page==Page.Settings && scope==app.Mind.State?.ScopeId;
        Status="Opening microphone…";
        Raise(nameof(Busy));
        IProgress<string> updates=new Progress<string>(s=> { if(Current())Status=s; });
        var sentence=Sentence;
        var available=app.Listener.Installed;
        try
        {
            await app.Reader.DrainForInput(mine.Token);
            var result=await Task.Run(()=>Calibration.Run(()=>tools.OpenInput(input.Id),
                sentence && available ? tools.Recognize : null,updates.Report,mine.Token));
            if(Current())Status=(sentence && !available?"Recognition pack missing. ":"")+result.Summary;
        }
        catch(OperationCanceledException){}
        catch(MicrophoneException e){ if(Current())Status=e.Message; }
        catch(Exception e) when(e is not OutOfMemoryException)
        {
            if(Current())Status="Input changed or disconnected. Refresh the input list.";
        }
        finally
        {
            if(capture==mine)End();
        }
    }

    private void End()
    {
        var old=capture;
        capture=null;
        old?.Cancel();
        Raise(nameof(Busy));
    }
    internal void Clear()
    {
        End();
        Device=null;
        Inputs=[];
        Raise(nameof(Inputs));
        Expanded=Sentence=false;
        Status="";
        misses=0;
    }
}
