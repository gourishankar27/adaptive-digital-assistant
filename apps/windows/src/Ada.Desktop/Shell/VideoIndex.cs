using System.Net;
using System.Net.Http;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace Ada.Desktop.Shell;

internal sealed record VideoHit(string Title,string By,string Id)
{
    public Uri Link=>new("https://www.youtube.com/watch?v="+Id);
}
internal sealed class VideoAccess
{
    public required string Project {get;init;}
    public required string Token {get;init;}
    public override string ToString()=>"Protected project";
}

internal sealed record VideoBudget(DateOnly Day,int Requests)
{
    public static VideoBudget? Charge(VideoBudget? old,DateOnly day,int limit)
    {
        if(old==null || day>old.Day)return new(day,1);
        if(day<old.Day || old.Requests>=limit)return null;
        return old with{Requests=old.Requests+1};
    }
}

/// <summary>Reviewed official metadata queries only. No embedded player, downloads, history or retained results.</summary>
internal sealed class VideoIndex:IDisposable
{
    private readonly HttpClient http;
    public VideoIndex(HttpMessageHandler? transport=null)
    {
        http=new(transport??new SocketsHttpHandler{AllowAutoRedirect=false,UseCookies=false,
            Credentials=null,ActivityHeadersPropagator=null}){Timeout=TimeSpan.FromSeconds(8),MaxResponseContentBufferSize=128000};
    }
    private static string Query(string text)=>text.Length is >0 and <=160 && !text.Any(char.IsControl)
        ?Uri.EscapeDataString(text):throw new ArgumentException("Review a shorter search.");
    internal static Uri Manual(string text)=>new("https://www.youtube.com/results?search_query="+Query(text));
    internal async Task<VideoHit[]> Search(string text,string token,CancellationToken stop)
    {
        using var request=new HttpRequestMessage(HttpMethod.Get,"https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&maxResults=5&q="+Query(text));
        request.Headers.Add("X-Goog-Api-Key",token);
        using var result=await http.SendAsync(request,stop);
        if(!result.IsSuccessStatusCode)throw new HttpRequestException("Metadata unavailable.");
        using var data=JsonDocument.Parse(await result.Content.ReadAsByteArrayAsync(stop));
        var hits=new List<VideoHit>();
        foreach(var entry in data.RootElement.GetProperty("items").EnumerateArray().Take(5))
        {
            var id=entry.GetProperty("id").GetProperty("videoId").GetString()??"";
            if(!Regex.IsMatch(id,@"\A[A-Za-z0-9_-]{11}\z"))continue;
            var snippet=entry.GetProperty("snippet");
            string Field(string name)=>new(WebUtility.HtmlDecode(snippet.GetProperty(name).GetString()??"")
                .Where(x=>!char.IsControl(x) && char.GetUnicodeCategory(x)!=System.Globalization.UnicodeCategory.Format)
                .Take(192).ToArray());
            hits.Add(new(Field("title"),Field("channelTitle"),id));
        }
        return [..hits];
    }
    public void Dispose()=>http.Dispose();
}
