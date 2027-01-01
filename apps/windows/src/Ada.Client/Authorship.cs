using System.Security.Cryptography;
using System.Text;

namespace Ada.Client;

public sealed record OriginRange(int Start, int End, string Origin);
public sealed record Reading(int Start, int End, string Origin, bool Eligible)
{
    public string Label => Origin switch
    {
        "typed" => "Typed", "reviewed_voice" => "Dictated and reviewed", "dictated" => "Dictated",
        "pasted" => "Pasted", "quoted" => "Quoted", "suggested" => "Inserted by ADA",
        "restored" => "Restored", _ => "Origin unknown"
    };
}

public sealed record Origins(Guid SourceVersionId, Guid RequestId, Reading[] Spans)
{
    public string Explain(Evidence evidence)
    {
        if (SourceVersionId != evidence.SourceVersionId || Spans is null) throw new AdaException(Failure.Unexpected);
        var labels = Spans.Where(s => s.End > evidence.SpanStart && s.Start < evidence.SpanEnd)
            .Select(s => s.Label).Distinct().ToArray();
        return labels.Length == 0 ? "Origin unknown" : string.Join(" · ", labels);
    }
}

public sealed partial class AdaApi
{
    public async Task<Origins> AnnotateAsync(Guid operation, Guid request, Guid conversation, int attempt,
        string sent, OriginRange[] ranges, FeatureState scope, CancellationToken cancel)
    {
        var body = new
        {
            OperationId = operation, ExpectedRevision = scope.Revision, scope.Epoch, scope.ScopeId,
            ConversationId = conversation, Attempt = attempt, Offsets = "unicode_scalar", Spans = ranges,
            ContentHash = Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(sent)))
        };
        var result = await session.SendAsync<Origins>(HttpMethod.Put, $"v1/requests/{request:D}/said-by",
            body, cancel, TimeSpan.FromSeconds(4)).ConfigureAwait(false);
        if (result.RequestId != request || result.Spans is null || result.SourceVersionId == Guid.Empty ||
            !ranges.SequenceEqual(result.Spans.Select(s => new OriginRange(s.Start, s.End, s.Origin))))
            throw new AdaException(Failure.Unexpected);
        return result;
    }

    public Task<Origins> OriginsAsync(Guid key, CancellationToken cancel) =>
        session.SendAsync<Origins>(HttpMethod.Get, $"v1/source-versions/{key:D}/said-by", null, cancel);
}
