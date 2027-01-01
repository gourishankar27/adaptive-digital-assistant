using System.ComponentModel;
using System.IO;
using System.Windows;
using Ada.Client;
using Ada.Desktop.Models;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Views;

public partial class DemoWindow : Window
{
    private readonly CancellationTokenSource life=new();
    private readonly AppModel control;
    private readonly Guid scope;
    private RoverService? demo;
    private bool working;
    internal int SceneIndex {get;private set;}
    internal ExamplePlot? Plot {get;private set;}
    internal string? Profile=>demo?.Profile;
    internal Task Cleanup {get;private set;}=Task.CompletedTask;
    internal string Problem {get;private set;}="";

    private DemoWindow(AppModel app,Guid sid)
    {
        InitializeComponent();
        control=app;
        scope=sid;
        // Do not inherit the normal window's data context.
        DataContext=null;
        control.PropertyChanged+=Guard;
        control.Mind.PropertyChanged+=Guard;
    }

    internal static void Launch(MainWindow owner,AppModel app,Guid sid)
    {
        var current=owner.OwnedWindows.OfType<DemoWindow>().FirstOrDefault();
        if(current!=null){if(app.Fixture==null)current.Activate();return;}
        var demo=new DemoWindow(app,sid){Owner=owner};
        if(app.Fixture!=null && owner.Left < -9000)
        {
            demo.WindowStartupLocation=WindowStartupLocation.Manual;
            demo.ShowActivated=false;
            demo.Left=demo.Top=-10000;
        }
        demo.Show();
    }

    private void Guard(object? sender,PropertyChangedEventArgs e)
    {
        if(control.Locked || control.Link!=Link.Online || !control.Mind.Enabled("demo",scope))Close();
    }
    private void Dismiss(object? sender,EventArgs e)
    {
        control.PropertyChanged-=Guard;
        control.Mind.PropertyChanged-=Guard;
        life.Cancel();
        Clear();
        if(demo!=null)Cleanup=demo.DisposeAsync().AsTask();
        demo=null;
    }
    private void Clear()
    {
        Problem=Opening.Text=Verdict.Text=Reason.Text="";
        Plot=null;
        Figure.DataContext=null;
        Figure.Visibility=Visibility.Collapsed;
        SceneIndex=0;
    }
    private async void Begin(object sender,RoutedEventArgs args)=>await Play(1,true);
    private async void Restart(object sender,RoutedEventArgs args)=>await Play(1,true);
    private async void Step(object sender,RoutedEventArgs args)
    {
        if(sender is FrameworkElement {Tag:string id} && int.TryParse(id,out int scene))await Play(scene);
    }
    private async void Continue(object sender,RoutedEventArgs args)=>await Play(SceneIndex%5+1);
    private void End(object sender,RoutedEventArgs args)=>Close();

    private async Task Play(int step,bool reset=false)
    {
        if(working || life.IsCancellationRequested)return;
        working=true;
        Clear();
        Steps.IsEnabled=Next.IsEnabled=Reset.IsEnabled=false;
        var token=life.Token;
        Status.Text=reset?"Preparing a fresh fictional session…":$"Checking scene {step}…";
        try
        {
            if(reset)
            {
                var old=demo;
                demo=null;
                if(old!=null)await old.DisposeAsync();
                token.ThrowIfCancellationRequested();
                var fresh=await RoverService.LaunchAsync(token);
                if(token.IsCancellationRequested){await fresh.DisposeAsync();return;}
                demo=fresh;
            }
            var scene=await (demo??throw new InvalidDataException()).Scene(step,token);
            if(token.IsCancellationRequested)return;
            Status.Text=$"Scene {step} of 5 · Pilot’s message";
            Opening.Text=scene.Opening;
            Verdict.Text=scene.Headline;
            Reason.Text=scene.Body;
            if(scene.Diagram is {} graph)
            {
                Plot=new ExamplePlot(graph);
                Figure.DataContext=new { Plot };
                Figure.Visibility=Visibility.Visible;
            }
            SceneIndex=step;
        }
        catch(Exception ex) when(ex is AdaException or InvalidOperationException or IOException or
            UnauthorizedAccessException or Win32Exception or ArgumentException or OperationCanceledException or
            InvalidDataException or NotSupportedException)
        {
            if(token.IsCancellationRequested)return;
            Problem=Status.Text=ex switch
            {
                FileNotFoundException=>"Demo runtime missing. Configure ADA_ROVER_ROOT with the trusted server checkout and its Python environment.",
                AdaException a=>$"Scene {step} unavailable · {a.Failure}. Reset for a new fictional session.",
                OperationCanceledException=>"Demo startup timed out. Check the offline runtime and reset.",
                _ when demo==null=>"Unable to verify the isolated service. Check the offline installation and reset.",
                _=>$"Scene {step} did not return the required evidence. Reset or choose another scene."
            };
        }
        finally
        {
            working=false;
            Reset.IsEnabled=true;
            Steps.IsEnabled=demo?.Alive==true;
            Next.IsEnabled=Steps.IsEnabled && SceneIndex>0;
            if(!token.IsCancellationRequested)
                _ = Dispatcher.BeginInvoke(System.Windows.Threading.DispatcherPriority.Loaded, () =>
                {
                    if(IsVisible && !working && !token.IsCancellationRequested)
                    {
                        if(SceneIndex==0)Status.BringIntoView();
                        else Opening.BringIntoView();
                    }
                });
        }
    }
}
