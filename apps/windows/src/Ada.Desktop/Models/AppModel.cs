using System.Windows.Threading;
using Ada.Client;
using Ada.Desktop.Shell;
using Ada.Desktop.Voice;

namespace Ada.Desktop.Models;

public enum Link { SignedOut, Connecting, Online, Offline }
public enum Page { Chat, Today, Memory, Journal, Settings, Mind, Documents, Laptop, Workshop }

/// <summary>The whole app's state, on the UI thread. Windows only show it.</summary>
public sealed partial class AppModel : Observable
{
    private readonly PreferenceFile file;
    private readonly string profile;
    private readonly Dispatcher ui;
    private readonly DispatcherTimer beat;
    private readonly DispatcherTimer pressure;
    private AdaHttp? http;
    private Link link = Link.SignedOut;
    private Page page = Page.Chat;
    private bool busy, locked;
    // A pending beat belongs to one unlocked view. Locking or changing accounts
    // invalidates it immediately, so it cannot block the next owner's first load.
    private long view, signIn;
    private long? checking;
    private string notice = "";
    private HashSet<Guid> announced = [];
    private bool remindersPrimed;
    private bool refreshGrants;

    public ServerAddress? Fixture { get; }

    public AppModel(PreferenceFile file, string profile, Startup startup, IVoice? voice = null, IHearing? hearing = null, IBreeze? breeze = null, ServerAddress? fixture = null)
    {
        Fixture = fixture;
        this.file = file;
        this.profile = profile;
        ui = Dispatcher.CurrentDispatcher;
        Preferences = file.Load();
        Breeze = new BreezeModel(this, breeze ?? new Breeze(() => Api));
        Reader = new ReaderModel(this, voice ?? new NoVoice());
        Listener = new ListenerModel(this, hearing ?? new NoHearing());
        SignIn = new SignInModel(this);
        Chat = new ChatModel(this);
        Today = new TodayModel(this);
        Memory = new MemoryModel(this);
        Journal = new JournalModel(this);
        Mind = new MindModel(this);
        Coach = new CoachModel(this);
        Ideas = new IdeaModel(this);
        Review = new ReviewModel(this);
        Status = new StatusModel(this);
        Notices = new NoticeModel(this);
        Checkup = new CheckupModel(this);
        Moves = new MoveModel(this);
        Schedules = new ScheduleModel(this);
        Vocabulary = new VocabularyModel(this);
        Meanings = new MeaningModel(this);
        Lexicon = new LexiconModel(this);
        Panel = new ReviewPanel(this);
        Finder = new FinderModel(this);
        Edge = new EdgeModel(this);
        Settings = new SettingsModel(this, startup);
        Input=new InputModel(this,hearing as IInputTools);
        Wake=new WakeModel(this,hearing as IInputTools);
        Actions=new DesktopActions(this);
        Weather=new WeatherModel(this);
        Recordings=new RecordingModel(this);
        Panel.RegisterRoutines();
        Help = new HelpBook(this);
        Follow = new FollowModel(this);
        Mind.PropertyChanged+=(_,e)=>
        {
            if(e.PropertyName==nameof(Mind.Options)){Listener.OptionsChanged();Input.Options();Wake.Options();Actions.Options();Weather.Options();Recordings.Options();}
        };
        Chat.PropertyChanged+=(_,e)=>
        {
            if(e.PropertyName is nameof(Chat.Selected) or nameof(Chat.NewSpace))Listener.OptionsChanged();
            if(e.PropertyName is nameof(Chat.Selected) or nameof(Chat.UseMemory) or nameof(Chat.Draft))
                Wake.ChatChanged();
        };
        beat = new DispatcherTimer(TimeSpan.FromSeconds(30), DispatcherPriority.Background, async (_, _) =>
        {
            Breeze.Tick();
            await BeatAsync();
            Weather.CheckAge();
        }, ui);
        beat.Stop();
        pressure = new DispatcherTimer(TimeSpan.FromSeconds(15), DispatcherPriority.Background,
            async (_, _) => await Panel.SampleVoiceAsync(), ui);
        pressure.Stop();
        Go = new Command(p => { if (p is Page next) Page = next; return Task.CompletedTask; });
        DismissNotice = new Command(() => Notice = "");
        TryAgain = new Command(BeatAsync);
    }

    public SignInModel SignIn { get; }
    public BreezeModel Breeze { get; }
    public ReaderModel Reader { get; }
    public ListenerModel Listener { get; }
    public ChatModel Chat { get; }
    public TodayModel Today { get; }
    public MemoryModel Memory { get; }
    public JournalModel Journal { get; }
    public MindModel Mind { get; }
    public CoachModel Coach { get; }
    public IdeaModel Ideas { get; }
    public ReviewModel Review { get; }
    public StatusModel Status { get; }
    public NoticeModel Notices { get; }
    public FollowModel Follow { get; }
    public CheckupModel Checkup { get; }
    public MoveModel Moves { get; }
    public ScheduleModel Schedules { get; }
    public VocabularyModel Vocabulary { get; }
    public MeaningModel Meanings { get; }
    public LexiconModel Lexicon { get; }
    public ReviewPanel Panel { get; }
    public FinderModel Finder { get; }
    public EdgeModel Edge { get; }
    public SettingsModel Settings { get; }
    public InputModel Input {get;}
    public WeatherModel Weather {get;}
    internal RecordingModel Recordings {get;}
    internal bool Temporary=>file.Transient;
    public WakeModel Wake {get;}
    public HelpBook Help { get; }
    public Command Go { get; }
    public Command DismissNotice { get; }
    public Command TryAgain { get; }
    public Preferences Preferences { get; private set; }
    public ServerAddress? Server { get; private set; }
    public AdaApi? Api { get; private set; }

    /// <summary>General wording only: title, text, and where a click goes.</summary>
    public event Action<string, string, Page>? Announce;
    public event Action? RemindersHandled;

    public Link Link
    {
        get => link;
        private set
        {
            if (!Set(ref link, value, also: [nameof(LinkText), nameof(IsSignedIn), nameof(NeedsSignIn), nameof(IsOffline)])) return;
            if (value == Link.Online) return;
            Weather.Clear();
            Recordings.Clear();
            Actions.Clear();
            Wake.Clear();
            Input.Clear();
            Reader.Stop();
            Listener.Drop();
            refreshGrants = value == Link.Offline;
            Coach.Clear();
            Ideas.Clear();
            Review.Clear();
            Checkup.Clear();
            Moves.Clear();
            Schedules.Clear();
            Vocabulary.Clear();
            Meanings.Clear();
            Lexicon.Clear();
            Panel.Clear();
            Finder.Close(restore: false);
            Memory.ClearOrigin();
            Mind.Clear();
            if (!CanOpen(Page)) Page = Page.Chat;
        }
    }
    public string LinkText => link switch
    {
        Link.Online => "Ready",
        Link.Offline => "Can't reach ADA",
        Link.Connecting => "Connecting",
        _ => "Signed out",
    };
    /// <summary>Signed in, or holding a sign-in that will continue once ADA answers.</summary>
    public bool IsSignedIn => link is Link.Online || (link is Link.Offline or Link.Connecting && !NeedsSignIn);
    public bool NeedsSignIn => link is Link.SignedOut;
    public bool IsOffline => link == Link.Offline;
    public bool Busy { get => busy; set => Set(ref busy, value); }
    public bool Locked { get => locked; private set => Set(ref locked, value); }
    public string Notice { get => notice; set => Set(ref notice, value, also: [nameof(HasNotice)]); }
    public bool HasNotice => notice.Length > 0;
    public string OwnerName => Api?.Session.Owner?.Name ?? "";

    public Page Page
    {
        get => page;
        set
        {
            if (!CanOpen(value)) return;
            if (!Set(ref page, value)) return;
            if(value!=Page.Chat) { Listener.Drop(); Reader.Stop(); }
            if(value!=Page.Settings)Input.Clear();
            if(value==Page.Today)Weather.Today();
            if(value is not (Page.Chat or Page.Laptop))Wake.Interrupt();
            Coach.Clear();
            Ideas.Clear();
            Review.Clear();
            Checkup.Clear();
            Moves.Clear(keepDot: true);
            Schedules.Clear();
            Vocabulary.Clear();
            Meanings.Clear();
            Lexicon.Clear();
            Panel.Clear();
            Memory.ClearOrigin();
            Notice = ""; // It belonged to the page being left.
            _ = LoadPageAsync();
        }
    }

    internal bool CanOpen(Page target) => target switch
    {
        Page.Mind => Mind.Available,
        Page.Documents => Mind.DocumentsAvailable,
        Page.Laptop => Mind.LaptopAvailable,
        Page.Workshop => Mind.WorkshopAvailable,
        _ => true
    };

    internal bool RecordCoachHold(Guid? operation)
    {
        var next = Preferences with { PendingCoachHold = operation };
        var persisted = file.TrySave(next);
        if (persisted || operation != null) Preferences = next;
        return persisted;
    }

    internal bool SaveInput(string? id)
    {
        var next=Preferences with {InputDevice=id};
        if(!file.TrySave(next))return false;
        Preferences=next;
        Raise(nameof(Preferences));
        return true;
    }

    public void Update(Func<Preferences, Preferences> change)
    {
        Preferences = change(Preferences);
        file.Save(Preferences);
        Raise(nameof(Preferences));
    }

    public async Task StartAsync()
    {
        beat.Start();
        if (Fixture is null) pressure.Start();
        if (Fixture is not null)
        {
            SignIn.Address = Fixture.Text;
            return;
        }
        if (!ServerAddress.TryParse(Preferences.Server, out var address, out _))
        {
            await SignIn.FindAsync();
            return;
        }
        Use(address);
        SignIn.Address = address.Text;
        if (Api!.Session.HasSavedSignIn)
        {
            Link = Link.Connecting;
            await BeatAsync();
        }
    }

    public async Task SignInAsync(ServerAddress address, string username, string password)
    {
        Use(address);
        var api = Api!;
        var attempt = ++signIn;
        view++;
        await api.Session.SignInAsync(username, password);
        if (attempt != signIn || api != Api) return;
        Update(p => p with { Server = address.Text });
        if (Locked) { Link = Link.Online; return; }
        var current = view;
        checking = current;
        try { await ArriveAsync(current); }
        finally { if (checking == current) checking = null; }
    }

    public async Task SignOutAsync()
    {
        signIn++;
        var api = Api;
        Clear();
        Link = Link.SignedOut;
        if (api is not null) await api.Session.SignOutAsync();
    }

    /// <summary>Runs one action against ADA and turns failures into a short notice.</summary>
    public async Task<bool> TryAsync(Func<AdaApi, Task> action, Action<AdaException>? failed = null)
    {
        if (Locked || Api is not { } api) return false;
        var current = view;
        try
        {
            await action(api);
            if (view != current) return false;
            if (Link == Link.Offline) Link = Link.Online;
            return true;
        }
        catch (OperationCanceledException) { return false; }
        catch (AdaException error)
        {
            if (view != current) return false;
            Failed(error);
            if (failed is not null) failed(error);
            else if (error.Failure != Failure.SignedOut) Notice = error.Friendly;
            return false;
        }
    }

    public void Failed(AdaException error)
    {
        if (error.Code == "private_content_deleted" && !Locked) _ = BeatAsync();
        if (error.Failure == Failure.Offline && Link == Link.Online) Link = Link.Offline;
        if (error.Failure == Failure.SignedOut && Api?.Session.State != SessionState.SignedIn) Leave();
    }

    /// <summary>Windows was locked: private text leaves the screen and memory until it is unlocked.</summary>
    public async Task LockAsync(bool on)
    {
        if (Locked == on) return;
        Locked = on;
        if (on)
        {
            // Only identifiers: a reminder that comes due while Windows is locked is announced after unlocking.
            var (seen, primed) = (announced, remindersPrimed);
            Clear();
            (announced, remindersPrimed) = (seen, primed);
        }
        else if (Link is Link.Online or Link.Offline or Link.Connecting) await BeatAsync(arriving: true);
    }

    public Task BeatAsync() => BeatAsync(false);

    private async Task BeatAsync(bool arriving)
    {
        if (checking == view || Locked || Api is not { } api || Link == Link.SignedOut) return;
        var current = view;
        checking = current;
        try
        {
            var ready = await api.IsReadyAsync();
            if (current != view) return;
            if (!ready)
            {
                Link = Link.Offline;
                return;
            }
            if (api.Session.State != SessionState.SignedIn)
            {
                await api.Session.ResumeAsync();
                if (current != view) return;
                arriving = true;
            }
            arriving |= Link != Link.Online;
            Link = Link.Online;
            if (arriving) await ArriveAsync(current);
            else
            {
                await Chat.SyncRemovedAsync(api);
                if (current != view) return;
                if (refreshGrants)
                {
                    refreshGrants = false;
                    await Mind.LoadAsync();
                    if (current != view) return;
                }
                Mind.ObserveZone();
                if (Mind.ZoneRefreshNeeded && !Mind.Working) await Mind.LoadAsync();
                if (current != view) return;
                foreach (var refresh in RefreshSteps(api))
                {
                    if (current != view) return;
                    await refresh();
                }
                if (current != view) return;
                if (Mind.Available && !Mind.Working && Page is Page.Mind or Page.Laptop or Page.Workshop or Page.Documents)
                    await Mind.LoadAsync();
            }
            if (current == view) await RemindersAsync(api, current);
        }
        catch (AdaException error)
        {
            if (current != view) return;
            if (error.Failure == Failure.SignedOut) Leave();
            else Link = Link.Offline;
        }
        finally { if (checking == current) checking = null; }
    }

    // Keep these steps lazy. A lock during one read cancels the rest of the sequence.
    private IEnumerable<Func<Task>> RefreshSteps(AdaApi api)
    {
        yield return () => Coach.RecheckAsync(api);
        yield return () => Ideas.RecheckAsync(api);
        yield return () => Meanings.RecheckAsync(api);
        yield return () => Lexicon.RecheckAsync(api);
        yield return () => Panel.RecheckAsync(api);
        yield return () => Vocabulary.RecheckAsync(api);
        yield return () => Review.RecheckAsync(api);
        yield return () => Status.PollAsync(api);
        yield return () => Checkup.RefreshAsync();
        yield return () => Moves.PollAsync();
        yield return () => Finder.RecheckAsync();
        yield return () => Edge.RecheckAsync(api);
        yield return () => Notices.ObserveAsync(api);
        yield return () => Follow.ObserveAsync(api);
    }

    private async Task RemindersAsync(AdaApi api, long current)
    {
        Edge.Reminders([]);
        if (!api.Session.Capabilities.HasReminders) return;
        var policy = await api.ReminderPolicyAsync();
        if (current != view || policy is not { Enabled: true, GloballyEnabled: true }) return;
        var due = (await api.RemindersAsync()).Where(TodayModel.IsWaiting).ToList();
        if (current != view || Api != api || Locked || Link != Link.Online) return;
        Edge.Reminders(due);
        var item = due.FirstOrDefault(row => !announced.Contains(row.Id));
        var fresh = item is not null;
        Notices.Reconcile(due.Select(row => row.Id));
        announced = [.. due.Select(item => item.Id)];
        // Reminders that were already waiting when the app started are on the Today page, not announced.
        if (item != null && remindersPrimed && !Notices.Requested(item.Id, item.ScopeId, NoticeKind.Due))
            Tell("ADA reminder", "You have a reminder waiting.", Page.Today);
        remindersPrimed = true;
        if (due.Count == 0) RemindersHandled?.Invoke();
        if (fresh && Page == Page.Today) await Today.LoadAsync();
    }

    /// <summary>Raises a Windows notice unless the owner switched them off.</summary>
    public void Tell(string title, string text, Page where)
    {
        if (Preferences.Notify && !Locked) Announce?.Invoke(title, text, where);
    }

    private void Use(ServerAddress address)
    {
        if (Fixture is not null && Fixture != address) throw new AdaException(Failure.Invalid);
        if (Server == address && Api is not null) return;
        http?.Dispose();
        http = new AdaHttp(address);
        ICredentialVault vault = Fixture is null ? new CredentialVault(address, profile) : new FixtureVault();
        Attach(address, new AdaApi(http, new Session(http, vault)));
    }

    internal void Attach(ServerAddress address, AdaApi client)
    {
        Breeze.End();
        view++;
        Server = address;
        Api = client;
        Raise(nameof(Server));
    }

    private async Task ArriveAsync(long current)
    {
        refreshGrants = false;
        Link = Link.Online;
        Notice = "";
        Raise(nameof(OwnerName));
        Settings.Refresh();
        await Chat.LoadAsync();
        if (current != view) return;
        await Mind.LoadAsync();
        if (current != view) return;
        Breeze.Arrived();
        if (!CanOpen(Page)) Page = Page.Chat;
        await LoadPageAsync();
    }

    private void Leave()
    {
        signIn++;
        Clear();
        SignIn.Problem = "You were signed out. Sign in again to continue.";
        Link = Link.SignedOut;
    }

    private void Clear()
    {
        view++;
        Breeze.End();
        announced = [];
        remindersPrimed = false;
        Notice = "";
        Chat.Clear();
        Weather.Clear();
        Recordings.Clear();
        Actions.Clear();
        Wake.Clear();
        Input.Clear();
        Notices.Clear();
        Follow.Clear(true);
        Coach.Clear();
        Ideas.Clear();
        Review.Clear();
        Checkup.Clear();
        Moves.Clear();
        Schedules.Clear();
        Vocabulary.Clear();
        Meanings.Clear();
        Lexicon.Clear();
        Panel.Clear();
        Finder.Close(restore: false);
        Today.Clear();
        Memory.Clear();
        Journal.Clear();
        Mind.Clear();
        if (!CanOpen(Page)) Page = Page.Chat;
    }

    private Task LoadPageAsync() => Link != Link.Online || Locked ? Task.CompletedTask : Page switch
    {
        Page.Today => Today.LoadAsync(),
        Page.Memory => Memory.LoadAsync(),
        Page.Journal => Journal.LoadAsync(),
        Page.Mind or Page.Documents or Page.Laptop or Page.Workshop => Mind.LoadAsync(),
        _ => Task.CompletedTask,
    };
}
