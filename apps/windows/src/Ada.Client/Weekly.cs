using System.Globalization;

namespace Ada.Client;

public sealed record WeeklyLine(Guid Source,string Kind,DateOnly Day,string Text);
public sealed record WeeklyView(Guid Stamp,DateOnly Start,DateOnly End,string Zone,int Weekday,int Revision,int Edition,
    bool Changed,bool Latest,bool Removed,int Count,WeeklyLine[] Lines,DateOnly[] Weeks,string? Detail);

public sealed partial class AdaApi
{
    public async Task<WeeklyView> WeeklyAsync(FeatureState state,Guid scope,CancellationToken ct,DateOnly? end=null,
        int? edition=null,string? action=null,WeeklyView? current=null,int? weekday=null,Guid? source=null)
    {
        Check(state.ScopeId==scope && (action==null || current!=null));
        var suffix=end==null?"":"?end="+end.Value.ToString("yyyy-MM-dd",CultureInfo.InvariantCulture)+
            (edition==null?"":"&edition="+edition.Value.ToString(CultureInfo.InvariantCulture));
        object? body=action==null?null:new {state.Epoch,ExpectedRevision=state.Revision,OperationId=Guid.NewGuid(),Action=action,
            current!.Stamp,current.End,Weekday=weekday,Source=source,Edition=action=="cause"?(int?)current.Edition:null};
        var page=await session.SendAsync<WeeklyView>(body==null?HttpMethod.Get:HttpMethod.Post,
            $"v1/scopes/{scope:D}/weekly"+suffix,body,ct).ConfigureAwait(false);
        Check(page.Stamp!=Guid.Empty && page.Weekday is >=0 and <=6 && page.Revision is >=0 and <=8 &&
            page.Edition>=0 && page.Edition<=page.Revision && page.Weeks is {Length:<=104} && page.Lines is {Length:<=5} &&
            page.End.DayNumber-page.Start.DayNumber==7 &&
            page.Lines.All(l=>l.Day>=page.Start && l.Day<page.End && l.Source!=Guid.Empty && l.Text.Length<=300));
        return page;
    }
}
