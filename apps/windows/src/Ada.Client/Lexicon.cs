namespace Ada.Client;

public sealed record Term(string TermText,string Meaning,string Heard="",string Context="")
{
    public object Fields => new { Term = TermText, Meaning, Heard, Context };
    public string Line => TermText + " · " + Meaning + (Heard == "" ? "" : $" · heard as {Heard}") +
        (Context == "" ? "" : $" · near {Context}");
}

public sealed record Definition(Guid Id, string Term, string Meaning, string Heard, string Context, bool Shared, string Origin, bool Active)
{
    public Term Entry => new(Term,Meaning,Heard,Context);
    public bool Manual => Origin is "editor" or "import" or "chat";
    public string Summary => Entry.Line + $"    ·    {(Shared ? "personal" : "this space")} · {Origin} · {(Active ? "active" : "inactive")}";
    public override string ToString() => Summary;
}

public sealed record TermBook(Guid ScopeId, Guid HomeId, long Epoch, long Revision, Guid Collection, Definition[] Items, bool GlobalEnabled);
public sealed record TermChange(Guid OperationId, string Action, bool Shared, Guid? Id, Term[] Entries);
public sealed record TermResult(Guid? Preview,int Count,int Affected,TermBook? View);
public sealed record Clarification(string? Abbreviation,Guid? DecisionId);

public sealed partial class AdaApi
{
    private static string DictionaryPath(Guid scope) => $"v1/scopes/{scope:D}/dictionary";
    private TermBook ValidateBook(TermBook book,Guid scope)
    {
        if (book.ScopeId!=scope || book.Collection==Guid.Empty || book.Epoch!=session.Owner?.DataEpoch ||
            book.Items is not {Length: <= 1100} || book.Items.Any(v=>v==null || v.Id==Guid.Empty || v.Shared && !book.GlobalEnabled ||
                string.IsNullOrEmpty(v.Term) || string.IsNullOrEmpty(v.Meaning) || v.Heard==null || v.Context==null ||
                v.Origin is not ("editor" or "import" or "chat" or "spelling" or "correction")))
            throw new AdaException(Failure.Unexpected);
        return book;
    }

    public async Task<TermBook> TermsAsync(Guid scope, CancellationToken ct) =>
        ValidateBook(await session.SendAsync<TermBook>(HttpMethod.Get,DictionaryPath(scope),null,ct),scope);

    public async Task<TermResult> PreviewTermsAsync(TermBook before, TermChange change, Guid? approve, CancellationToken ct)
    {
        ValidateBook(before,before.ScopeId);
        var payload = new { change.OperationId, ExpectedRevision = before.Revision, before.Epoch, before.Collection,
            change.Action, change.Shared, change.Id, Entries = change.Entries.Select(v=>v.Fields).ToArray(), approve };
        var result = await session.SendAsync<TermResult>(HttpMethod.Post,DictionaryPath(before.ScopeId),payload,ct);
        if (result.Count!=Math.Max(1,change.Entries.Length) || result.Affected<0 ||
            (approve==null ? result.Preview==null || result.View!=null : result.Preview!=null || result.View==null))
            throw new AdaException(Failure.Unexpected);
        if (result.View!=null) ValidateBook(result.View,before.ScopeId);
        return result;
    }

    public async Task<Clarification> ClarifyAsync(FeatureState state, Guid operationId, Guid requestId,CancellationToken ct)
    {
        if (state.ScopeId is not Guid sid || state.Epoch!=session.Owner?.DataEpoch) throw new AdaException(Failure.Changed);
        var response=await session.SendAsync<Clarification>(HttpMethod.Post,DictionaryPath(sid)+"/clarification",
            new { operationId, requestId, ExpectedRevision=state.Revision,state.Epoch },ct);
        if ((response.Abbreviation==null)!=(response.DecisionId==null) ||
            response.Abbreviation!=null && !System.Text.RegularExpressions.Regex.IsMatch(response.Abbreviation,"^[A-Z]{2,8}$"))
            throw new AdaException(Failure.Unexpected);
        return response;
    }
}
