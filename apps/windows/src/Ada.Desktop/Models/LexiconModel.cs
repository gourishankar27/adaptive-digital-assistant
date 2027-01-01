using System.IO;
using System.Text.RegularExpressions;
using Ada.Client;
using Ada.Desktop.Shell;

namespace Ada.Desktop.Models;

public sealed class WordChoice(Definition entry, bool canChange)
{
    public Definition Entry { get; }=entry;
    public bool Editable => canChange && Entry.Manual;
    public bool Selected { get; set; }
}

public sealed class LexiconModel : Observable
{
    private readonly AppModel app;
    private CancellationTokenSource life=new();
    private TermBook? book;
    private WordChoice? editing;
    private TermChange? pending;
    private Guid? preview;
    private string transfer="", question="",note="",review="";
    private bool busy;
    public LexiconModel(AppModel app)
    {
        this.app=app;
        Open=new Command(()=>Load(""));
        Close=new Command(Clear);
        Edit=new Command(p=>{ if(p is WordChoice row && Rows.Contains(row) && row.Editable) Fill(row); return Task.CompletedTask; }, _=>!Busy);
        Act=new Command(p=>Run((string)p!),p=>p is string && !Busy);
        app.Mind.PropertyChanged+=(_,e)=>
        {
            if(e.PropertyName!=nameof(MindModel.Options))return;
            Raise(nameof(Available));
            if(book!=null && !Valid(book))Clear();
        };
    }
    public Command Open {get;}
    public Command Close {get;}
    public Command Edit {get;}
    public Command Act {get;}
    public bool Busy {get=>busy;private set=>Set(ref busy,value);}
    public string Note {get=>note;private set=>Set(ref note,value);}
    public string Written {get;set;}="";
    public string Meaning {get;set;}="";
    public string Heard {get;set;}="";
    public string Context {get;set;}="";
    public string FileName {get;set;}="";
    public bool Shared {get;set;}
    public string Review => review;
    public string Question => question=="" ? "" : $"What does {question} mean in this space?";
    public bool Asking => question!="";
    public bool Available => app.Mind.Options.Any(o=>o.Option.Feature=="dictionary");
    public bool Visible => book!=null;
    public bool CanShare => editing==null && book is { GlobalEnabled:true } && book.HomeId==book.ScopeId && app.Page==Page.Memory;
    public bool Changing => editing!=null;
    public bool Reviewing => pending!=null;
    public bool Editing => pending==null;
    public bool Managing => pending==null && app.Page==Page.Memory;
    public WordChoice[] Rows {get;private set;}=[];
    private Guid? Scope => app.Page==Page.Chat ? app.Chat.ScopeId : app.Page==Page.Memory ? app.Memory.Space?.Id : null;
    private bool Valid(TermBook data)=>data.ScopeId==Scope && app.Mind.Enabled("dictionary",Scope) && data.Revision==app.Mind.State?.Revision;
    private void Update()
    {
        foreach(var name in new[]{ nameof(Visible),nameof(Question),nameof(Asking),nameof(Rows),nameof(Written),nameof(Meaning),
            nameof(Heard),nameof(Context),nameof(FileName),nameof(Review),nameof(Shared),nameof(CanShare),nameof(Changing),
            nameof(Reviewing),nameof(Editing),nameof(Managing) }) Raise(name);
    }
    private void Fill(WordChoice? row)
    {
        editing=row;
        Written=row?.Entry.Term ?? "";
        Meaning=row?.Entry.Meaning ?? "";
        Context=row?.Entry.Context ?? "";
        Heard=row?.Entry.Heard ?? "";
        Shared=row?.Entry.Shared ?? false;
        review=transfer="";
        pending=null;
        preview=null;
        Note=Shared ? "Editing a shared personal term." : "Preview changes for this space. Past messages stay unchanged.";
        Update();
    }
    public void Clear()
    {
        var old=life;
        life=new();
        old.Cancel();
        old.Dispose();
        Busy=false;
        book=null;
        Rows=[];
        FileName=question="";
        Fill(null);
        Note="";
    }
    private void Show(TermBook data)
    {
        book=data;
        Rows=data.Items.Select(v=>new WordChoice(v,!v.Shared || data.HomeId==data.ScopeId)).ToArray();
        Fill(null);
    }
    private async Task Load(string seed)
    {
        Clear();
        if(Scope is not Guid sid || !app.Mind.Enabled("dictionary",sid))
        {
            app.Notice="Choose one space and enable Words and its prerequisites in Mind for that space.";
            return;
        }
        if(app.Page==Page.Memory){app.Meanings.Clear();app.Vocabulary.Clear();}
        app.Panel.Clear();
        var ct=life.Token;
        await app.TryAsync(async api=>
        {
            var data=await api.TermsAsync(sid,ct);
            if(ct.IsCancellationRequested || !Valid(data))return;
            Show(data);
            Written=seed;
            Update();
        });
    }

    internal async Task<bool> AskAsync(AdaApi api,FeatureState state,Guid request,string text,Func<bool> visible,CancellationToken turn)
    {
        if (!visible() || state.ScopeId is not Guid sid || !app.Mind.Enabled("dictionary",sid) ||
            !Regex.IsMatch(text,@"\b[A-Z]{2,8}\b") || Asking || Visible)return false;
        using var budget=CancellationTokenSource.CreateLinkedTokenSource(life.Token,turn);
        budget.CancelAfter(TimeSpan.FromSeconds(3));
        var ct=budget.Token;
        try
        {
            var op=Guid.NewGuid();
            var result=await api.ClarifyAsync(state,op,request,ct);
            if(result.Abbreviation==null)return false;
            if(!visible() || ct.IsCancellationRequested || await api.DeliveryAsync(sid,request,op,ct)!=result.DecisionId)return true;
            if(!visible() || ct.IsCancellationRequested || !app.Mind.Enabled("dictionary",sid))return true;
            question=result.Abbreviation;
            Update();
            await System.Windows.Threading.Dispatcher.Yield(System.Windows.Threading.DispatcherPriority.ContextIdle);
            if(!ct.IsCancellationRequested && visible()) await api.DecisionActionAsync(sid,result.DecisionId!.Value,"rendered",state,ct);
        }
        catch(OperationCanceledException){}
        catch(AdaException ex){if(!ct.IsCancellationRequested){Clear();if(ex.Failure==Failure.SignedOut)app.Failed(ex);}}
        return true;
    }

    private async Task Run(string action)
    {
        if(action=="answer"){await Load(question);return;}
        if(Busy || book is not {} current || !Valid(current)){Clear();return;}
        if(action=="new"){Fill(null);return;}
        if(action=="cancel"){pending=null;review=transfer="";preview=null;Note="Preview cancelled.";Update();return;}
        var ct=life.Token;
        Busy=true;
        try
        {
            await app.TryAsync(async api=>
            {
                if(action=="confirm" && pending is {} change)
                {
                    if(change.Action=="export")
                    {
                        var check=await api.TermsAsync(current.ScopeId,ct);
                        if(ct.IsCancellationRequested || !Valid(check) || check.Collection!=current.Collection)
                            throw new AdaException(Failure.Changed);
                        TermFile.Export(transfer,change.Entries,ct);
                        Show(check);
                        Note="Selected entries exported. The file is readable outside ADA.";
                    }
                    else
                    {
                        if(preview==null) return;
                        var after=await api.PreviewTermsAsync(current,change,preview,ct);
                        if(ct.IsCancellationRequested || !Valid(after.View!)) return;
                        Show(after.View!);
                        Note="Dictionary updated for future use.";
                        if(app.Page==Page.Chat){ Clear();app.Notice="Definition saved. Your draft is unchanged."; }
                    }
                    return;
                }
                if(pending!=null || action is not ("save" or "remove" or "import" or "export"))return;
                var file=action is "import" or "export";
                if(file && app.Page!=Page.Memory)return;
                var path=file ? TermFile.Local(FileName,action=="import") : "";
                var label=action=="save" ? editing!=null ? "edit" : app.Page==Page.Chat ? "chat":"add" : action;
                Term[] terms=action switch
                {
                    "remove"=>[],
                    "import"=>TermFile.Read(path),
                    "export"=>Rows.Where(x=>x.Entry.Manual && x.Selected).Select(x=>x.Entry.Entry).ToArray(),
                    _=>[new(Written,Meaning,Heard,Context)]
                };
                if(action=="export")TermFile.Encode(terms);
                var next=new TermChange(Guid.NewGuid(),label,!file && Shared,file?null:editing?.Entry.Id,terms);
                TermResult? result=null;
                if(label!="export") result=await api.PreviewTermsAsync(current,next,null,ct);
                if(ct.IsCancellationRequested || !Valid(current))return;
                preview=result?.Preview;
                transfer=path;
                pending=next;
                Note=label=="export" ? "Readable file. Other apps and sync services may see these definitions." :
                    $"Affects {result!.Affected} linked records. Old answers stay unchanged.";
                review=$"{label} · {Math.Max(1,terms.Length)} · "+(next.Shared?"personal terms in opted-in spaces":"this space")+
                    (file?"\n"+path:editing!=null?"\nPrevious · "+editing.Entry.Summary:"")+"\n"+
                    string.Join("\n",terms.Select(v=>v.Line));
                Update();
            }, error=>
            {
                if(ct.IsCancellationRequested)return;
                if(error.Code is "term_conflict" or "word_conflict")Note="Conflicting term. Review the existing entries first.";
                else if(error.Code is "dictionary_full")Note="This dictionary is full. Remove a term before adding more.";
                else if(error.Code is "feature_changed" or "preview_changed" || pending!=null)
                {Clear(); app.Notice="Reopen Words and verify the result before trying again.";}
                else Note="Check spelling, context and conflicts. Use short, descriptive terms.";
            });
        }
        catch(Exception ex) when(ex is IOException or InvalidDataException or ArgumentException or UnauthorizedAccessException or NotSupportedException or System.Security.SecurityException)
        {
            if(!ct.IsCancellationRequested){pending=null;review=transfer="";Note="Choose entries and a local .tsv file. Check its format and use a new name for exports.";Update();}
        }
        finally {if(!ct.IsCancellationRequested)Busy=false;}
    }
    internal async Task RecheckAsync(AdaApi api)
    {
        if(book is not {} before || Busy)return;
        var ct=life.Token;
        try
        {
            var now=await api.TermsAsync(before.ScopeId,ct);
            if(!ct.IsCancellationRequested && !Busy && book==before && (!Valid(now)||now.Collection!=before.Collection))Clear();
        }
        catch(OperationCanceledException){}
        catch(AdaException){if(!ct.IsCancellationRequested)Clear();}
    }
}
