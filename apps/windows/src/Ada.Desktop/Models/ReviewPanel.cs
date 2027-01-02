using Ada.Client;

namespace Ada.Desktop.Models;

public sealed record PanelButton(string Label,Command Run);
public sealed record PanelItem(string Title,string Detail,params PanelButton[] Actions);
internal sealed record ReviewSession(AdaApi Api, FeatureState State, Guid Scope, CancellationToken Stop);

/// <summary>One temporary review surface. Buttons and handlers are defined in the client.</summary>
public sealed partial class ReviewPanel : Observable
{
    private readonly AppModel app;
    private CancellationTokenSource life=new();
    private ReviewSession? session;
    private Func<Task<bool>>? verifyView;
    private void Watch(ReviewSession c,Func<Task<bool>> check)
    {
        if(Live(c))verifyView=check;
    }
    private string feature="",input="";
    private Page opened;
    private bool busy;
    public bool Busy { get=>busy;private set=>Set(ref busy,value); }
    public bool Visible {get;private set;}
    public string Title {get;private set;}="";
    public string Note {get;private set;}="";
    public string Prompt {get;private set;}="";
    public string Input {get=>input;set=>Set(ref input,value);}
    public bool HasInput=>Prompt!="";
    public PanelItem[] Items {get;private set;}=[];
    public Command Close {get;}
    public Command Open {get;}
    public Command Forget {get;}
    public bool CanChoices=>Available("mind");
    public bool CanForget=>Available("forget");
    public bool CanDemo=>Available("demo");
    public bool CanRecover=>Available("recovery");
    public bool CanGrowth=>Available("growth");
    public bool CanRoutines=>Available("routines");
    public bool CanResume=>Available("resume");
    public bool CanMusic=>Available("music");
    public bool CanWeek=>Available("weekly");
    public bool CanCustom=>Available("customs");
    public bool CanDraw=>Available("drawings");
    public bool CanMake=>Available("shelf");
    public bool CanDays=>Available("diary");
    public bool CanFollow=>Available("followups");
    public bool CanLookup=>Available("look_up");
    public bool CanNotebook=>Available("notebook");
    public bool CanBooks=>Available("books");
    public bool CanStudy=>Available("self_study");
    public bool CanQuestion=>Available("curiosity_open");
    public bool CanReviewLife=>Available("life");
    public bool CanBedtime=>CanReviewLife || (app.IsOffline && wasAvailable && !app.Locked);
    private bool wasAvailable;
    public bool CanReadFiles=>Available("documents");
    public bool CanYield=>Available("step_aside");
    public bool CanInspect=>Available("free_memory");
    public bool CanBackground=>Available("background");
    public bool CanWorkshop=>Available("workshop");
    public bool CanPositions=>Available("opinions");
    public bool CanStyle=>Available("style");
    public bool CanOwe=>Available("own_promises");
    public bool CanPatterns=>Available("patterns");
    public bool CanTest=>Available("memory_test");
    public bool CanNight=>Available("night_memory");
    public bool CanScan=>Available("memory_checks");
    public bool CanAudit=>Available("memory_changes");

    public ReviewPanel(AppModel app)
    {
        this.app=app;
        app.PropertyChanged+=(_,e)=>
        {
            if(e.PropertyName!=nameof(AppModel.Link))return;
            if(app.Link==Link.SignedOut)wasAvailable=false;
            Raise(nameof(CanBedtime));
        };
        Close=new Command(Clear);
        Draw=new Command(p=>p is MessageRow row?DrawAnswer(row):Task.CompletedTask,_=>!Busy);
        Test=new Command(p=>p is MemoryRow {Id:Guid id,ScopeId:Guid sid} row && app.Memory.Facts.Contains(row)
            ?Start("memory_test",sid,c=>Tests(c,claim:id)):Task.CompletedTask,_=>!Busy);
        app.Moves.Register("memory_test",(list,item,token)=>token.IsCancellationRequested?Task.CompletedTask:
            Start("memory_test",list.ScopeId,c=>Tests(c,focus:item.Target)));
        Recall=new Command(p=>p is MemoryRow {Id:Guid id,ScopeId:Guid sid} row && app.Memory.Facts.Contains(row)
            ? Start("recall",sid,c=>RecallFact(c,id)):Task.CompletedTask,_=>!Busy);
        app.Moves.Register("repair",(list,item,token)=>token.IsCancellationRequested?Task.CompletedTask:
            Start("memory_checks",list.ScopeId,c=>Repairs(c,focus:item.Target)));
        Age=new Command(p=>p is MemoryRow {Id:Guid id,ScopeId:Guid sid} row && app.Memory.Facts.Contains(row)
            ? Start("sureness",sid,c=>Source(c,id)):Task.CompletedTask,_=>!Busy);
        How=new Command(p=>p is MessageRow row?Explain(row):Task.CompletedTask,_=>!Busy);
        Mistake=new Command(p=>p is MessageRow row?Reproduce(row):Task.CompletedTask,_=>!Busy);
        Viewpoint=new Command(p=>p is MessageRow row?PositionFor(row):Task.CompletedTask,_=>!Busy);
        Rate=new Command(p=>p is MessageRow row?RateAnswer(row):Task.CompletedTask,_=>!Busy);
        Open=new Command(p=>OpenAsync((string)p!),p=>p is string && !Busy);
        Forget=new Command(p=>p is MemoryRow {Id:Guid id,ScopeId:Guid sid} row && app.Memory.Facts.Contains(row)
            ? Start("forget",sid,c=>ReviewFact(c,id,"forget")):Task.CompletedTask,_=>!Busy);
        app.Mind.PropertyChanged+=(_,e)=>
        {
            if(e.PropertyName!=nameof(MindModel.Options))return;
            Raise(nameof(CanForget));
            Raise(nameof(CanDemo));
            Raise(nameof(CanRecover));
            Raise(nameof(CanGrowth));
            Raise(nameof(CanRoutines));
            Raise(nameof(CanResume));
            Raise(nameof(CanMusic));
            Raise(nameof(CanWeek));
            Raise(nameof(CanCustom));
            Raise(nameof(CanDraw));
            Raise(nameof(CanMake));
            Raise(nameof(CanDays));
            Raise(nameof(CanFollow));
            Raise(nameof(CanLookup));
            Raise(nameof(CanNotebook));
            Raise(nameof(CanBooks));
            Raise(nameof(CanStudy));
            Raise(nameof(CanQuestion));
            Raise(nameof(CanReviewLife));
            if(app.Link==Link.Online)wasAvailable=CanReviewLife;
            Raise(nameof(CanBedtime));
            Raise(nameof(CanReadFiles));
            Raise(nameof(CanYield));
            Raise(nameof(CanInspect));
            Raise(nameof(CanBackground));
            Raise(nameof(CanWorkshop));
            Raise(nameof(CanPositions));
            Raise(nameof(CanStyle));
            Raise(nameof(CanOwe));
            Raise(nameof(CanPatterns));
            Raise(nameof(CanTest));
            Raise(nameof(CanNight));
            Raise(nameof(CanScan));
            Raise(nameof(CanChoices));
            Raise(nameof(CanAudit));
            Raise(nameof(CanAge));
            Raise(nameof(CanRecall));
            if(session!=null && !Live(session))Clear();
        };
    }
    private bool Available(string key)=>app.Mind.Options.Any(x=>x.Option.Feature==key);
    private bool Live(ReviewSession c)=>!c.Stop.IsCancellationRequested && c==session && app.Api==c.Api &&
        !app.Locked && app.Page==opened && app.Link==Link.Online && app.Mind.Enabled(feature,c.Scope) &&
        (opened!=Page.Journal || app.Journal.Space?.Id==c.Scope) &&
        app.Mind.State?.Revision==c.State.Revision;
    private void Refresh()
    {
        Raise(nameof(CloseText));
        foreach(var name in new[]{nameof(Title),nameof(Note),nameof(Items),nameof(Prompt),nameof(HasInput),nameof(Visible)}) Raise(name);
    }
    public void Clear()
    {
        var old=life;
        life=new();
        old.Cancel();
        StopRoutine();
        old.Dispose();
        session=null;
        verifyView=null;
        Plot=null;
        Visible=Busy=false;
        GrowthChart=null;
        feature=Title=Note=Prompt=Input="";
        Items=[];
        Refresh();
    }
    private Task OpenAsync(string key)
    {
        Guid? scope=app.Page switch
        {
            Page.Journal=>app.Journal.Space?.Id,
            Page.Memory=>app.Memory.Space?.Id, Page.Chat=>app.Chat.ScopeId, Page.Today=>app.Today.Target?.Id, _=>app.Mind.State?.ScopeId
        };
        return key switch
        {
            "choices"=>Start("mind",scope,c=>Choices(c,null)),
            "forget"=>Start(key,scope,ShowForgotten),
            "recovery"=>Start(key,scope,c=>Recovery(c,false)),
            "growth"=>Start(key,scope,GrowthBoard),
            "move_plan"=>Start("recovery",scope,c=>Recovery(c,true)),
            "routines"=>Start(key,scope,c=>RoutineHome(c)),
            "resume"=>Start(key,scope,c=>SavedPlaces(c)),
            "music"=>Start(key,scope,Recordings),
            "weekly"=>Start(key,scope,c=>Week(c)),
            "customs"=>Start(key,scope,c=>CustomBoard(c)),
            "shelf"=>Start(key,scope,c=>CreativeShelf(c)),
            "diary"=>Start(key,scope,c=>Days(c)),
            "followups"=>Start(key,scope,c=>FollowBoard(c)),
            "look_up"=>Start(key,scope,c=>Lookup(c)),
            "notebook"=>Start(key,scope,c=>Notebook(c)),
            "books"=>Start(key,scope,c=>Books(c)),
            "self_study"=>Start(key,scope,c=>StudyDesk(c)),
            "curiosity_open"=>Start(key,scope,Questions),
            "life"=>Start(key,scope,Recaps),
            "documents"=>Start(key,scope,c=>MyFiles(c)),
            "study_cards"=>Start("life",scope,c=>Cards(c)),
            "trials"=>Start("life",scope,Habits),
            "bedtime"=>app.Link==Link.Online?Start("life",scope,Bedtime):Goodnight(),
            "observations"=>Start("life",scope,Observations),
            "new_file"=>Start("documents",scope,c=>ChooseFile(c,null)),
            "import_book"=>Start("books",scope,c=>PickBook(c,null)),
            "public_research"=>Start("documents",scope,Research),
            "step_aside"=>Start(key,scope,VoiceRest),
            "free_memory"=>Start(key,scope,Processes),
            "background"=>Start(key,scope,WorkStatus),
            "workshop"=>Start(key,scope,c=>Cases(c)),
            "compare"=>Start("workshop",scope,c=>Compare(c)),
            "months"=>Start("workshop",scope,Months),
            "opinions"=>Start(key,scope,c=>Positions(c)),
            "style"=>Start(key,scope,c=>Methods(c)),
            "own_promises"=>Start(key,scope,c=>Owed(c)),
            "patterns"=>Start(key,scope,c=>Patterns(c)),
            "memory_test"=>Start(key,scope,c=>Tests(c)),
            "night_memory"=>Start(key,scope,c=>Night(c)),
            "memory_checks"=>Start(key,scope,c=>Repairs(c)),
            "memory_changes"=>Start(key,scope,c=>Changes(c,null,0)),
            _=>Task.CompletedTask
        };
    }
    private async Task Start(string key,Guid? scope,Func<ReviewSession,Task> run)
    {
        Clear();
        if(scope is not Guid sid || !app.Mind.Enabled(key,sid))
        {
            app.Notice="Select one space and enable this feature there in Mind.";
            return;
        }
        if(app.Page==Page.Memory)
        {
            app.Memory.ClearOrigin();
            app.Lexicon.Clear();
            app.Vocabulary.Clear();
            app.Meanings.Clear();
        }
        var ct=life.Token;
        opened=app.Page;
        feature=key;
        Visible=Busy=true;
        Title="Checking access…";
        Refresh();
        try
        {
            await app.TryAsync(async api=>
            {
                var state=await api.FeaturesAsync(sid,ct);
                if(ct.IsCancellationRequested)return;
                var c=session=new ReviewSession(api,state,sid,ct);
                if(!Live(c)||!state.Features.Any(f=>f.Feature==key && f.Effective)) throw new AdaException(Failure.Changed);
                await run(c);
            },error=>Failed(ct,error));
        }
            catch(Exception ex) when(LocalStoreFailure(key,ex))
        {
            if(!ct.IsCancellationRequested){Clear();app.Notice="Local data could not be read. Check the profile and storage.";}
        }
        finally {if(!ct.IsCancellationRequested)Busy=false;}
    }
    private void Failed(CancellationToken ct,AdaException error)
    {
        if(ct.IsCancellationRequested)return;
        Clear();
        app.Notice=error.Code switch
        {
            "deletion_disabled"=>"Recovery records are unavailable. Deletion stays off.",
            "repair_capacity"=>"The repair list is full. Resolve or dismiss existing findings before scanning again.",
            "test_capacity"=>"Retire an existing question before adding another.",
            "study_capacity"=>"Keep up to two directed plans and one independent plan. Open the existing plan to revise it.",
            "source_changed" or "plan_changed"=>"The collection or checkpoint changed. Reopen Study desk.",
            "study_rest"=>"This step is paused, finished or awaiting a review date.",
            "invalid_assessment"=>"No valid independent answer key. The previous checkpoint was retained.",
            "already_approved"=>"This fact already has a question. Open Memory checks in Mind.",
            "invalid_question"=>"Use a short question about a current fact.",
            "unsupported_answer"=>"Choose a short fact with a single value.",
            "case_unavailable"=>"This source is unavailable. Use a saved ordinary conversation with memory or author an independent case.",
            "workshop_capacity"=>"Retire an old case before saving another.",
            "case_overlap"=>"The fictional draft overlaps the source. Choose a different category.",
            "no_argument"=>"Select a typed technical claim or design preference with evidence. See Positions in Mind for an example.",
            "view_dropped"=>"This view was dropped.",
            "invalid_feature_output"=>"I could not verify that response. Nothing was saved.",
            "feedback_unavailable" or "no_method_context"=>"Rate an original typed request beginning with Explain, Debug or Plan in a chat with memory enabled.",
            "local_zone_needed"=>"Set your local time zone in Mind to record dated outcomes.",
            "diary_clock"=>"Choose your time zone in Mind before opening Days.",
            "day_changed"=>"The date or supporting records changed. Open Days again.",
            "growth_changed"=>"Evidence changed. Reopen Growth.",
            "week_changed" or "week_unavailable"=>"The week or its sources changed. Reopen What changed my mind." ,
            "drawing_unavailable"=>"Open an ordinary answer with memory or a current source. The original text stays available.",
            "shelf_changed"=>"The shelf changed. Reopen it to see the current version.",
            "too_similar"=>"That draft was too close to an existing piece. Try a different approach.",
            "shelf_full"=>"The shelf has 200 pieces. Remove an old one before keeping another.",
            "feature_provider_unavailable"=>"The model is unavailable. No result was recorded.",
            "review_expired" or "forget_expired"=>"This review or recovery window expired. Refresh Memory.",
            "pin_limit"=>"Pins are limited to 12 and 400 UTF-8 bytes in this space. Unpin an item before adding another.",
            "memory_changed" or "feature_changed" or "review_conflicts"=>"The records changed. Reopen the review.",
            _=>error.Friendly
        };
    }
    private void Show(ReviewSession c,string title,string note,IEnumerable<PanelItem> items,string prompt="",string seed="")
    {
        if(!Live(c))return;
        Plot=null;
        Title=title;
        GrowthChart=null;
        Note=note;
        Input=seed;
        Prompt=prompt;
        Items=items.ToArray();
        Refresh();
    }
    private static bool LocalStoreFailure(string key,Exception error)=>
        key is "music" or "resume" or "commands" or "routines" && error is System.IO.IOException or
            System.IO.InvalidDataException or UnauthorizedAccessException or System.Security.Cryptography.CryptographicException;

    private PanelButton Button(ReviewSession c,string label,Func<Task> run)
    {
        PanelButton? button=null;
        button=new(label,new Command(async ()=>
        {
            if(!Live(c) || Busy || !Items.Any(i=>i.Actions.Any(b=>ReferenceEquals(b,button))))return;
            Busy=true;
            try { await app.TryAsync(_=>run(),error=>Failed(c.Stop,error)); }
            catch(Exception ex) when(LocalStoreFailure(feature,ex))
            {
                if(!c.Stop.IsCancellationRequested){Clear();app.Notice="Local operation interrupted. Check storage and any pending outcome before trying again.";}
            }
            finally { if(!c.Stop.IsCancellationRequested)Busy=false; }
        },()=>!Busy && Live(c)));
        return button;
    }

    // An in-flight source read may report the owner's own deletion as a
    // missing record. It invalidates the view that requested it, not a
    // subsequent receipt. Auth and transport errors still close the panel.
    internal static async Task<bool> ProjectionLost(Func<Task<bool>> check, Func<bool> current)
    {
        try { return !await check() && current(); }
        catch (AdaException error) when (error.Status is 404 or 409)
        {
            return current();
        }
    }

    internal async Task RecheckAsync(AdaApi api)
    {
        if(session is not {} c || Busy)return;
        try
        {
            var check=verifyView;
            var next=await api.FeaturesAsync(c.Scope,c.Stop);
            if(c.Stop.IsCancellationRequested)return;
            if(next.Revision!=c.State.Revision || !Live(c)){Clear();return;}
            if(Busy || !ReferenceEquals(verifyView,check))return;
            if(check!=null && await ProjectionLost(check,
                () => !c.Stop.IsCancellationRequested && ReferenceEquals(check,verifyView)))Clear();
        }
        catch(OperationCanceledException){}
        catch(AdaException){ if(!c.Stop.IsCancellationRequested)Clear(); }
    }
}
