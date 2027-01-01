namespace Ada.Client;

public record MonthsReport(Guid ScopeId,int Seed,int ElapsedMs,string Digest,Dictionary<string,int> Counts,
    string[] Days,bool Passed,string? Failure,int? Day);

public sealed partial class AdaApi
{
    public async Task<MonthsReport> MonthsAsync(FeatureState state,Guid sid,int seed,CancellationToken stop)
    {
        CheckAccess(state,sid);
        var report=await session.SendAsync<MonthsReport>(HttpMethod.Post,$"v1/scopes/{sid:D}/workshop/months",
            new {operationId=Guid.NewGuid(),epoch=state.Epoch,expectedRevision=state.Revision,action="simulate",
                scenario="life-v1",seed},stop,TimeSpan.FromMinutes(5));
        if(report.ScopeId!=sid || report.Seed!=seed || report.Digest?.Length!=64 || report.ElapsedMs<0 ||
            report.Days is null || report.Days.Length>90 || report.Days.Any(string.IsNullOrEmpty) ||
            report.Counts is null || report.Counts.Values.Any(v=>v<0) ||
            report.Counts.GetValueOrDefault("days") is <1 or >90 ||
            report.Passed && (report.Day!=null || report.Failure!=null || report.Counts["days"]!=90 ||
                report.Counts.GetValueOrDefault("jobs")!=120 || report.Counts.GetValueOrDefault("queued",-1)!=0) ||
            !report.Passed && (report.Day is null or <1 or >90 || string.IsNullOrEmpty(report.Failure)))
            throw new AdaException(Failure.Changed);
        return report;
    }
}
