using System.IO;
using System.Text.Json;
using System.Security.Cryptography;
using Ada.Desktop.Models;

namespace Ada.Client.Tests;

public class ReadingDeskTests
{
    [Fact]
    public void Local_input_is_bounded_and_passive()
    {
        var temp=Directory.CreateTempSubdirectory();
        try
        {
            var path=Path.Combine(temp.FullName,"lesson.txt");
            File.WriteAllBytes(path,Enumerable.Repeat((byte)'a',262144).ToArray());
            Assert.Equal(262144,ReviewPanel.ReadLocal(path,null,false).Bytes.Length);
            File.AppendAllText(path,"b");
            Assert.Throws<InvalidDataException>(()=>ReviewPanel.ReadLocal(path,null,false));
            var wrong=Path.ChangeExtension(path,".exe");
            Assert.Throws<InvalidDataException>(()=>ReviewPanel.ReadLocal(wrong,null,true));
            var fake=Path.ChangeExtension(path,".pdf");
            File.WriteAllText(fake,"Not a PDF.");
            Assert.Throws<InvalidDataException>(()=>ReviewPanel.ReadLocal(fake,null,true));
            Assert.Throws<InvalidDataException>(()=>ReviewPanel.ReadLocal(fake,null,false));
        }
        finally {temp.Delete(true);}
    }
    [Fact]
    public async Task Lost_receipt_is_checked_by_original_upload_id_without_a_retry()
    {
        var sid=Guid.NewGuid();
        var file=new ImportPlan(Guid.NewGuid(),Guid.NewGuid(),"lesson.md","text/markdown","sample"u8.ToArray());
        var state=new FeatureState(1,7,0,sid,sid,false,false,"ready",[],true);
        var uploads=0;
        var receipt=new Import(file.Id,file.SourceId,sid,Guid.NewGuid(),1,file.Filename,file.Media,6,
            Convert.ToHexStringLower(SHA256.HashData(file.Bytes)),"ready",1,null,"imported_untrusted",1,null);
        var server=new FakeAda{Route=call=>
        {
            if(call.Path=="/v1/scopes/"+sid+"/reading")
                return FakeAda.Json(JsonSerializer.Serialize(new Shelf(sid,0,7,100,10485760,262144,20,16,true),AdaHttp.Json));
            if(call.Path=="/v1/scopes/"+sid+"/documents/uploads/"+file.Id)
            {
                Assert.NotNull(call.Token);
                Assert.Equal("sample",call.Body);
                uploads++;
                throw new IOException("Receipt lost");
            }
            if(call.Path=="/v1/document-uploads/"+file.Id)
                return FakeAda.Json(JsonSerializer.Serialize(receipt,AdaHttp.Json));
            return null;
        }};
        var (api,_)=await server.SignedInAsync();
        var error=await Assert.ThrowsAsync<AdaException>(()=>api.UploadAsync(state,sid,file,default));
        Assert.Equal(Failure.Uncertain,error.Failure);
        Assert.Equal(receipt,await api.FileStatusAsync(sid,file,default));
        await Assert.ThrowsAsync<AdaException>(()=>api.FileStatusAsync(Guid.NewGuid(),file,default));
        Assert.Equal(1,uploads);
    }
}
