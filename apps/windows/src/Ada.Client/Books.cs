namespace Ada.Client;

public record BookSpec(int Chapter,int Offset,int Size,string Digest);
public record BookPart(int Chapter,int Offset,int Size,string Digest,Guid Upload,Guid Source,Guid? Version,string State)
{
    public BookSpec Spec()=>new(Chapter,Offset,Size,Digest);
}
public record BookAttribution(Guid Id,int Chapter,Guid Document,int Ordinal,int Start,int End,string Quote,string Speaker,
    string Layer,string Vantage,string Observation,string Interpretation,Guid? Correction,bool Withdrawn);
public record Volume(Guid Id,Guid Stamp,string Title,int Boundary,string Status,BookPart[] Parts,BookAttribution[] Findings);
public record Volumes(Volume[] Items);

public sealed partial class AdaApi
{
    private static Volume VerifyBook(Volume v)
    {
        if(v.Id==Guid.Empty || v.Stamp==Guid.Empty || v.Status is not ("partial" or "published" or "stale") ||
            v.Parts.Length is <1 or >100 || v.Boundary<0 || v.Boundary>v.Parts[^1].Chapter ||
            v.Parts.Select(x=>x.Source).Distinct().Count()!=v.Parts.Length ||
            v.Findings.Any(f=>f.Chapter<1 || f.Chapter>v.Boundary || f.Ordinal<1 ||
                !v.Parts.Any(p=>p.Chapter==f.Chapter && p.Version==f.Document)))
            throw new AdaException(Failure.Changed);
        int offset=0,chapter=0;
        foreach(var p in v.Parts)
        {
            if(p.Offset!=offset || (p.Chapter!=chapter && p.Chapter!=chapter+1) || p.Size is <1 or >=204800 ||
                p.Digest.Length!=64 || p.State is not ("ready" or "missing" or "processing" or "failed") ||
                p.State=="ready" && p.Version==null)throw new AdaException(Failure.Changed);
            offset+=p.Size;
            chapter=p.Chapter;
        }
        return v;
    }

    public async Task<Volume[]> BooksAsync(FeatureState state,Guid sid,CancellationToken ct)
    {
        CheckAccess(state,sid);
        var found=await session.SendAsync<Volumes>(HttpMethod.Get,$"v1/scopes/{sid:D}/books",null,ct);
        return found.Items.Select(VerifyBook).ToArray();
    }

    public async Task<Volume> BookAsync(FeatureState state,Guid sid,CancellationToken ct,string action,
        Volume? book=null,string? title=null,BookSpec[]? parts=null,int? index=null,string? text=null,int? chapter=null,string? query=null)
    {
        CheckAccess(state,sid);
        var v=await session.SendAsync<Volume>(HttpMethod.Post,$"v1/scopes/{sid:D}/books",
            new{operationId=Guid.NewGuid(),expectedRevision=state.Revision,state.Epoch,action,bookId=book?.Id,stamp=book?.Stamp,
                title,parts=parts??[],index,text,chapter,query},ct,TimeSpan.FromSeconds(60));
        if(book!=null && book.Id!=v.Id)throw new AdaException(Failure.Changed);
        if(action=="discard" && v.Status=="removed")return v;
        if(!(parts??book!.Parts.Select(p=>p.Spec()).ToArray()).SequenceEqual(v.Parts.Select(p=>p.Spec())))
            throw new AdaException(Failure.Changed);
        return VerifyBook(v);
    }
}
