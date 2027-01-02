using System.Text.Json;

namespace Ada.Client.Tests;

public sealed class NewChatTests
{
    [Theory]
    [InlineData(null)]
    [InlineData("unknown")]
    [InlineData("ada-baseline-v6")]
    public async Task The_first_turn_requests_only_an_advertised_identity_prompt(string? advertised)
    {
        var person = Guid.NewGuid();
        var space = Guid.NewGuid();
        var fake = new FakeAda
        {
            Route = call => call.Path switch
            {
                "/v1/capabilities" => FakeAda.Json(JsonSerializer.Serialize(new
                {
                    api_version = "v1", authority = "server", chat = true, streaming = true,
                    new_chat_prompt_version = advertised
                })),
                "/v1/personalities" => FakeAda.Json($$"""[{"id":"{{person}}","name":"ADA"}]"""),
                "/v1/conversations" => FakeAda.Json($$"""{"id":"{{Guid.NewGuid()}}","title":"Kites","scope_id":"{{space}}"}"""),
                _ => null
            }
        };
        var (api, _) = await fake.SignedInAsync();
        var created = await api.CreateAsync("Kites", space);
        Assert.Equal(space, created.ScopeId);
        var call = Assert.Single(fake.Calls, x => x.Method == "POST");
        Assert.Equal("/v1/conversations", call.Path);
        using var json = JsonDocument.Parse(call.Body);
        Assert.Equal(person, json.RootElement.GetProperty("personality_id").GetGuid());
        Assert.Equal(space, json.RootElement.GetProperty("scope_id").GetGuid());
        if (advertised == "ada-baseline-v6")
            Assert.Equal(advertised, json.RootElement.GetProperty("prompt_version").GetString());
        else
            Assert.False(json.RootElement.TryGetProperty("prompt_version", out _));
    }
}
