using System.Globalization;

namespace Ada.Desktop.Models;

public sealed partial class ReviewPanel
{
    private Task Months(ReviewSession c)
    {
        Show(c,"Review simulation","Run 90 fictional days with a scripted model and no outside actions.",
            [new("Life v1","Save only the seed and aggregate result. Repeat the seed to check stability.",
                Button(c,"Start simulation",async ()=>
                {
                    if(!int.TryParse(Input,NumberStyles.None,CultureInfo.InvariantCulture,out int seed))
                    {
                        Note="Enter a whole number between 0 and 2147483647.";
                        Raise(nameof(Note));
                        return;
                    }
                    Show(c,"Running 90 days…","This may take a few minutes. Closing hides the result.",[]);
                    var report=await c.Api.MonthsAsync(c.State,c.Scope,seed,c.Stop);
                    int Count(string key)=>report.Counts.GetValueOrDefault(key);
                    string[] lanes=["memory","creative","study","tests","diary"];
                    var split=string.Join(" · ",lanes.Select(k=>$"{k} {Count(k)}"));
                    var totals=string.Join(" · ",report.Counts.OrderBy(x=>x.Key)
                        .Where(x=>!lanes.Contains(x.Key)).Select(x=>$"{x.Key} {x.Value}"));
                    Show(c,report.Passed?"Simulation passed":"Simulation needs review",
                        $"Life v1 · seed {seed} · {report.ElapsedMs/1000.0:0.0} seconds · scripted results only",
                        [new(report.Passed?$"{Count("jobs")} jobs · {Count("queued")} waiting"
                            :$"Day {report.Day} · {report.Failure}",split,Button(c,"Review another run",()=>Months(c))),
                         new("Checks and records",totals),
                         new("Replay digest",report.Digest),
                         new("Fictional timeline",string.Join(Environment.NewLine,report.Days))]);
                }))],"Scenario seed","81");
        return Task.CompletedTask;
    }
}
