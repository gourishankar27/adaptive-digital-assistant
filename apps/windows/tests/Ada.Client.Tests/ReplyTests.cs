using System.IO;
using System.Net.Http;
using System.Text;
using Ada.Client;

namespace Ada.Client.Tests;

public class ReplyTests
{
    private static readonly Guid Talk = Guid.NewGuid();
    private static readonly Guid Request = Guid.NewGuid();
    private readonly FakeAda ada = new();

    [Fact]
    public async Task Old_server_cannot_fall_back_to_saved_chat()
    {
        var (api, session) = await ada.SignedInAsync();
        await Assert.ThrowsAsync<AdaException>(() => api.IncognitoAsync([], "synthetic", _ => { }, default));
        Assert.Empty(ada.Calls);
        Assert.Null(session.Pending);
    }

    [Fact]
    public async Task Incognito_uses_one_authenticated_post_without_saved_recovery()
    {
        ada.Route = call => call.Path == "/v1/capabilities"
            ? FakeAda.Json("""{"api_version":"v1","authority":"server","chat":true,"streaming":true,"conversation_library":"ada-conversations-v1"}""") : null;
        var (api, session) = await ada.SignedInAsync();
        ada.Route = _ => new HttpResponseMessage(System.Net.HttpStatusCode.OK)
        {
            Content = new StringContent("{\"delta\":\"hi\"}\n{\"answer\":\"hi\"}\n", Encoding.UTF8, "application/x-ndjson")
        };
        var parts = new List<string>();
        var result = await api.IncognitoAsync([new ChatPair("one", "two")], "three", parts.Add, default);
        var sent = Assert.Single(ada.Calls);
        Assert.Equal("POST", sent.Method);
        Assert.Equal("/v1/chat-library/incognito",sent.Path);
        Assert.NotNull(sent.Token);
        Assert.Contains("two",sent.Body);
        Assert.Equal("hi",result);
        Assert.Equal(["hi"],parts);
        Assert.Null(session.Pending);
    }
    private string Follow => $"/v1/requests/{Request}/stream";
    private string Status => $"/v1/requests/{Request}/stream-status";
    private string Send => $"/v1/conversations/{Talk}/stream-requests";

    private static string Result(string status, string? text) =>
        $$"""{"request_id":"{{Request}}","conversation_id":"{{Talk}}","status":"{{status}}","response":{{(text is null ? "null" : $"\"{text}\"")}},"attempt":1}""";
    private static string State(string state, long sequence, string so, string result) =>
        $$"""{"request_id":"{{Request}}","conversation_id":"{{Talk}}","attempt":1,"available":true,"stream_state":"{{state}}","sequence":{{sequence}},"replay_after":0,"provisional":"{{so}}","result":{{result}}}""";
    private static string Event(long sequence, string kind, string text = "") =>
        $"id: {sequence}\nevent: {kind}\ndata: {{\"type\":\"{kind}\",\"sequence\":{sequence},\"payload\":{{\"text\":\"{text}\"}}}}\n\n";

    private static async Task<List<ReplyUpdate>> All(IAsyncEnumerable<ReplyUpdate> updates)
    {
        var all = new List<ReplyUpdate>();
        await foreach (var update in updates) all.Add(update);
        return all;
    }

    [Fact]
    public async Task Text_grows_and_the_stored_answer_is_final()
    {
        var (api, session) = await ada.SignedInAsync();
        ada.Route = call => call.Path == Send ? FakeAda.Json(State("running", 0, "", Result("running", null)))
            : call.Path == Follow ? FakeAda.Events(": keepalive\n\n" + Event(1, "delta", "Hello ") + Event(2, "delta", "there") + Event(3, "completed"))
            : call.Path == Status ? FakeAda.Json(State("completed", 3, "", Result("completed", "Hello there."))) : null;
        var updates = await All(api.AskAsync(Talk, Request, "Hi", true, false));
        Assert.Equal(["", "Hello ", "Hello there", "Hello there."], updates.Select(u => u.Text));
        Assert.True(updates[^1].Finished);
        Assert.Null(session.Pending);
    }

    [Fact]
    public async Task A_dropped_stream_resumes_where_it_stopped()
    {
        var (api, _) = await ada.SignedInAsync();
        var opened = 0;
        var asked = 0;
        ada.Route = call => call.Path == Send ? FakeAda.Json(State("running", 0, "", Result("running", null)))
            : call.Path == Follow ? FakeAda.Events(opened++ == 0 ? Event(1, "delta", "One ") : Event(1, "delta", "One ") + Event(2, "delta", "two") + Event(3, "completed"))
            : call.Path == Status ? FakeAda.Json(asked++ == 0 ? State("running", 1, "One ", Result("running", null)) : State("completed", 3, "", Result("completed", "One two"))) : null;
        var updates = await All(api.AskAsync(Talk, Request, "Hi", true, false));
        Assert.Equal("One two", updates[^1].Text);
        Assert.DoesNotContain(updates, u => u.Text.Contains("One One"));
        Assert.Equal(1, ada.Count(Send));
    }

    [Fact]
    public async Task Losing_access_mid_answer_renews_and_carries_on()
    {
        var (api, _) = await ada.SignedInAsync();
        var asked = 0;
        ada.Route = call => call.Path == Send ? FakeAda.Json(State("running", 0, "", Result("running", null)))
            : call.Path == Follow ? FakeAda.Events(call.Token == "access-1" ? "event: access_lost\ndata: {}\n\n" : Event(1, "delta", "Done") + Event(2, "completed"))
            : call.Path == Status ? FakeAda.Json(asked++ == 0 ? State("running", 0, "", Result("running", null)) : State("completed", 2, "", Result("completed", "Done"))) : null;
        var updates = await All(api.AskAsync(Talk, Request, "Hi", true, false));
        Assert.Equal("Done", updates[^1].Text);
        Assert.Equal(1, ada.Count("/v1/auth/refresh"));
    }

    [Fact]
    public async Task An_unconfirmed_send_is_looked_up_and_never_repeated()
    {
        var (api, _) = await ada.SignedInAsync();
        ada.Route = call => call.Path == Send ? throw new HttpRequestException(HttpRequestError.ResponseEnded, "cut off")
            : call.Path == Status ? FakeAda.Json(State("completed", 3, "", Result("completed", "It arrived"))) : null;
        var updates = await All(api.AskAsync(Talk, Request, "Hi", true, false));
        Assert.Equal("It arrived", Assert.Single(updates).Text);
        Assert.Equal(1, ada.Count(Send));
    }

    [Fact]
    public async Task A_send_that_never_arrived_is_reported_as_not_sent()
    {
        var (api, session) = await ada.SignedInAsync();
        ada.Route = call => call.Path == Send ? throw new HttpRequestException(HttpRequestError.ResponseEnded, "cut off") : null;
        var error = await Assert.ThrowsAsync<AdaException>(() => All(api.AskAsync(Talk, Request, "Hi", true, false)));
        Assert.Equal("not_received", error.Code);
        Assert.Null(session.Pending);
    }

    [Fact]
    public async Task Only_identifiers_are_saved_while_waiting()
    {
        var (api, session) = await ada.SignedInAsync();
        ada.Route = call =>
        {
            if (call.Path != Send) return null;
            Assert.Contains(Request.ToString(), ada.Vault.Secret);
            Assert.DoesNotContain("private words", ada.Vault.Secret);
            return FakeAda.Refuse(409, "conversation_changed");
        };
        await Assert.ThrowsAsync<AdaException>(() => All(api.AskAsync(Talk, Request, "private words", true, false)));
        Assert.Null(session.Pending);
    }

    [Fact]
    public async Task An_older_server_without_live_text_still_answers()
    {
        ada.Streaming = false;
        var (api, _) = await ada.SignedInAsync();
        ada.Route = call => call.Path == $"/v1/conversations/{Talk}/messages" ? FakeAda.Json(Result("completed", "Whole")) : null;
        Assert.Equal("Whole", Assert.Single(await All(api.AskAsync(Talk, Request, "Hi", true, false))).Text);
    }

    [Fact]
    public async Task A_frame_that_never_ends_is_refused()
    {
        using var stream = new MemoryStream(Encoding.UTF8.GetBytes(string.Concat(Enumerable.Repeat("data: " + new string('x', 60_000) + "\n", 6))));
        var error = await Assert.ThrowsAsync<AdaException>(async () =>
        {
            await foreach (var _ in EventReader.ReadAsync(stream, TimeSpan.FromSeconds(5), default)) { }
        });
        Assert.Equal(Failure.TooLarge, error.Failure);
    }

    [Fact]
    public async Task A_suggestion_that_conflicts_cannot_be_accepted_here()
    {
        var (api, _) = await ada.SignedInAsync();
        var conflict = System.Text.Json.JsonSerializer.Deserialize<Proposal>("""{"conflicts":[{"value":"Other"}]}""", AdaHttp.Json)!;
        await Assert.ThrowsAsync<InvalidOperationException>(() => api.ReviewAsync(conflict, accept: true));
        Assert.Empty(ada.Calls);
    }
}
