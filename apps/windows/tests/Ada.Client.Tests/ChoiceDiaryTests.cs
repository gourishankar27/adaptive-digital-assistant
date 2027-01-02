using System.Text.Json;
namespace Ada.Client.Tests;

public class ChoiceDiaryTests
{
    [Fact]
    public async Task Diary_rejects_wrong_scope_stale_pages_and_illegitimate_undo()
    {
        var scope=Guid.NewGuid();
        var state=new FeatureState(1,7,0,scope,scope,false,false,"ready",[],true);
        var line=new DiaryEntry(Guid.NewGuid(),123,"wondered","What makes a reed vibrate?","I noticed a familiar sound.",null);
        var response=new ChoicePage(scope,0,7,[line],null);
        var server=new FakeAda {Route=call=>
        {
            if(!call.Path.StartsWith($"/v1/scopes/{scope:D}/choices",StringComparison.Ordinal))return null;
            Assert.NotNull(call.Token);
            return FakeAda.Json(JsonSerializer.Serialize(response,AdaHttp.Json));
        }};
        var (api,_)=await server.SignedInAsync();
        var page=await api.ChoicesAsync(state,scope,null,default);
        Assert.Equal(line,Assert.Single(page.Items));
        var undo=new MutationRow(Guid.NewGuid(),123,"automatic","automatic","claim",Guid.NewGuid(),null,true,true,"Some other change",null,null);
        foreach(var invalid in new[]{page with {ScopeId=Guid.NewGuid()},page with {Revision=8},page with {Epoch=1},
            page with {Items=[line with {Undo=undo}]},page with {Items=[line,line]},
            page with {Items=[line,line with {Id=Guid.NewGuid(),At=150}]}})
        {
            response=invalid;
            await Assert.ThrowsAsync<AdaException>(()=>api.ChoicesAsync(state,scope,null,default));
        }
    }
}
