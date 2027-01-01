namespace Ada.Client;

public sealed record Meaning(Guid Id, string Term, [property: System.Text.Json.Serialization.JsonPropertyName("meaning")] string MeaningText, string Context, string Example,
    Guid SourceId, string State, string Origin, int Correct, int Wrong, Guid? Latest)
{
    public string Label => $"{Term} · {MeaningText}" + (Context == "" ? "" : $" in {Context}");
    public string Statistics => $"{State} · {Origin} · {Correct} helped · {Wrong} misunderstood";
    public bool Proposed => State == "proposed";
    public bool CanRemove => !Proposed;
    public override string ToString() => Label;
    public bool Active => State is "active" or "suspended";
    public bool Paused => State == "paused";
    public bool AnyFeedback => Latest != null;
}
public sealed record MeaningList(Guid ScopeId, long Epoch, long Revision, Guid Collection, Guid? DecisionId,
    Guid? CandidateId, Meaning[] Items);
public sealed record ExpressionValues(string? Verbosity, string? Initiative, string? Formality, string? Humor, string? Cadence);
public sealed record Preference(string TargetKind, Guid TargetId, int Revision, ExpressionValues Values);
public sealed record PreferenceResult(Guid OperationId, Guid TargetId, string Action, Preference Preference);

public sealed partial class AdaApi
{
    public async Task<MeaningList> MeaningsAsync(Guid scope, CancellationToken token, MeaningList? before = null,
        Guid? operation = null, string? action = null, Guid? request = null, Guid? id = null, Guid? feedback = null)
    {
        if (before != null && (before.ScopeId != scope || before.Epoch != session.Owner?.DataEpoch))
            throw new AdaException(Failure.Changed);
        var path = $"v1/scopes/{scope:D}/meaning-rules";
        var body = before == null ? null : new
        {
            OperationId = operation, ExpectedRevision = before.Revision, before.Epoch, before.Collection, action,
            RequestId = request, id, FeedbackId = feedback
        };
        var result = await session.SendAsync<MeaningList>(body == null ? HttpMethod.Get : HttpMethod.Post, path, body, token);
        if (result.ScopeId != scope || result.Epoch != session.Owner?.DataEpoch || result.Collection == Guid.Empty ||
            result.Items is not { Length: <= 300 } || result.Items.Any(x => x == null || x.SourceId == Guid.Empty ||
            string.IsNullOrWhiteSpace(x.Term) || string.IsNullOrWhiteSpace(x.MeaningText) || x.State is not
                ("active" or "proposed" or "declined" or "paused" or "suspended" or "learning_paused")) ||
            result.Items.DistinctBy(x => x.Id).Count() != result.Items.Length ||
            result.CandidateId != null && !result.Items.Any(x => x.Id == result.CandidateId))
            throw new AdaException(Failure.Unexpected);
        return result;
    }

    public async Task<Preference> StyleAsync(Guid conversation, CancellationToken token, Preference? before = null, ExpressionValues? values = null)
    {
        var path = $"v1/preferences/conversation/{conversation:D}";
        bool Correct(Preference? pref) => pref is { TargetKind: "conversation", Values: not null } && pref.TargetId == conversation;
        if (before == null)
        {
            var pref = await session.SendAsync<Preference>(HttpMethod.Get,path,null,token);
            if (!Correct(pref)) throw new AdaException(Failure.Unexpected);
            return pref;
        }
        if (!Correct(before) || values == null) throw new AdaException(Failure.Changed);
        var op = Guid.NewGuid();
        var result = await session.SendAsync<PreferenceResult>(HttpMethod.Post,path,
            new { OperationId = op, ExpectedRevision = before.Revision, values }, token);
        if (result.OperationId != op || result.Action != "preferences" || result.TargetId != conversation ||
            !Correct(result.Preference) || result.Preference.Values != values) throw new AdaException(Failure.Unexpected);
        return result.Preference;
    }
}
