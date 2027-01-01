using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using System.Net;
using System.Net.Http;
using System.Text;

namespace Ada.Client.Tests;

public sealed class WeatherTests
{
    internal sealed class Mock:HttpMessageHandler
    {
        public const string Cities="{\"results\":[{\"id\":81,\"name\":\"Sample Town\",\"admin1\":\"West\",\"country\":\"Example\",\"timezone\":\"America/Los_Angeles\",\"latitude\":32.145,\"longitude\":-120.287},{\"id\":82,\"name\":\"Sample Town\",\"country\":\"Elsewhere\",\"admin1\":\"East\",\"timezone\":\"UTC\",\"latitude\":12.546,\"longitude\":5.872}]}";
        public string Forecast="{\"daily_units\":{\"temperature_2m_max\":\"°C\",\"temperature_2m_min\":\"°C\",\"precipitation_probability_max\":\"%\"},\"daily\":{\"time\":[\"2025-03-08\",\"2025-03-09\",\"2025-03-10\"],\"temperature_2m_max\":[22,19,14],\"temperature_2m_min\":[11,8,7],\"precipitation_probability_max\":[20,55,70]}}";
        public int Count;
        public HttpStatusCode Code=HttpStatusCode.OK;
        public List<Uri> Targets=[];
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request,CancellationToken token)
        {
            Assert.Null(request.Headers.Authorization);
            Assert.Null(request.Content);
            Assert.Equal(HttpMethod.Get,request.Method);
            var uri=request.RequestUri!;
            Assert.Equal("https",uri.Scheme);
            Targets.Add(uri);
            Count++;
            return Task.FromResult(new HttpResponseMessage(Code){Content=new StringContent(uri.Host.StartsWith("geocoding")?Cities:Forecast,Encoding.UTF8,"application/json")});
        }
    }
    [Fact]
    public async Task Town_selection_units_local_calendar_cache_and_credential_free_queries()
    {
        var net=new Mock();
        var api=new OpenMeteo(net);
        var towns=await api.Towns("Sample Town",default);
        Assert.Equal(2,towns.Length);
        Assert.NotEqual(towns[0].Label,towns[1].Label);
        Assert.Equal(32.1,towns[0].Latitude);
        Assert.Equal(-120.3,towns[0].Longitude);
        Assert.Equal("?name=Sample%20Town&count=8&format=json",net.Targets[0].Query);
        var instant=DateTimeOffset.Parse("2025-03-09T07:30:00Z");
        Assert.Equal(new DateOnly(2025,3,8),towns[0].Day(instant));
        Assert.Equal(new DateOnly(2025,3,9),towns[0].Day(instant.AddHours(2)));
        Assert.Equal(new DateOnly(2025,3,10),towns[0].Day(instant.AddHours(24)));
        var forecast=await api.Days(towns[0],false,instant,default);
        Assert.True(forecast.Fresh(towns[0],false,instant.AddMinutes(29)));
        Assert.False(forecast.Fresh(towns[0],false,instant.AddMinutes(30)));
        Assert.False(forecast.Fresh(towns[0],true,instant));
        Assert.False(forecast.Fresh(towns[1],false,instant));
        Assert.False(forecast.Fresh(towns[0],false,instant.AddDays(1)));
        Assert.DoesNotContain("Town",net.Targets[1].Query);
        Assert.Contains("longitude=-120.3",net.Targets[1].Query);
        Assert.Contains("umbrella",forecast.Report(instant,"tomorrow",50,false));
        Assert.Contains("Stale",forecast.Report(instant,"tomorrow",50,true));
        Assert.DoesNotContain("°C",forecast.Report(instant.AddDays(1),"today",50,true));
        net.Forecast=net.Forecast.Replace("°C","°F");
        // At this instant the UTC town has already crossed midnight. Yesterday's date must fail.
        await Assert.ThrowsAsync<System.IO.InvalidDataException>(()=>api.Days(towns[1],true,instant,default));
        var us=await api.Days(towns[1],true,instant.AddHours(-12),default);
        Assert.Contains("fahrenheit",net.Targets[2].Query);
        Assert.Contains("°F",us.Report(instant.AddHours(-12),"today",50,false));
    }

    [Fact]
    public async Task Bad_payload_and_throttle_do_not_issue_extra_requests()
    {
        var net=new Mock{Forecast="{}"};
        var api=new OpenMeteo(net);
        var place=(await api.Towns("Sample Town",default))[0];
        await Assert.ThrowsAsync<System.IO.InvalidDataException>(()=>api.Days(place,false,DateTimeOffset.UtcNow,default));
        net.Code=HttpStatusCode.TooManyRequests;
        await Assert.ThrowsAsync<HttpRequestException>(()=>api.Towns("Sample Town",default));
        await Assert.ThrowsAsync<HttpRequestException>(()=>api.Towns("Sample Town",default));
        Assert.Equal(3,net.Count);
    }

    [Fact]
    public void Weather_language_requires_direct_and_bounded_questions()
    {
        string[] days=["today","tomorrow","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday","on Friday"];
        foreach(var body in new[]{"weather","what's the weather","will it rain","do I need a jacket","do I need an umbrella","show the forecast"})
        foreach(var day in days)
        {
            var text=body+" "+day;
            Assert.NotNull(WeatherModel.Read(text));
            foreach(var bad in new[]{"She asked "+text,"quote "+text,"“"+text+"”",text+" in another city",text+" and send mail","wether "+day})
                Assert.Null(WeatherModel.Read(bad));
        }
    }
}
