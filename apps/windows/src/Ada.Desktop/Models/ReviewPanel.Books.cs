using Ada.Client;
using Ada.Desktop.Shell;
using Microsoft.Win32;
using System.IO;
using System.Xml;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private async Task Books(ReviewSession c)
    {
        var list=await c.Api.BooksAsync(c.State,c.Scope,c.Stop);
        var items=list.Select(v=>new PanelItem(v.Title,BookStatus(v),Button(c,"Open book",()=>InspectBook(c,v)))).ToList();
        if(list.Length==0)items.Add(new("No books yet","Select Import book to see chapters and storage before uploading."));
        Show(c,"Books",SpaceName(c)+" · Later chapters stay unavailable until you advance.",items);
        Watch(c,async ()=>(await c.Api.BooksAsync(c.State,c.Scope,c.Stop)).Select(x=>(x.Stamp,x.Status))
            .SequenceEqual(list.Select(x=>(x.Stamp,x.Status))));
    }

    private static string BookStatus(Volume v)=>v.Status switch
    {
        "stale"=>"A part changed. Reading and notes are unavailable. Review removal and import a fresh copy.",
        "partial"=>$"{v.Parts.Count(p=>p.State=="ready")} of {v.Parts.Length} parts received · not published",
        _=>$"Through chapter {v.Boundary} of {v.Parts[^1].Chapter} · {v.Findings.Length} cited {(v.Findings.Length==1?"note":"notes")}"
    };

    private async Task PickBook(ReviewSession c,Volume? resume)
    {
        string? path;
        if(app.Fixture!=null)path=FixtureFile?.Invoke();
        else
        {
            var picker=new OpenFileDialog{Filter="Local text books|*.txt;*.md;*.markdown;*.epub",DereferenceLinks=false};
            path=picker.ShowDialog()==true?picker.FileName:null;
        }
        if(string.IsNullOrEmpty(path)){Clear();return;}
        if(!Live(c))return;
        BookUpload file;
        try {file=await Task.Run(()=>BookImporter.Read(path),c.Stop);}
        catch(Exception ex) when(ex is IOException or UnauthorizedAccessException or InvalidDataException or ArgumentException or
            XmlException or NotSupportedException or OverflowException)
        {
            Show(c,"Cannot open book","No upload was sent.",[new("Use a local text edition",
                "UTF-8 text, Markdown or an unprotected text-only EPUB. Up to 20 MiB expanded and 100 parts. Mixed media, active content and unsafe archives are refused.")]);
            return;
        }
        var shelf=await c.Api.ShelfAsync(c.State,c.Scope,c.Stop);
        var list=await c.Api.BooksAsync(c.State,c.Scope,c.Stop);
        bool Matches(Volume v)=>v.Parts.Select(p=>p.Spec()).SequenceEqual(file.Parts);
        if(resume!=null && (!Matches(resume) || !list.Any(v=>v.Id==resume.Id && v.Stamp==resume.Stamp && v.Status=="partial")))
        {
            Show(c,"Different edition","Choose the original file to resume.",[new(resume.Title,"The reading order or part hashes differ.",Button(c,"Books",()=>Books(c)))]);
            return;
        }
        var target=list.FirstOrDefault(v=>resume==null?Matches(v):resume.Id==v.Id);
        if(target!=null && target.Status!="partial"){await InspectBook(c,target);return;}
        var needed=file.Parts.Where((p,i)=>target==null || target.Parts[i].State=="missing").ToArray();
        bool room=needed.Length<=shelf.FreeFiles && needed.Sum(t=>t.Size)<=shelf.FreeBytes &&
            file.Parts.All(t=>t.Size<=shelf.MaxUpload) && shelf.MaxVersions>0 && target?.Parts.Any(p=>p.State=="failed")!=true;
        List<PanelItem> rows=[new(file.Title,$"{needed.Length} new uploads · {needed.Sum(x=>x.Size):N0} bytes · first chapter only on publication. "+
            "Front matter stays outside study. All projected text is stored in this space. Keep the local original to resume.")];
        rows.AddRange(file.Parts.GroupBy(x=>x.Chapter).Select(g=>new PanelItem(g.Key==0?"Front matter":"Chapter "+g.Key,
            $"{g.Count()} part(s) · byte offset {g.First().Offset:N0} · {g.Sum(x=>x.Size):N0} bytes")));
        rows.Add(room?new("Review complete","This imports the text above in order. ADA will check each part before publication.",
            Button(c,target==null?"Import and publish":"Resume and publish",()=>UploadBook(c,file,target))):
            new("Cannot complete import","Check storage or remove failed parts from Books.",Button(c,"Books",()=>Books(c))));
        Show(c,"Review book",SpaceName(c)+" · "+Room(shelf),rows);
    }

    private async Task UploadBook(ReviewSession c,BookUpload data,Volume? target)
    {
        Watch(c,()=>Task.FromResult(true));
        try
        {
            target??=await c.Api.BookAsync(c.State,c.Scope,c.Stop,"prepare",title:data.Title,parts:data.Parts);
            for(int i=0;i<target.Parts.Length;i++)
            {
                if(target.Parts[i].State=="ready")continue;
                if(!Live(c))return;
                Show(c,"Importing book",target.Title,[new($"Part {i+1} of {target.Parts.Length}","Close to interrupt. Resume from Books with this edition.")]);
                target=await c.Api.BookAsync(c.State,c.Scope,c.Stop,"part",target,index:i,text:data.Text[i]);
            }
            if(Live(c))await InspectBook(c,await c.Api.BookAsync(c.State,c.Scope,c.Stop,"publish",target,chapter:1));
        }
        catch(AdaException ex) when(ex.Failure is Failure.Uncertain or Failure.Server || ex.Code is "book_quota" or "book_incomplete")
        {
            Show(c,"Check book status","No automatic retry.",[new(data.Title,"Open Books and check received parts and capacity before resuming.",
                Button(c,"Check books",()=>Books(c)))]);
        }
    }

    private Task InspectBook(ReviewSession c,Volume v)
    {
        List<PanelItem> rows=[];
        List<PanelButton> actions=[Button(c,"All books",()=>Books(c))];
        if(v.Status=="published")
        {
            actions.Add(Button(c,"Ask about the book",async ()=>{
                if(string.IsNullOrWhiteSpace(Input)||Input.Length>240){app.Notice="Ask a question with a specific name or term in up to 240 characters.";return;}
                try {await InspectBook(c,await c.Api.BookAsync(c.State,c.Scope,c.Stop,"question",v,query:Input));}
                catch(AdaException ex) when(ex.Code is "not_read_yet" or "book_terms")
                {if(Live(c))app.Notice="I haven't found that in the available chapters. Try a specific name or term.";}
            }));
            if(v.Boundary<v.Parts[^1].Chapter)
                actions.Add(Button(c,"Allow chapter "+(v.Boundary+1),async ()=>await InspectBook(c,
                    await c.Api.BookAsync(c.State,c.Scope,c.Stop,"advance",v,chapter:v.Boundary+1))));
        }
        else if(v.Status=="partial")actions.Add(Button(c,"Resume book",()=>PickBook(c,v)));
        rows.Add(new(v.Title,BookStatus(v),actions.ToArray()));
        foreach(var n in v.Findings)
        {
            var part=v.Parts.Single(p=>p.Version==n.Document);
            string status=n.Withdrawn?"Withdrawn · ":n.Correction!=null?"Revises an earlier reading · ":"";
            rows.Add(new($"{status}Chapter {n.Chapter} · {n.Speaker} · {n.Layer} · {n.Vantage}",
                $"“{n.Quote}”\nObservation — {n.Observation}\nInterpretation — {n.Interpretation}\nPassage {n.Ordinal}, characters {n.Start}–{n.End}",
                Button(c,"Verify passage",async ()=>{
                    var docs=await c.Api.DocumentsAsync(c.Scope,c.Stop,part.Source);
                    if(docs.MaxBy(x=>x.Version) is not {} doc || doc.SourceVersionId!=n.Document)throw new AdaException(Failure.Changed);
                    await ReadFile(c,doc,n.Ordinal-1);
                })));
        }
        var uploaded=v.Parts.FirstOrDefault(p=>p.State!="missing");
        if(uploaded!=null && c.Api.CanRemoveFile)
            rows.Add(new("Manage this edition","Review every uploaded part and linked record before removal.",
                Button(c,"Review book removal",()=>ReviewDocumentRemoval(c,uploaded.Source))));
        else if(uploaded==null)rows.Add(new("Empty import","Discard the manifest and part reservations.",
            Button(c,"Confirm discard",async ()=>{await c.Api.BookAsync(c.State,c.Scope,c.Stop,"discard",v);await Books(c);})));
        Show(c,"Reading boundary",SpaceName(c)+" · Generated observations and interpretations need verification.",rows,
            v.Status=="published"?"Question for the available chapters":"");
        Watch(c,async ()=>(await c.Api.BooksAsync(c.State,c.Scope,c.Stop)).Any(x=>x.Stamp==v.Stamp && x.Status==v.Status && x.Findings.Length==v.Findings.Length));
        return Task.CompletedTask;
    }
}
