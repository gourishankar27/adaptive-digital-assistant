namespace Ada.Client;

public record SourceConsent(Guid ScopeId,string Source,long Epoch,long Sequence,long Revision,bool Enabled,string Warning,
    int? RetentionDays,string? Origin=null,long? LastSync=null);
public record PeriodReview(string Start,string End,string Timezone,string Kind,string[] Sources,Guid[] Omit);
public record PeriodFact(Guid RecordId,string Day,string Label,string Source,string Evidence,string? Text);
public record PeriodReport(string Snapshot,string Text,PeriodFact[] Items,string[] Missing,string[] Excluded,Guid? RecordId);
public record PeriodWriting(string Snapshot,PeriodSentence[] Statements,int Withheld,int LeftOut);
public record PeriodSentence(string Text,PeriodFact[] Sources);
public record SavedReports(Guid[] Ids);
public record HistoryRemoval(Guid OperationId,string Source,string Target,Guid TargetId,long ExpectedEpoch,long ExpectedSequence);
public record HistoryMatch(Guid Id,string Source,string Title);
public record HistoryReview(Guid OperationId,long IssuedAt,string PreviewHash,int Affected,HistoryMatch[] Matches,
    HistoryMatch[] Ambiguous,string[] Files,Guid[] ReviewRequired,string[] Exclusions);
public record HistoryResult(Guid OperationId,long Sequence,string State,int PendingFiles);
public record BedtimeResult(Guid ScopeId,string Day,string Line,string? Observation,string? WindDown,string Closing,string[] Missing);
public record PracticeCard(Guid RecordId,int Revision,string Topic,int Difficulty,long DueAt,long Until,string Outcome,bool Active,string? Question);
public record PracticeSource(Guid VersionId,int Version,int Start,int End,string Quote);
public record PracticeResult(PracticeCard? Card,PracticeSource? Citation,string? Check,string? Clue,string? Rubric);
public record PracticeIdea(string Topic,string Question,string Answer);
public record TypedEvidence(Guid VersionId,string Quote,string Date);
public record LifeRows<T>(T[] Items);
public record HabitPair(string Day,int Minutes,int Rating);
public record HabitPattern(HabitPair[] Pairs,int Eligible,int MissingNights,string Summary,string Caution,string? Proposal);
public record HabitPlan(string Question,string Timezone,string Baseline,string Start,string End,string Change,string Outcome,string StopRule,string ReviewDay);
public record Habit(Guid RecordId,int Revision,HabitPlan Plan,bool Stopped,bool ReviewDue,Dictionary<string,string> Log,string Summary);
public record SensorValue(long? Start,long? End,string Quality,int? Value,string? Title,string? Artist,long? PlayedMs);
public record SensorEntry(string Origin,SensorValue Item,long ReceivedAt,bool Automatic,System.Text.Json.JsonElement? Correction);
public record SensorPage(Guid ScopeId,string Source,SensorEntry[] Items,int MissingDays,int Matched,bool Stale,int? NextOffset);

/// <summary>Existing owner APIs. Each review retains the source revision the owner saw.</summary>
public sealed class LifeDesk(Session session,FeatureState state,Guid scope,CancellationToken ct)
{
    private Task<T> Call<T>(string path,object? body=null,HttpMethod? method=null)
    {
        if(state.ScopeId!=scope || !state.Features.Any(x=>x.Feature=="life" && x.Effective))
            throw new AdaException(Failure.Changed);
        return session.SendAsync<T>(method??(body==null?HttpMethod.Get:HttpMethod.Post),$"v1/scopes/{scope:D}/"+path,body,ct,TimeSpan.FromSeconds(60));
    }
    public bool Removal=>session.Capabilities.HistoryProtocol=="ada-history-v1" && session.Capabilities.PrivateDeletion=="ada-private-deletion-v1";
    public async Task<SourceConsent> Access(string source,SourceConsent? change=null)
    {
        var path=source switch{
            "life" or "study"=>source+"/access",
            "sleep" or "heart" or "steps" or "listening"=>"observations/"+source+"/access",
            _=>throw new AdaException(Failure.Changed)};
        if(change!=null && (source is not ("life" or "study")||change.Source!=source || change.ScopeId!=scope))
            throw new AdaException(Failure.Changed);
        var a=change==null?await Call<SourceConsent>(path):await Call<SourceConsent>(path,new{operationId=Guid.NewGuid(),
            expectedEpoch=change.Epoch,expectedRevision=change.Revision,expectedSequence=change.Sequence,
            enabled=!change.Enabled,change.RetentionDays,review="confirm"},HttpMethod.Put);
        if(a.ScopeId!=scope || a.Source!=source || a.Epoch!=state.Epoch)throw new AdaException(Failure.Changed);
        return a;
    }
    public Task<PeriodReport> Review(PeriodReview q)=>Call<PeriodReport>("life/recap",q);
    public Task<PeriodWriting> Write(SourceConsent a,PeriodReview selection,string snapshot)=>Call<PeriodWriting>("life/recap/write",
        new{operationId=Guid.NewGuid(),expectedEpoch=a.Epoch,expectedRevision=a.Revision,expectedSequence=a.Sequence,selection,snapshot,includeSensitive=false});
    public Task<PeriodReport> Save(SourceConsent a,PeriodReview selection,string snapshot,Guid recordId,Guid operationId)=>
        Removal?Call<PeriodReport>("life/reports",new{operationId,expectedEpoch=a.Epoch,expectedRevision=a.Revision,expectedSequence=a.Sequence,
            selection,snapshot,recordId,review="confirm"}):throw new AdaException(Failure.Changed);
    public Task<SavedReports> Reports()=>Call<SavedReports>("life/reports");
    public Task<PeriodReport> Load(Guid id)=>Call<PeriodReport>($"life/reports/{id:D}");
    public async Task<HistoryReview> Preview(HistoryRemoval change)
    {
        if(!Removal || change.Source is not ("trials" or "reports") || change.Target!="record")throw new AdaException(Failure.Changed);
        var plan=await Call<HistoryReview>("history/erase-preview",change);
        if(plan.OperationId!=change.OperationId || plan.PreviewHash.Length!=64 || !plan.Matches.Any(m=>m.Id==change.TargetId && m.Source==change.Source))
            throw new AdaException(Failure.Changed);
        return plan;
    }
    public async Task<HistoryResult> Erase(HistoryRemoval change,HistoryReview review)
    {
        if(!Removal || review.OperationId!=change.OperationId || review.ReviewRequired.Length>0)throw new AdaException(Failure.Changed);
        var r=await Call<HistoryResult>("history/erase",new{change,review.IssuedAt,review.PreviewHash,review="confirm"});
        if(r.OperationId!=change.OperationId || r.Sequence<=change.ExpectedSequence)throw new AdaException(Failure.Changed);
        return r;
    }

    public Task<BedtimeResult> Night(string timezone,string day,string style,string? report,bool windDown,bool useSleep)=>
        Call<BedtimeResult>("bedtime",new{timezone,day,expectedEpoch=state.Epoch,style,report,windDown,useSleep});
    public Task<LifeRows<PracticeCard>> Cards()=>Call<LifeRows<PracticeCard>>("study/cards");
    public Task<LifeRows<PracticeIdea>> Suggest(SourceConsent a,Passage p)=>Call<LifeRows<PracticeIdea>>("study/suggest",
        new{operationId=Guid.NewGuid(),expectedEpoch=a.Epoch,expectedRevision=a.Revision,expectedSequence=a.Sequence,chunkId=p.Id,p.QuoteHash});
    public Task<PracticeCard> CreateCard(SourceConsent a,Passage p,string topic,string? question,string answer,string timezone)=>
        Call<PracticeCard>("study/cards",new{operationId=Guid.NewGuid(),expectedEpoch=a.Epoch,expectedRevision=a.Revision,
        expectedSequence=a.Sequence,chunkId=p.Id,p.QuoteHash,topic,question,answer,timezone,breaks=false,days=28,review="confirm"});
    public Task<PracticeResult> Practice(SourceConsent a,PracticeCard card,string action,string? response=null)=>
        Call<PracticeResult>("study/practice",new{operationId=Guid.NewGuid(),expectedEpoch=a.Epoch,expectedRevision=a.Revision,
        expectedSequence=a.Sequence,card.RecordId,card.Revision,action,response,review="confirm"});
    public Task<LifeRows<TypedEvidence>> Evidence(Guid conversationId,string timezone)=>Call<LifeRows<TypedEvidence>>("study/evidence",new{conversationId,timezone});
    public Task<LifeRows<TypedEvidence>> Withdraw(Guid conversationId,Guid versionId)=>Call<LifeRows<TypedEvidence>>("study/withdraw",
        new{conversationId,versionId,operationId=Guid.NewGuid(),expectedEpoch=state.Epoch,review="confirm"});
    public Task<HabitPattern> Pattern(string timezone,string start,string end,string group)=>Call<HabitPattern>("life/pattern",
        new{start,end,timezone,group,sources=new[]{"notes","sleep"},minutes=420});
    public Task<LifeRows<Habit>> Habits()=>Call<LifeRows<Habit>>("life/trials");
    public Task<Habit> Update(SourceConsent a,Guid recordId,int revision,string action,HabitPlan? plan=null,string? day=null,string? result=null)=>
        Removal?Call<Habit>("life/trials",new{operationId=Guid.NewGuid(),expectedEpoch=a.Epoch,expectedRevision=a.Revision,
        expectedSequence=a.Sequence,action,recordId,revision,plan,day,result,review="confirm"}):throw new AdaException(Failure.Changed);
    public async Task<SensorPage> Timeline(SourceConsent a,long start,long end,int offset)
    {
        if(a.Source is not ("sleep" or "steps" or "heart" or "listening")||a.ScopeId!=scope||!a.Enabled)throw new AdaException(Failure.Changed);
        var data=await Call<SensorPage>($"observations/{a.Source}/timeline",new{start,end,offset});
        if(data.ScopeId!=scope || data.Source!=a.Source)throw new AdaException(Failure.Changed);
        return data;
    }
}
