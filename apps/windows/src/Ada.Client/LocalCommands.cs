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
    public async Task<ModePanel> QuietAsync(ModePanel m,bool quiet,CancellationToken stop)=>
        CheckMode(await session.SendAsync<ModePanel>(HttpMethod.Put,$"v1/scopes/{m.ScopeId:D}/outreach/mode",
            new ModeChange(Guid.NewGuid(),m.Epoch,m.Revision,m.Selected,m.Zone,m.QuietStart,m.QuietEnd,
                m.Enabled,quiet,m.Speech,m.Notices),stop).ConfigureAwait(false),m.ScopeId);
}
