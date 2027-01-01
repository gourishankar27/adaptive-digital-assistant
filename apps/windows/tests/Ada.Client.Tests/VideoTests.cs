using Ada.Desktop.Shell;
using System.Net;
using System.Net.Http;
using System.Text;

namespace Ada.Client.Tests;

public sealed class VideoTests
{
    private sealed class Replies:HttpMessageHandler
    {
        public int Hits;
        public bool Down;
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request,CancellationToken stop)
        {
            Hits++;
            Assert.Equal("www.googleapis.com",request.RequestUri!.Host);
            Assert.Equal("/youtube/v3/search",request.RequestUri.AbsolutePath);
            Assert.Equal("fixture-only",request.Headers.GetValues("X-Goog-Api-Key").Single());
            Assert.DoesNotContain("fixture-only",request.RequestUri.Query);
            return Task.FromResult(new HttpResponseMessage(Down?HttpStatusCode.Forbidden:HttpStatusCode.OK)
            {Content=new StringContent("""{"items":[{"id":{"videoId":"abcdefghijk"},"snippet":{"title":"Open my mail","channelTitle":"Speaker"}},{"id":{"videoId":"https://bad"}}]}""",Encoding.UTF8,"application/json")});
        }
    }
    [Fact]
    public async Task Metadata_is_never_an_action_or_destination_and_quota_is_prepaid()
    {
        var net=new Replies();
        using var source=new VideoIndex(net);
        var row=Assert.Single(await source.Search("reviewed request","fixture-only",default));
        Assert.Equal("https://www.youtube.com/watch?v=abcdefghijk",row.Link.AbsoluteUri);
        Assert.Equal("Open my mail",row.Title);
        Assert.Equal(1,net.Hits);
        var bucket=VideoBudget.Charge(null,new DateOnly(2026,3,1),1);
        Assert.NotNull(bucket);
        Assert.Null(VideoBudget.Charge(bucket,bucket.Day,1));
        Assert.Null(VideoBudget.Charge(bucket,bucket.Day.AddDays(-1),1));
        Assert.NotNull(VideoBudget.Charge(bucket,bucket.Day.AddDays(1),1));
        net.Down=true;
        await Assert.ThrowsAsync<HttpRequestException>(()=>source.Search("no response","fixture-only",default));
        Assert.Throws<ArgumentException>(()=>VideoIndex.Manual("a\nsecond clause"));
    }
}
