namespace Ada.Client;

public sealed partial class AdaApi
{
    private sealed record NoteReceipt(Guid Id,Guid ScopeId,Guid SourceId,int Version,string Content,string TrustClass);
    public async Task<Guid> SaveNoteAsync(Guid scope,Guid operation,string text,CancellationToken stop)
    {
        var saved=await session.SendAsync<NoteReceipt>(HttpMethod.Post,$"v1/scopes/{scope:D}/notes",
            new { SourceId=operation,Content=text },stop).ConfigureAwait(false);
        if(saved.Id==Guid.Empty || saved.ScopeId!=scope || saved.SourceId!=operation || saved.Version!=1 ||
            saved.Content!=text || saved.TrustClass!="user_explicit")throw new AdaException(Failure.Uncertain);
        return saved.Id;
    }
    private sealed record QuietReceipt(Guid ScopeId,long Epoch,int Revision,long Until);

    public async Task<long> QuietWindowAsync(ModePanel mode,int minutes,CancellationToken stop)
    {
        var receipt=await session.SendAsync<QuietReceipt>(HttpMethod.Post,$"v1/scopes/{mode.ScopeId:D}/outreach/quiet",
            new {OperationId=Guid.NewGuid(),ExpectedEpoch=mode.Epoch,ExpectedRevision=mode.Revision,Minutes=minutes},stop);
        Check(receipt.ScopeId==mode.ScopeId && receipt.Epoch==mode.Epoch && receipt.Revision==mode.Revision+1 &&
              (minutes==0 ? receipt.Until==0 : receipt.Until>0));
        return receipt.Until;
    }

    public async Task<string[]> RecentNotesAsync(Guid scope,CancellationToken stop)
    {
        var notes=await session.SendAsync<NoteReceipt[]>(HttpMethod.Get,$"v1/scopes/{scope:D}/notes",null,stop);
        Check(notes.Length<=20 && notes.All(n=>n!=null && n.Id!=Guid.Empty && n.ScopeId==scope &&
              n.SourceId!=Guid.Empty && n.Version>0 && n.TrustClass=="user_explicit" && !string.IsNullOrEmpty(n.Content)));
        return notes.Select(n=>n.Content).ToArray();
    }
    public async Task<ModePanel> QuietAsync(ModePanel m,bool quiet,CancellationToken stop)=>
        CheckMode(await session.SendAsync<ModePanel>(HttpMethod.Put,$"v1/scopes/{m.ScopeId:D}/outreach/mode",
            new ModeChange(Guid.NewGuid(),m.Epoch,m.Revision,m.Selected,m.Zone,m.QuietStart,m.QuietEnd,
                m.Enabled,quiet,m.Speech,m.Notices),stop).ConfigureAwait(false),m.ScopeId);
}
