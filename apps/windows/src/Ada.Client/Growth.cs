namespace Ada.Client;

public sealed record GrowthPoint(Guid Id,long At,string Label,bool Included);
public sealed record GrowthCell(string Metric,string Label,int? Count,int? Total,double? Rate,string Coverage);
public sealed record GrowthWeek(DateOnly Start,DateOnly End,bool Complete,GrowthCell[] Cells);
public sealed record GrowthReport(Guid ScopeId,Guid Stamp,string Policy,string Zone,GrowthWeek[] Weeks,
    GrowthPoint[] Items,bool More,bool Chart);
public sealed partial class AdaApi
{
    public async Task<GrowthReport> GrowthAsync(Guid sid,CancellationToken stop,Guid? stamp=null,DateOnly? start=null,
        string? metric=null,int offset=0)
    {
        var path=$"v1/me/growth?scope_id={sid:D}&weeks=12";
        if(stamp!=null)path+=FormattableString.Invariant($"&start={start:yyyy-MM-dd}&stamp={stamp:D}&metric={Uri.EscapeDataString(metric!)}&offset={offset}");
        var page=await session.SendAsync<GrowthReport>(HttpMethod.Get,path,null,stop);
        Check(page.ScopeId==sid && page.Stamp!=Guid.Empty && (stamp==null || page.Stamp==stamp) &&
            page.Policy=="weekly-observations-v1" && page.Weeks is {Length:12} && page.Items is {Length:<=30} &&
            page.Weeks.Select((w,i)=>w.Start.DayOfWeek==DayOfWeek.Monday && w.Start==page.Weeks[0].Start.AddDays(-7*i) &&
                w.End>=w.Start && w.End<=w.Start.AddDays(6) && w.Cells is {Length:9} &&
                w.Cells.Select(x=>x.Metric).Distinct().Count()==9 &&
                w.Cells.All(x=>x.Count is null or >=0 && x.Total is null or >=0 &&
                    !(x.Count>x.Total) && x.Rate is null or >=0 and <=100 && x.Coverage is {Length:<160})).All(x=>x) &&
            page.Items.All(x=>x.Id!=Guid.Empty && x.Label is {Length:>0 and <=120} && x.At is >0 and <253402300800000));
        return page;
    }
}
