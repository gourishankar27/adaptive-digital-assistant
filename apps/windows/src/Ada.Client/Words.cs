namespace Ada.Client;

public sealed record Spelling(Guid Id, string Heard, string Intended, string Context, bool Active, Guid SourceId)
{
    public string Label => $"{Heard} → {Intended}" + (Context == "" ? "" : $" · next to “{Context}”") +
        (Active ? "" : " · declined");
}
public sealed record WordList(Guid ScopeId, Guid Collection, long Revision, long Epoch, Spelling[] Items);
public sealed record Correction(string Heard, string Intended, string Context, int Start, Guid? SourceId = null);

public sealed partial class AdaApi
{
    public async Task<WordList> WordsAsync(Guid scope, CancellationToken ct)
    {
        var book = await session.SendAsync<WordList>(HttpMethod.Get, $"v1/scopes/{scope:D}/words", null, ct);
        if (book.ScopeId != scope || book.Epoch != session.Owner?.DataEpoch || book.Collection == Guid.Empty ||
            book.Items is not { Length: <= 300 } || book.Items.Any(x => x == null || string.IsNullOrEmpty(x.Heard) ||
                string.IsNullOrEmpty(x.Intended) || x.Context == null || x.SourceId == Guid.Empty))
            throw new AdaException(Failure.Unexpected);
        return book;
    }

    public async Task ChangeWordAsync(WordList book, string action, Guid operation, Correction? repair, Guid? id, CancellationToken ct)
    {
        var result = await session.SendAsync<FeatureReceipt>(HttpMethod.Put, $"v1/scopes/{book.ScopeId:D}/words",
            new { OperationId = operation, ExpectedRevision = book.Revision, book.Epoch, book.Collection, action, id,
                Heard = repair?.Heard ?? "", Intended = repair?.Intended ?? "", Context = repair?.Context ?? "",
                Start = repair?.Start ?? 0, SourceId = repair?.SourceId }, ct);
        if (result.OperationId != operation || result.Revision < 1) throw new AdaException(Failure.Unexpected);
    }
}
