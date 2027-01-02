using Ada.Client;
using System.Windows;
using System.Windows.Media;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private DrawingImage? trend;
    public DrawingImage? GrowthChart
    {
        get=>trend;
        private set {if(Set(ref trend,value))Raise(nameof(HasGrowthChart));}
    }
    public bool HasGrowthChart=>GrowthChart!=null;
    private static string Coverage(GrowthCell cell)=>string.Join(" · ",cell.Coverage.Split(", ").Select(flag=>flag switch
    {
        "partial scan"=>"some records missing",
        "retention boundary"=>"older records expired",
        "source off"=>"source turned off",
        "insufficient history"=>"too few examples",
        "no observations"=>"no examples yet",
        "observed"=>"counted",
        _=>"settings changed this week"
    }));
    private static string CountText(GrowthCell cell)
    {
        if(cell.Count==null)return "—";
        var note=cell.Total==null?$"{cell.Count}":$"{cell.Count} of {cell.Total}";
        return cell.Rate is {} percent?note+$" · {percent:0.#}%":note;
    }
    private async Task GrowthBoard(ReviewSession c)
    {
        var report=await c.Api.GrowthAsync(c.Scope,c.Stop);
        if(!Live(c))return;
        ShowWeeks(c,report);
        Watch(c,async ()=>(await c.Api.GrowthAsync(c.Scope,c.Stop)).Stamp==report.Stamp);
    }
    private void ShowWeeks(ReviewSession c,GrowthReport report)
    {
        if(!Live(c))return;
        var rows=report.Weeks.Select(week=>
        {
            var total=week.Cells.First(x=>x.Metric=="facts");
            var quiet=week.Cells.First(x=>x.Metric=="quiet");
            return new PanelItem($"{week.Start:MMM d} – {week.End:MMM d, yyyy}"+(week.Complete?"":" · week in progress"),
                $"Kept · {CountText(total)} ({Coverage(total)})    Quiet · {CountText(quiet)} ({Coverage(quiet)})",
                Button(c,"Inspect week",()=>Metrics(c,report,week)));
        });
        var points=report.Weeks.Reverse().Select(w=>w.Cells.First(x=>x.Metric=="facts").Count).ToArray();
        var chart=report.Chart?ExamplePlot.Columns(points,report.Weeks.Reverse().Select(w=>w.Start).ToArray()):null;
        var summary=chart!=null?"Memories kept each week, starting Monday. The latest week is on the right.":
            points.All(x=>x==null)?"Turn on memory history to see weekly counts here.":
            points.All(x=>x is null or 0)?"No new memories yet. Your first one will start the chart.":
            "The weekly counts are below. The chart needs a complete series and drawings turned on.";
        Show(c,"Growth",summary+"  ·  "+report.Zone,rows);
        GrowthChart=chart;
    }
    private Task Metrics(ReviewSession c,GrowthReport report,GrowthWeek week)
    {
        var rows=new List<PanelItem>{new(week.Start.ToString("MMM d, yyyy"),"Weeks begin on Monday · "+report.Zone,
            Button(c,"All weeks",()=>{ShowWeeks(c,report);return Task.CompletedTask;}))};
        foreach(var cell in week.Cells)
            rows.Add(new(cell.Label,CountText(cell)+" · "+Coverage(cell),
                cell.Count!=null?[Button(c,"See evidence",()=>Points(c,report,week,cell,0))]:[]));
        Show(c,"Week in detail","Totals count current supported records. Fewer than 10 opportunities is too little for a trend.",rows);
        return Task.CompletedTask;
    }
    private async Task Points(ReviewSession c,GrowthReport data,GrowthWeek week,GrowthCell cell,int offset)
    {
        var report=await c.Api.GrowthAsync(c.Scope,c.Stop,data.Stamp,week.Start,cell.Metric,offset);
        if(!Live(c))return;
        var buttons=new List<PanelButton>{Button(c,"Week totals",()=>Metrics(c,data,week))};
        if(offset>0)buttons.Add(Button(c,"Previous evidence",()=>Points(c,data,week,cell,offset-30)));
        if(report.More)buttons.Add(Button(c,"Next evidence",()=>Points(c,data,week,cell,offset+30)));
        var rows=new List<PanelItem>{new(cell.Label,CountText(cell)+" · "+Coverage(cell),buttons.ToArray())};
        var tz=TimeZoneInfo.FindSystemTimeZoneById(report.Zone);
        foreach(var point in report.Items)
        {
            var date=TimeZoneInfo.ConvertTime(DateTimeOffset.FromUnixTimeMilliseconds(point.At),tz);
            rows.Add(new($"{date:g} · {point.Label}",point.Included?"Counted this week":"Left out of this count"));
        }
        Show(c,"Growth evidence",rows.Count==1?"No eligible records in this period.":"Observed dates and permitted sources · "+report.Zone,rows);
    }
}
