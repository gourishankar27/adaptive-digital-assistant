using System.Globalization;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Ada.Desktop.Shell;

public sealed record Town(long Id,string Name,string Region,string Country,string Zone,double Latitude,double Longitude)
{
    public string Label=>string.Join(", ",new[]{Name,Region,Country}.Where(x=>x.Length>0));
    public override string ToString()=>Label;
    internal DateOnly Day(DateTimeOffset instant)=>DateOnly.FromDateTime(TimeZoneInfo.ConvertTime(
        instant,TimeZoneInfo.FindSystemTimeZoneById(Zone)).DateTime);
}
internal sealed record Outlook(DateOnly Day,double Low,double High,int Chance);
internal sealed record Forecast(Town Town,bool Imperial,DateTimeOffset At,Outlook[] Days)
{
    internal bool Fresh(Town town,bool imperial,DateTimeOffset now)=>Town==town && Imperial==imperial &&
        At<=now && now-At<TimeSpan.FromMinutes(30) && town.Day(now)==town.Day(At);
    internal string Report(DateTimeOffset now,string when,int threshold,bool stale)
    {
        var date=Town.Day(now);
        var stamp=$"{Town.Label} · retrieved {At.UtcDateTime:yyyy-MM-dd HH:mm} UTC";
        if(date!=Town.Day(At) || At>now)return $"Stale · {stamp}. Refresh for today's forecast.";
        if(when=="tomorrow")date=date.AddDays(1);
        else if(Enum.TryParse<DayOfWeek>(when,true,out var weekday))date=date.AddDays(((int)weekday-(int)date.DayOfWeek+7)%7);
        var day=Days.SingleOrDefault(x=>x.Day==date);
        if(day==null)return $"{stamp} · no forecast for {date:MMM d}.";
        var jacket=day.Low<=(Imperial?59:15)?"Consider a jacket.":"";
        var rain=day.Chance>=threshold?"An umbrella may help.":"";
        return (stale?"Stale · ":"")+stamp+$"\n{date:ddd d MMM} · {day.Low:0.#}–{day.High:0.#} °{(Imperial?"F":"C")} · maximum precipitation chance {day.Chance}%\n"+(stale?
            "Previous estimate only. Try refreshing.":$"{rain} {jacket} Umbrella threshold {threshold}% · jacket at or below {(Imperial?"59 °F":"15 °C")}.");
    }
}
internal interface IWeather
{
    Task<Town[]> Towns(string town,CancellationToken stop);
    Task<Forecast> Days(Town town,bool imperial,DateTimeOffset now,CancellationToken stop);
}

internal sealed class OpenMeteo: IWeather,IDisposable
{
    private readonly HttpClient http;
    private readonly Queue<long> calls=[];
    private long wait;
    internal OpenMeteo(HttpMessageHandler? handler=null)
    {
        http=new(handler??new SocketsHttpHandler{AllowAutoRedirect=false,UseCookies=false,Credentials=null,
            ActivityHeadersPropagator=null,ConnectTimeout=TimeSpan.FromSeconds(4)})
            {Timeout=TimeSpan.FromSeconds(10),MaxResponseContentBufferSize=96*1024};
    }
    internal static bool ValidTown(string text)=>Regex.IsMatch(text,@"\A[\p{L}][\p{L}\p{M} .'-]{1,62}\z");
    private async Task<JsonDocument> Get(Uri address,CancellationToken stop)
    {
        stop.ThrowIfCancellationRequested();
        var tick=Environment.TickCount64;
        lock(calls)
        {
            while(calls.TryPeek(out var start) && tick-start>=86400000)calls.Dequeue();
            if(tick<wait || calls.Count>=120 || calls.Count(x=>tick-x<3600000)>=30 || calls.Count(x=>tick-x<60000)>=6)
                throw new HttpRequestException("Weather paused.");
            calls.Enqueue(tick);
        }
        try
        {
            using var result=await http.GetAsync(address,stop);
            if(!result.IsSuccessStatusCode)
            {
                var retry=result.Headers.RetryAfter;
                var backoff=retry?.Delta??retry?.Date-DateTimeOffset.UtcNow??TimeSpan.FromSeconds(
                    result.StatusCode==HttpStatusCode.TooManyRequests?1800:60);
                lock(calls)wait=tick+(long)Math.Clamp(backoff.TotalMilliseconds,60000,86400000);
                throw new HttpRequestException("Weather unavailable.");
            }
            return JsonDocument.Parse(await result.Content.ReadAsByteArrayAsync(stop),new JsonDocumentOptions{MaxDepth=12});
        }
        catch(Exception ex) when(ex is HttpRequestException or JsonException or TaskCanceledException)
        {
            lock(calls)wait=Math.Max(wait,tick+60000);
            throw;
        }
    }
    public async Task<Town[]> Towns(string town,CancellationToken stop)
    {
        if(!ValidTown(town))throw new InvalidDataException();
        using var doc=await Get(new("https://geocoding-api.open-meteo.com/v1/search?name="+Uri.EscapeDataString(town)+"&count=8&format=json"),stop);
        if(!doc.RootElement.TryGetProperty("results",out var rows))return [];
        List<Town> places=[];
        foreach(var row in rows.EnumerateArray().Take(8))
        {
            string Field(string key)=>row.TryGetProperty(key,out var f)?f.GetString()??"":"";
            if(!row.TryGetProperty("id",out var id) || !row.TryGetProperty("latitude",out var latitude) ||
                !row.TryGetProperty("longitude",out var longitude))continue;
            var place=new Town(id.GetInt64(),Field("name"),Field("admin1"),Field("country"),Field("timezone"),
                Math.Round(latitude.GetDouble(),1),Math.Round(longitude.GetDouble(),1));
            if(place.Name.Length==0 || place.Label.Length>240 || place.Label.Any(char.IsControl) || place.Zone.Length is <1 or >72 ||
               place.Latitude is <-90 or >90 || place.Longitude is <-180 or >180)continue;
            if(!TimeZoneInfo.TryFindSystemTimeZoneById(place.Zone,out _))continue;
            places.Add(place);
        }
        return places.DistinctBy(t=>t.Id).ToArray();
    }
    public async Task<Forecast> Days(Town town,bool imperial,DateTimeOffset now,CancellationToken stop)
    {
        const string high="temperature_2m_max",low="temperature_2m_min",rain="precipitation_probability_max";
        var query=FormattableString.Invariant($"latitude={town.Latitude:F1}&longitude={town.Longitude:F1}&daily={low},{high},{rain}&timezone={Uri.EscapeDataString(town.Zone)}&temperature_unit={(imperial?"fahrenheit":"celsius")}&forecast_days=7");
        using var doc=await Get(new("https://api.open-meteo.com/v1/forecast?"+query),stop);
        if(!doc.RootElement.TryGetProperty("daily",out var daily)||!doc.RootElement.TryGetProperty("daily_units",out var units))
            throw new InvalidDataException();
        try
        {
            var expected=imperial?"°F":"°C";
            if(units.GetProperty(high).GetString()!=expected || units.GetProperty(low).GetString()!=expected ||
                units.GetProperty(rain).GetString()!="%")throw new InvalidDataException();
            var dates=daily.GetProperty("time");
            int n=dates.GetArrayLength();
            if(n is <1 or >7 || new[]{low,high,rain}.Any(k=>daily.GetProperty(k).GetArrayLength()!=n))throw new InvalidDataException();
            var first=town.Day(now);
            List<Outlook> days=[];
            for(int i=0;i<n;i++)
            {
                var date=DateOnly.ParseExact(dates[i].GetString()??"","yyyy-MM-dd",CultureInfo.InvariantCulture);
                var row=new Outlook(date,daily.GetProperty(low)[i].GetDouble(),daily.GetProperty(high)[i].GetDouble(),daily.GetProperty(rain)[i].GetInt32());
                if(row.Day!=first.AddDays(i) || row.Chance is <0 or >100 || row.Low>row.High || row.Low< -200 || row.High>200)
                    throw new InvalidDataException();
                days.Add(row);
            }
            return new(town,imperial,now,[..days]);
        }
        catch(Exception ex) when(ex is KeyNotFoundException or InvalidOperationException or FormatException)
        {throw new InvalidDataException();}
    }
    public void Dispose()=>http.Dispose();
}
