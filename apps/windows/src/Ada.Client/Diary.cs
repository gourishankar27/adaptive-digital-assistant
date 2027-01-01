namespace Ada.Client;

public sealed record DayLine(Guid Source,string Kind,long At,string Text);
public sealed record DayFileChange(Guid OperationId,long ExpectedEpoch,long ExpectedSequence,int ExpectedRevision,
    Guid EntryId,string Day,string Text,string Label,string Action);
public sealed record DayFile(DayFileChange Change,long IssuedAt,string PreviewHash,string Destination,string Content,string Warning);
public sealed record DiaryDay(string Day,string Today,string Zone,Guid Stamp,string State,DayLine[] Lines,bool Edited,
    bool Changed,string Note,int Count,bool Sampled,string Original,string OriginalId,Guid? Preview,DayLine[] Proposal,DayFile? File,string Saved,string[] Dates);
public sealed partial class AdaApi
{
    public async Task<DiaryDay> DayAsync(Guid sid,CancellationToken stop,string? day=null)
    {
        var path=$"v1/scopes/{sid:D}/days"+(day==null?"":"?day="+Uri.EscapeDataString(day));
        var result=await session.SendAsync<DiaryDay>(HttpMethod.Get,path,null,stop).ConfigureAwait(false);
        Check(result.Day==(day??result.Today) && result.Lines is {Length:<=60} && result.Stamp!=Guid.Empty);
        return result;
    }

    public async Task<DiaryDay> DayActionAsync(Guid sid,FeatureState consent,DiaryDay day,string action,CancellationToken stop,
        Guid? source=null,string text="")
    {
        var body=new {OperationId=Guid.NewGuid(),ExpectedRevision=consent.Revision,consent.Epoch,
            day.Day,day.Stamp,Action=action,Source=source,Text=text,day.Preview,day.File};
        var result=await session.SendAsync<DiaryDay>(HttpMethod.Post,$"v1/scopes/{sid:D}/days",body,stop).ConfigureAwait(false);
        Check(result.Day==day.Day && result.Stamp!=Guid.Empty);
        return result;
    }

    public async Task<JournalReceipt> JournalReceiptAsync(Guid sid,Guid op,CancellationToken stop)
    {
        var receipt=await session.SendAsync<JournalReceipt>(HttpMethod.Get,$"v1/scopes/{sid:D}/journal/receipts/{op:D}",null,stop).ConfigureAwait(false);
        Check(receipt.OperationId==op);
        return receipt;
    }
}
