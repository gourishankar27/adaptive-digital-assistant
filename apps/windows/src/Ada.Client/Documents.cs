using System.Security.Cryptography;

namespace Ada.Client;

internal sealed record DocumentBytes(byte[] Bytes,string Media);
public sealed record Shelf(Guid ScopeId,long Epoch,long Revision,int FreeFiles,int FreeBytes,int MaxUpload,int MaxVersions,int PdfPages,bool Removal);
public sealed record ImportPlan(Guid Id,Guid SourceId,string Filename,string Media,byte[] Bytes);
public sealed record Import(Guid Id,Guid SourceId,Guid ScopeId,Guid SourceVersionId,int Version,string Filename,string MediaType,int RawSize,
    string RawHash,string State,long AvailableFrom,long? AvailableTo,string TrustClass,int ChunkCount,string? ErrorCode);
public sealed record PdfPlace(int Page);
public sealed record Passage(Guid Id,Guid SourceVersionId,Guid ScopeId,int Ordinal,string Quote,int LineStart,int LineEnd,PdfPlace? Pdf,string QuoteHash="");
public sealed record Explanation(Guid VersionId,int Ordinal,string Answer,string Quote);
public sealed record ImportLabel(Guid SourceId,string Filename,int Version);
public sealed record FileRemoval(Guid OperationId,Guid Token,ImportLabel[] DocumentVersions,string[] Blockers,Dictionary<string,int> Counts,Guid[] Ids);
public sealed record FileReceipt(Guid OperationId,Guid[] Documents,long Sequence);
public sealed record PublicCall(Guid Id,string Kind,string Url,string Recipient,string Disclosure,string PreviewHash,long ExpiresAt,int MaxBytes,
    int DeadlineSeconds,string Method,Dictionary<string,string> Headers);
public sealed record PublicHit(string Title,string Url,string Snippet);
public sealed record WebReceipt(Guid Id,string State,string? RedirectUrl,PublicHit[] Snippets);
public sealed record WebStep(PublicCall Preview,string Status,WebReceipt? Receipt);
public sealed record WebEvidence(string Quote);
public sealed record WebSource(Guid ReceiptId,string Label,string FinalUrl,long RetrievedAt,WebEvidence Evidence);
public sealed record WebPage(WebSource Citation,string Text);
public sealed record ResearchRun(Guid Id,Guid ScopeId,Guid ConversationId,string Question,string State,WebStep[] Calls,
    string? Response,WebSource[] Citations,int RemainingCalls,string[] CitationWarnings);

public sealed partial class AdaApi
{
    public bool CanPdf=>Session.Capabilities.PdfIngestion=="ada-text-pdf-v1";
    public bool CanResearch=>Session.Capabilities.WebResearch=="ada-web-research-v1";
    public bool CanRemoveFile=>HasLibrary && Session.Capabilities.SpaceManagement;
    public async Task<Shelf> ShelfAsync(FeatureState state,Guid sid,CancellationToken ct)
    {
        CheckAccess(state,sid);
        var s=await session.SendAsync<Shelf>(HttpMethod.Get,$"v1/scopes/{sid:D}/reading",null,ct);
        if(s.ScopeId!=sid || s.Revision!=state.Revision || s.Epoch!=state.Epoch || s.FreeFiles is <0 or >100 ||
            s.FreeBytes is <0 or >10485760 || s.MaxUpload is <1 or >262144 || s.MaxVersions is <1 or >20 || s.PdfPages is <1 or >16)
            throw new AdaException(Failure.Changed);
        return s;
    }
    private static Import CheckFile(Import file,Guid sid,Guid? source=null)
    {
        if(file==null || file.ScopeId!=sid || source.HasValue && file.SourceId!=source ||
            file.TrustClass!="imported_untrusted" || file.RawSize is <1 or >262144 ||
            file.State is not ("ready" or "processing" or "failed") || file.Version is <1 or >20 || file.ChunkCount is <0 or >512)
            throw new AdaException(Failure.Changed);
        return file;
    }
    public async Task<Import[]> DocumentsAsync(Guid sid,CancellationToken ct,Guid? source=null)
    {
        var path=source.HasValue?$"v1/documents/{source:D}/versions":$"v1/scopes/{sid:D}/document-uploads";
        var rows=await session.SendAsync<Import[]>(HttpMethod.Get,path+"?limit=100",null,ct);
        return rows.Select(r=>CheckFile(r,sid,source)).ToArray();
    }
    public async Task<Import?> FileStatusAsync(Guid sid,ImportPlan plan,CancellationToken ct)
    {
        try
        {
            var row=await session.SendAsync<Import>(HttpMethod.Get,$"v1/document-uploads/{plan.Id:D}",null,ct);
            return ValidateUpload(row,sid,plan);
        }
        catch(AdaException e) when(e.Status==404){return null;}
    }
    private static Import ValidateUpload(Import row,Guid sid,ImportPlan plan)
    {
        CheckFile(row,sid,plan.SourceId);
        if(row.Id!=plan.Id || row.Filename!=plan.Filename || row.RawHash!=Convert.ToHexStringLower(SHA256.HashData(plan.Bytes)))
            throw new AdaException(Failure.Changed);
        return row;
    }
    public async Task<Import> UploadAsync(FeatureState state,Guid sid,ImportPlan plan,CancellationToken ct)
    {
        var shelf=await ShelfAsync(state,sid,ct);
        if(shelf.FreeFiles<1 || plan.Bytes.Length==0 || plan.Bytes.Length>Math.Min(shelf.FreeBytes,shelf.MaxUpload))
            throw new AdaException(Failure.TooLarge);
        string kind=plan.Media switch {
            "application/pdf" when CanPdf=>"pdf-uploads",
            "text/plain" or "text/markdown"=>"uploads",
            _=>throw new AdaException(Failure.Invalid)
        };
        var path=$"v1/scopes/{sid:D}/documents/{kind}/{plan.Id:D}?source_id={plan.SourceId:D}&filename="+Uri.EscapeDataString(plan.Filename);
        var row=await session.SendAsync<Import>(HttpMethod.Post,path,new DocumentBytes(plan.Bytes,plan.Media),ct,TimeSpan.FromSeconds(60));
        return ValidateUpload(row,sid,plan);
    }
    public async Task<Passage[]> PassagesAsync(Import file,int offset,CancellationToken ct)
    {
        var rows=await session.SendAsync<Passage[]>(HttpMethod.Get,$"v1/document-versions/{file.SourceVersionId:D}/chunks?limit=5&offset={offset}",null,ct);
        if(rows.Length>5 || rows.Where((v,i)=>v.ScopeId!=file.ScopeId || v.SourceVersionId!=file.SourceVersionId ||
            v.Ordinal!=offset+i+1 || string.IsNullOrEmpty(v.Quote)).Any())throw new AdaException(Failure.Changed);
        return rows;
    }
    public async Task<Explanation> ExplainAsync(FeatureState s,Passage item,string question,CancellationToken ct)
    {
        CheckAccess(s,item.ScopeId);
        var result=await session.SendAsync<Explanation>(HttpMethod.Post,$"v1/scopes/{item.ScopeId:D}/reading/ask",
            new{expectedRevision=s.Revision,s.Epoch,operationId=Guid.NewGuid(),versionId=item.SourceVersionId,item.Ordinal,question},ct);
        if(result.VersionId!=item.SourceVersionId || result.Ordinal!=item.Ordinal || string.IsNullOrWhiteSpace(result.Quote) ||
            !item.Quote.Contains(result.Quote,StringComparison.Ordinal))throw new AdaException(Failure.Changed);
        return result;
    }
    public async Task<ResearchRun[]> ResearchHistoryAsync(Guid sid,Guid chat,CancellationToken ct)
    {
        var runs=await session.SendAsync<ResearchRun[]>(HttpMethod.Get,$"v1/conversations/{chat:D}/research-runs",null,ct);
        if(!CanResearch || runs.Any(x=>x.ScopeId!=sid || x.ConversationId!=chat)) throw new AdaException(Failure.Changed);
        return runs;
    }
    public async Task<ResearchRun> ResearchAsync(FeatureState s,Guid sid,Guid chat,Guid id,string action,object? body,CancellationToken ct)
    {
        if(!CanResearch || action is not ("create" or "calls" or "approve" or "cancel" or "answer" or "refresh"))
            throw new AdaException(Failure.Invalid);
        await ShelfAsync(s,sid,ct);
        var path=action=="create"?$"v1/conversations/{chat:D}/research-runs":$"v1/research-runs/{id:D}"+(action=="refresh"?"":"/"+action);
        var r=await session.SendAsync<ResearchRun>(action=="refresh"?HttpMethod.Get:HttpMethod.Post,path,body,ct,TimeSpan.FromSeconds(60));
        if(r.ScopeId!=sid || r.ConversationId!=chat || r.Id!=id || r.Calls.Length>10) throw new AdaException(Failure.Changed);
        return r;
    }
    public async Task<WebPage> ResearchSourceAsync(ResearchRun run,WebSource source,CancellationToken ct)
    {
        var data=await session.SendAsync<WebPage>(HttpMethod.Get,$"v1/research-runs/{run.Id:D}/sources/{source.ReceiptId:D}",null,ct);
        if(data.Citation.ReceiptId!=source.ReceiptId || !data.Text.Contains(source.Evidence.Quote,StringComparison.Ordinal))
            throw new AdaException(Failure.Changed);
        return data;
    }
    public async Task<Import> SaveResearchAsync(FeatureState state,ResearchRun run,Guid sourceId,Guid uploadId,CancellationToken ct)
    {
        await ShelfAsync(state,run.ScopeId,ct);
        var receipt=await session.SendAsync<Import>(HttpMethod.Post,$"v1/research-runs/{run.Id:D}/save-note",new{sourceId,uploadId},ct);
        return CheckFile(receipt,run.ScopeId,sourceId);
    }
}
