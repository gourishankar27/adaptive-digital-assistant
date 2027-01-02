using Ada.Client;
using Ada.Desktop.Shell;
using System.IO;
using System.Text;
using Microsoft.Win32;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    internal Func<string?>? FixtureFile {get;set;}
    private string SpaceName(ReviewSession c)=>app.Mind.Spaces.FirstOrDefault(x=>x.Id==c.Scope)?.Name??"Selected space";
    private static string Room(Shelf s)=>$"{s.FreeFiles} uploads left · {s.FreeBytes:N0} bytes free · {s.MaxUpload/1024} KiB per file · {s.MaxVersions} versions";
    private Task MyFiles(ReviewSession c) => MyFiles(c,null);
    private async Task MyFiles(ReviewSession c,HashSet<Guid>? removed)
    {
        var size=await c.Api.ShelfAsync(c.State,c.Scope,c.Stop);
        var rows=await c.Api.DocumentsAsync(c.Scope,c.Stop);
        if(removed!=null && rows.Any(row=>removed.Contains(row.SourceId)))throw new AdaException(Failure.Changed);
        var items=rows.GroupBy(x=>x.SourceId).Select(group=>{
            var v=group.MaxBy(x=>x.Version)!;
            return new PanelItem(v.Filename,$"{group.Count()} version(s) · v{v.Version} · {v.State} · {v.RawSize:N0} bytes",
                Button(c,"Versions",()=>Versions(c,v.SourceId)));
        }).ToList();
        if(items.Count==0)items.Add(new("No imports here","Choose Import file or drop a local file."));
        Show(c,"My files",SpaceName(c)+" · "+Room(size),items);
    }

    private async Task Versions(ReviewSession c,Guid source)
    {
        var rows=await c.Api.DocumentsAsync(c.Scope,c.Stop,source);
        var canRemove=c.Api.CanRemoveFile && (await c.Api.ShelfAsync(c.State,c.Scope,c.Stop)).Removal;
        var items=new List<PanelItem>();
        foreach(var doc in rows.OrderByDescending(x=>x.Version))
        {
            var buttons=new List<PanelButton>();
            if(doc.State=="ready")buttons.Add(Button(c,"Read passages",()=>ReadFile(c,doc,0)));
            else buttons.Add(Button(c,"Check import",()=>Versions(c,source)));
            items.Add(new($"v{doc.Version} · {doc.Filename}",$"{doc.State} · {doc.ChunkCount} passages · {doc.RawSize:N0} bytes",buttons.ToArray()));
        }
        var actions=new List<PanelButton>{Button(c,"All files",()=>MyFiles(c))};
        if(rows.Length<20)actions.Add(Button(c,"New version",()=>ChooseFile(c,source)));
        if(canRemove)actions.Add(Button(c,"Review removal",()=>ReviewDocumentRemoval(c,source)));
        items.Add(new("Manage this file",canRemove?"Removal covers all versions.":"This server does not offer reviewed removal.",actions.ToArray()));
        Show(c,"File versions",SpaceName(c)+" · Only the latest available version can answer questions.",items);
    }

    private async Task ReadFile(ReviewSession c,Import file,int offset)
    {
        var rows=await c.Api.PassagesAsync(file,offset,c.Stop);
        var items=rows.Select(p=>new PanelItem(Locator(p),p.Quote,Button(c,"Ask about this",()=>
        {
            Show(c,"Ask this passage",file.Filename+" · "+Locator(p),[
                new("Untrusted source",p.Quote,Button(c,"Ask ADA",async ()=>
                {
                    if(string.IsNullOrWhiteSpace(Input)||Input.Length>2000){app.Notice="Enter a question up to 2,000 characters.";return;}
                    var answer=await c.Api.ExplainAsync(c.State,p,Input,c.Stop);
                    Show(c,"Passage answer","Generated for this view only. Verify the interpretation against the exact words.",[
                        new("ADA",answer.Answer),
                        new($"{file.Filename} · v{file.Version} · {Locator(p)}",answer.Quote,
                            Button(c,"Open passage",()=>ReadFile(c,file,offset)))]);
                }))],"Question for this passage");
            return Task.CompletedTask;
        }))).ToList();
        var nav=new List<PanelButton>{Button(c,"Back to versions",()=>Versions(c,file.SourceId))};
        if(app.Mind.Enabled("life",c.Scope) && c.Api.Session.Capabilities.StudyProtocol=="ada-study-v1")
            for(int i=0;i<rows.Length;i++)
            {
                var p=rows[i];
                items[i]=items[i] with {Actions=[..items[i].Actions,Button(c,"Study this passage",()=>
                    Start("life",c.Scope,cc=>NewCard(cc,file,p)))]};
            }
        if(offset>0)nav.Add(Button(c,"Previous passages",()=>ReadFile(c,file,offset-5)));
        if(offset+rows.Length<file.ChunkCount)nav.Add(Button(c,"Next passages",()=>ReadFile(c,file,offset+5)));
        items.Add(new("Navigation",$"{file.ChunkCount} passages",nav.ToArray()));
        Show(c,"File passages",$"{file.Filename} · v{file.Version} · quoted text only",items);
    }
    private static string Locator(Passage p)=>p.Pdf is {} pdf?$"Page {pdf.Page} · passage {p.Ordinal}":$"Lines {p.LineStart}–{p.LineEnd} · passage {p.Ordinal}";

    internal Task DropAsync(string path)=>Busy || app.Page!=Page.Documents?Task.CompletedTask:
        Start("documents",app.Mind.State?.ScopeId,c=>PreviewFile(c,null,path));

    private Task ChooseFile(ReviewSession c,Guid? source)
    {
        string? path;
        if(app.Fixture!=null)path=FixtureFile?.Invoke();
        else
        {
            var picker=new OpenFileDialog{Filter="Text and Markdown|*.txt;*.md;*.markdown"+(c.Api.CanPdf?"|Text PDF|*.pdf":""),DereferenceLinks=false};
            path=picker.ShowDialog()==true?picker.FileName:null;
        }
        if(string.IsNullOrEmpty(path)){Clear();return Task.CompletedTask;}
        return Live(c)?PreviewFile(c,source,path):Task.CompletedTask;
    }

    internal static ImportPlan ReadLocal(string path,Guid? source,bool pdf)
    {
        var ext=Path.GetExtension(path).ToLowerInvariant();
        var media=ext switch {".txt"=>"text/plain",".md" or ".markdown"=>"text/markdown",".pdf" when pdf=>"application/pdf",
            _=>throw new InvalidDataException()};
        var name=Path.GetFileName(TermFile.Local(path,true,ext));
        if(name.Contains("..",StringComparison.Ordinal)||name.Length>120||Encoding.UTF8.GetByteCount(name)>240)
            throw new InvalidDataException();
        using var file=File.OpenRead(path);
        if(file.Length is <=0 or >262144)throw new InvalidDataException();
        var bytes=new byte[file.Length];
        file.ReadExactly(bytes);
        if(media=="application/pdf")
        {
            if(!bytes.AsSpan().StartsWith("%PDF-"u8))throw new InvalidDataException();
        }
        else if(new UTF8Encoding(false,true).GetString(bytes).Contains('\0'))throw new InvalidDataException();
        return new(Guid.NewGuid(),source??Guid.NewGuid(),name,media,bytes);
    }

    private async Task PreviewFile(ReviewSession c,Guid? source,string path)
    {
        var shelf=await c.Api.ShelfAsync(c.State,c.Scope,c.Stop);
        if(!Live(c))return;
        ImportPlan plan;
        try {plan=await Task.Run(()=>ReadLocal(path,source,c.Api.CanPdf),c.Stop);}
        catch(Exception ex) when(ex is IOException or InvalidDataException or UnauthorizedAccessException or ArgumentException or NotSupportedException)
        {
            Show(c,"Cannot import","Use a local UTF-8 text or Markdown file up to 256 KiB. "+
                (c.Api.CanPdf?"Only unprotected text PDFs up to 16 pages are supported.":"This server has no PDF parser."),[]);
            return;
        }
        if(!Live(c))return;
        c.Stop.Register(()=>Array.Clear(plan.Bytes));
        string label="New file";
        if(source.HasValue)
        {
            var versions=await c.Api.DocumentsAsync(c.Scope,c.Stop,source);
            if(versions.Length>=shelf.MaxVersions||versions.Length==0)throw new AdaException(Failure.Changed);
            label="New version of "+versions.MaxBy(x=>x.Version)!.Filename;
        }
        var room=shelf.FreeFiles>0 && shelf.FreeBytes>=plan.Bytes.Length;
        Show(c,"Review import",SpaceName(c)+" · "+Room(shelf),[
            new(label,plan.Filename+$" · {plan.Bytes.Length:N0} bytes. "+(room?"ADA will store the original and extracted text.":"There is not enough space."),
                room?[Button(c,"Confirm import",()=>SendFile(c,plan,false))]:[])]);
    }

    private async Task SendFile(ReviewSession c,ImportPlan plan,bool status)
    {
        Import? row;
        try
        {
            row=status?await c.Api.FileStatusAsync(c.Scope,plan,c.Stop):await c.Api.UploadAsync(c.State,c.Scope,plan,c.Stop);
        }
        catch(AdaException ex) when(ex.Failure is Failure.Uncertain or Failure.Server)
        {
            Show(c,"Upload uncertain",plan.Filename,[new("Check before retrying","No additional upload was sent.",
                Button(c,"Check status",()=>SendFile(c,plan,true)))]);
            return;
        }
        if(row==null)
        {
            Show(c,"No receipt found",plan.Filename,[new("Retry the same upload","The original ID will be reused.",
                Button(c,"Retry upload",()=>SendFile(c,plan,false)))]);
            return;
        }
        Show(c,"Import receipt",SpaceName(c),[new($"v{row.Version} · {row.Filename}",row.State+" · "+row.Id.ToString("D"),
            Button(c,"View versions",()=>Versions(c,row.SourceId)),Button(c,"Check status",()=>SendFile(c,plan,true)))]);
    }

    private (ReviewSession View, Guid Operation)? removingFile;

    internal void LibraryChanged(ChatChange change)
    {
        // Wipe the preview on every removal. Only this operation can continue
        // reading the refreshed list, with the original session and scope.
        if (removingFile is { } pending && change.OperationId == pending.Operation &&
            Busy && Live(pending.View))
        {
            Show(pending.View,"Checking removal","Refreshing the document list.",[]);
            return;
        }
        Clear();
    }

    private async Task ReviewDocumentRemoval(ReviewSession c,Guid source)
    {
        var operationId=Guid.NewGuid();
        var review=await c.Api.LibraryAsync<FileRemoval>("preview",new{operationId,documentId=source},c.Stop);
        if(review.OperationId!=operationId || review.Token==Guid.Empty || review.Ids.Length!=0 || review.DocumentVersions.Length==0 ||
            !review.DocumentVersions.Any(v=>v.SourceId==source))throw new AdaException(Failure.Changed);
        var sources=review.DocumentVersions.Select(v=>v.SourceId).ToHashSet();
        var rows=review.DocumentVersions.Select(v=>new PanelItem(v.Filename,"Remove version "+v.Version)).ToList();
        if(sources.Count>1)rows.Insert(0,new("Remove the whole book",$"All {sources.Count} uploaded parts, their versions and linked readings will be removed together."));
        if(review.Blockers.Length!=0)
            rows.Add(new("Resolve linked items first",string.Join(", ",review.Blockers.Select(x=>x.Replace('_',' ')))));
        else rows.Add(new("Permanent removal","Remove all versions and the listed ADA records. The original file on your computer is unchanged.",
            Button(c,"Confirm removal",async ()=>{
                await c.Api.ShelfAsync(c.State,c.Scope,c.Stop);
                removingFile=(c,operationId);
                try
                {
                    FileReceipt receipt;
                    try { receipt=await c.Api.LibraryAsync<FileReceipt>("confirm",new{operationId,review.Token},c.Stop); }
                    catch(AdaException error) when(error.Code=="owner_operation_in_progress")
                    {
                        if(Live(c))app.Notice="A request is still active. Wait for it to finish and confirm removal again.";
                        return;
                    }
                    if(receipt.OperationId!=operationId || receipt.Sequence<1 ||
                        receipt.Documents.Length!=sources.Count || !sources.SetEquals(receipt.Documents))
                        throw new AdaException(Failure.Changed);
                    if(!Live(c))return;
                    Show(c,"Checking removal","Synchronizing the removal receipt.",[]);
                    await app.Chat.SyncRemovedAsync(c.Api);
                    if(!Live(c))return;
                    if(!app.Chat.RemovalSynced(receipt.Sequence))throw new AdaException(Failure.Changed);
                    await MyFiles(c,sources);
                    if(Live(c))app.Notice=$"Removal complete · receipt {receipt.Sequence}";
                }
                finally
                {
                    if(removingFile?.Operation==operationId)removingFile=null;
                }
            })));
        Show(c,"Review file removal",SpaceName(c)+" · "+string.Join(" · ",review.Counts.OrderBy(x=>x.Key).Select(x=>$"{x.Value} {x.Key.Replace('_',' ')}")),rows);
    }
}
