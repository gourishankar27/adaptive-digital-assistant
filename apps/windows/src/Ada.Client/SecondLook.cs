namespace Ada.Client;

public sealed record ReviewReference(Guid VersionId, Guid RequestId, string Quote, string Date, string Timezone);
public sealed record Assessment(string ClaimType, string Verdict, string Basis, string Limitation,
    string Recommendation, string Change, ReviewReference[] References, bool Assisted);

public sealed record ReadingResult(string Result, string? Text=null);

public sealed partial class AdaApi
{
    public async Task<ReadingResult> ReadTurnAsync(FeatureState state, Guid id, Guid operation, CancellationToken token)
    {
        if (state.Epoch != session.Owner?.DataEpoch || state.ScopeId is not Guid scope)
            throw new AdaException(Failure.Changed);
        var body = new { OperationId = operation, state.Epoch, ExpectedRevision = state.Revision };
        var read = await session.SendAsync<ReadingResult>(HttpMethod.Post,
            $"v1/requests/{id:D}/reading?scope_id={scope:D}",body,token,TimeSpan.FromSeconds(48));
        if (read.Result is not ("challenge" or "quiet" or "none" or "idea" or "unavailable") ||
            (read.Result == "challenge" && read.Text is not { Length: > 0 and <= 880 }))
            throw new AdaException(Failure.Unexpected);
        return read;
    }
    public async Task<Assessment> SecondLookAsync(FeatureState state, Guid id, bool simulation,
        bool smallBudget, CancellationToken token)
    {
        if (state.Epoch != session.Owner?.DataEpoch || state.ScopeId is null ||
            !state.Features.Any(f => f.Feature == "honest_friend" && f.Effective))
            throw new AdaException(Failure.Changed);
        var data = new { OperationId = Guid.NewGuid(), state.ScopeId, state.Epoch, ExpectedRevision = state.Revision,
            Simulation = simulation, SmallBudget = smallBudget };
        var reply = await session.SendAsync<Assessment>(HttpMethod.Post, $"v1/requests/{id:D}/second-look", data, token)
            .ConfigureAwait(false);
        if (reply.References is null || reply.References.Length > 1 ||
            reply.References.Any(r => r is null || r.RequestId != id || r.VersionId == Guid.Empty || r.Quote?.Length > 960) ||
            reply.Verdict is not ("agree" or "challenge" or "uncertain" or "preference" or "listen" or "goodbye") ||
            (reply.Verdict is "agree" or "challenge" && reply.References.Length != 1) ||
            string.IsNullOrEmpty(reply.Basis) || reply.Basis.Length > 1200) throw new AdaException(Failure.Unexpected);
        return reply;
    }
}
