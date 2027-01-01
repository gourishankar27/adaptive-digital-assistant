using Ada.Desktop.Shell;
using System.Diagnostics;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;

namespace Ada.Desktop.Models;

internal sealed partial class RecordingModel
{
    internal Vault<VideoAccess> Key(Guid id)=>app.Store<VideoAccess>("youtube-key",id);
    internal void ClearLookup(Guid id)=>Key(id).Clear();
    internal bool MayOpen=>app.Fixture==null && !app.Temporary && !app.Locked;
    internal static DateOnly Today=>DateOnly.FromDateTime(TimeZoneInfo.ConvertTime(DateTimeOffset.UtcNow,
        TimeZoneInfo.FindSystemTimeZoneById("America/Los_Angeles")).DateTime);
}

public sealed partial class ReviewPanel
{
    private async Task ConfigureVideo(ReviewSession c)
    {
        if(!app.Recordings.MayOpen || !await CurrentGrant(c,"music"))return;
        var project=new TextBox{MaxLength=64};
        var secret=new PasswordBox{MaxLength=160};
        var ok=new Button{Content="Protect this key on this PC",Margin=new Thickness(0,12,0,0)};
        var body=new StackPanel{Margin=new Thickness(20)};
        body.Children.Add(new TextBlock{Text="YouTube Data API project identifier"});
        body.Children.Add(project);
        body.Children.Add(new TextBlock{Text="Restricted API key",Margin=new Thickness(0,8,0,4)});
        body.Children.Add(secret);
        body.Children.Add(ok);
        System.Windows.Automation.AutomationProperties.SetName(project,"Project identifier");
        System.Windows.Automation.AutomationProperties.SetName(secret,"Restricted API key");
        var window=new Window{Title="Optional YouTube search",Content=body,SizeToContent=SizeToContent.Height,
            Width=380,ResizeMode=ResizeMode.NoResize,Owner=Application.Current.Windows.OfType<Window>().FirstOrDefault(x=>x.IsActive),
            WindowStartupLocation=WindowStartupLocation.CenterOwner};
        ok.Click+=(_,_)=>window.DialogResult=true;
        using var close=c.Stop.Register(()=>window.Dispatcher.BeginInvoke(()=>
        {
            secret.Clear();
            if(window.IsVisible)window.Close();
        }));
        try
        {
            if(window.ShowDialog()!=true || !Live(c))return;
            if(!Regex.IsMatch(project.Text,@"^[a-z0-9-]{5,64}$") || !Regex.IsMatch(secret.Password,@"^[A-Za-z0-9_-]{20,160}$"))
            {Result(c,"Check the project and restricted API key.");return;}
            if(!await CurrentGrant(c,"music"))return;
            app.Recordings.Key(c.Scope).Save(new(){Project=project.Text,Token=secret.Password});
            Result(c,"The optional lookup key is protected in this profile.");
        }
        catch(Exception e) when(e is not OutOfMemoryException){Result(c,"Could not save the project.");}
        finally {secret.Clear();project.Clear();}
    }

    private void VideoSearch(ReviewSession c,string query)
    {
        if(string.IsNullOrWhiteSpace(query)||query.Length>160 || query.Any(char.IsControl))
        {Result(c,"Enter a shorter search first.");return;}
        var configured=app.Recordings.Key(c.Scope).Load()!=null;
        List<PanelButton> buttons=[Button(c,"Open YouTube search page",()=>Browser(c,VideoIndex.Manual(query)))];
        if(configured)buttons.Add(Button(c,"Send this search to YouTube",()=>VideoResults(c,query)));
        Show(c,"External search","Review the exact search sent to YouTube. A browser can use your existing sign-in. ADA cannot verify playback.",
            [new("YouTube",query,buttons.ToArray())]);
    }

    private async Task Browser(ReviewSession c,Uri uri)
    {
        if(!app.Recordings.MayOpen || !await CurrentGrant(c,"music") || uri.Host!="www.youtube.com" || uri.Scheme!="https")
        {Result(c,"External navigation is unavailable here.");return;}
        try
        {
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri){UseShellExecute=true});
            Result(c,"Browser open requested. Playback is unverified.");
        }
        catch(Exception e) when(e is not OutOfMemoryException){Result(c,"Browser could not be opened.");}
    }
    private async Task VideoResults(ReviewSession c,string text)
    {
        if(!app.Recordings.MayOpen || !await CurrentGrant(c,"music"))return;
        try
        {
            var credentials=app.Recordings.Key(c.Scope).Load();
            if(credentials==null){Result(c,"Configure a restricted search key or open the search page.");return;}
            var budget=app.Store<VideoBudget>("video-budget/"+credentials.Project,app.Api!.Session.Owner!.Id);
            var next=VideoBudget.Charge(budget.Load(),RecordingModel.Today,90);
            if(next==null){Result(c,"Local project budget reached. Try the search page instead.");return;}
            budget.Save(next);
            using var api=new VideoIndex();
            var choices=await api.Search(text,credentials.Token,c.Stop);
            Show(c,"YouTube",choices.Length==0?"No matches.":$"Metadata only · {next.Requests}/90 project searches used on this profile today.",
                choices.Select(row=>new PanelItem(row.Title,row.By,Button(c,"Open video in browser",()=>Browser(c,row.Link)))));
        }
        catch(Exception e) when(e is not OutOfMemoryException)
        {Result(c,"YouTube search unavailable. Check connectivity, project access and quota. Local recordings remain available.");}
    }
}
