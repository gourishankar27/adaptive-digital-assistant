using System.Text.RegularExpressions;

namespace Ada.Client;

public sealed record AnswerWhy(bool Legacy, int? CaptureMs, int RetrievalMs, int? SelectionMs, int? ProviderMs,
    int? FirstMs, long? ResponseMs, long? OptionalMs, string[] Offered, string[] Cited, int Unknown, int Hidden,
    int Omitted, int HistoryOmitted, bool? Shortened, bool Truncated, string Mode, string[]? Notes = null);

public sealed record BackupTimes(string Code,long? AttemptedAt,long? CompletedAt,long? VerifiedAt,long? CopiedAt,long? RehearsedAt,int Generations);
public sealed record ProbeReading(string Component, string Code, long ObservedAt, BackupTimes? Nightly=null);

public sealed partial class AdaApi
{
    public async Task<AnswerWhy> WhyAnswerAsync(Guid scope, Guid request, CancellationToken stop)
    {
        var info = await session.SendAsync<AnswerWhy>(HttpMethod.Get,
            $"v1/requests/{request:D}/why?scope_id={scope:D}", null, stop).ConfigureAwait(false);
        if (info.Offered == null || info.Cited == null || info.Cited.Except(info.Offered).Any() ||
            info.Offered.Any(s => s == null || !Regex.IsMatch(s, @"\A[MD][0-9]{1,4}\z")))
            throw new AdaException(Failure.Unexpected);
        return info;
    }

    public async Task<ProbeReading> CheckupAsync(FeatureState consent, string component, bool generate, CancellationToken stop)
    {
        if (consent.Epoch != session.Owner?.DataEpoch || consent.ScopeId is not Guid scope ||
            !consent.Features.Any(x => x.Feature == "trace" && x.Effective) || generate && component != "model")
            throw new AdaException(Failure.Changed);
        var body = generate ? new { OperationId = Guid.NewGuid(), consent.ScopeId, consent.Epoch, ExpectedRevision = consent.Revision } : null;
        var path = generate ? "v1/me/checkup/model" : $"v1/me/checkup?scope_id={scope:D}&component={Uri.EscapeDataString(component)}";
        var report = await session.SendAsync<ProbeReading>(generate ? HttpMethod.Post : HttpMethod.Get, path, body, stop)
            .ConfigureAwait(false);
        if (report.Component != component || report.ObservedAt is < 0 or > 253402300799999)
            throw new AdaException(Failure.Unexpected);
        return report;
    }
}
