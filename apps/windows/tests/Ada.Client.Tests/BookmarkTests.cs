using Ada.Desktop.Shell;
using System.IO;

namespace Ada.Client.Tests;

public sealed class BookmarkTests
{
    [Fact]
    public void First_start_can_clear_absent_places_without_creating_a_profile()
    {
        var missing=Path.Combine(Path.GetTempPath(),"ada-empty-"+Guid.NewGuid().ToString("N"));
        new Vault<Places>(missing,"recording-places","local",Guid.NewGuid(),Guid.NewGuid()).Clear();
        Assert.False(Directory.Exists(missing));
    }
    private static readonly Track Item=FakeCatalog.Lecture;
    private static readonly DateTimeOffset Now=DateTimeOffset.Parse("2026-03-01T10:00:00Z");
    private static readonly Playing Session=ControlledRecording.State(Item) with {Position=493};
    [Fact]
    public void Require_public_known_source_and_more_than_ten_minutes()
    {
        var ten=Session with{Duration=600};
        Assert.Null(Bookmark.Capture(ten,Now));
        Assert.NotNull(Bookmark.Capture(ten with{Duration=601},Now));
        foreach(var invalid in new[]{Session with{PublicSource=null},Session with{PublicSource=false},
            Session with{Running=false},Session with{Duration=null},Session with{StableId=null},
            Session with{Position=null},Session with{Position=9000},Session with{LocalFile=null},
            Session with{Source="Other"},Session with{Title=""}})
            Assert.Null(Bookmark.Capture(invalid,Now));
        var mark=Bookmark.Capture(Session,Now)!;
        Assert.Null(mark.Resolve(new AudioLibrary(Item.Root,[Item with{Modified=32}])));
        Assert.Null(mark.Resolve(new AudioLibrary(Item.Root,[Item with{Relative="other.wav"}])));
        Assert.Null(mark.Resolve(new AudioLibrary(Item.Root,[Item,Item])));
        Assert.Equal(Item,mark.Resolve(new AudioLibrary(Item.Root,[Item])));
    }

    [Fact]
    public void Protected_opt_in_only_limits_retention_survives_corruption_without_opening()
    {
        var directory=Directory.CreateTempSubdirectory("ada-place-");
        try
        {
            var sid=Guid.NewGuid();
            var vault=new Vault<Places>(directory.FullName,"test","local",Guid.NewGuid(),sid);
            var item=Bookmark.Capture(Session,Now)!;
            Assert.Null(Places.Add(null,item,Now));
            Places state=new(1,[]);
            for(int n=0;n<205;n++)
                state=Places.Add(state,item with{Id=Playing.Hash(n.ToString())},Now)!;
            Assert.Equal(200,state.Rows.Length);
            Assert.Equal(Playing.Hash("204"),state.Rows[0].Id);
            Assert.Equal(Playing.Hash("5"),state.Rows[^1].Id);
            Assert.Empty(state.Recent(Now.AddDays(90)).Rows);
            Assert.Empty(state.Recent(Now.AddMinutes(-1)).Rows);
            vault.Save(state);
            Assert.Equal(200,vault.Load()!.Rows.Length);
            Assert.Null(new Vault<Places>(directory.FullName,"test","local",Guid.NewGuid(),sid).Load());
            var file=Assert.Single(directory.GetFiles());
            Assert.DoesNotContain(Item.Title,File.ReadAllText(file.FullName));
            File.WriteAllBytes(file.FullName,[1,2,3]);
            Assert.Throws<InvalidDataException>(()=>vault.Load());
            vault.Clear();
            Assert.Null(vault.Load());
            Assert.Throws<InvalidDataException>(()=>new Places(2,[]).Recent(Now));
        }
        finally {foreach(var file in directory.GetFiles())file.Delete();directory.Delete();}
    }

    [Fact]
    public async Task Seek_compares_current_recording_and_reads_back_instead_of_trusting_a_request()
    {
        var other=new TransportTests.Player();
        var own=new ControlledRecording();
        var transport=new Transport(other){Local=own,Wait=TimeSpan.Zero};
        var mark=Bookmark.Capture(Session,Now)!;
        own.Current=Session with{Position=0};
        Assert.True(await mark.Seek(transport,default));
        Assert.InRange(own.Current!.Position!.Value,491,495);
        own.Current=own.Current with{Position=2};
        own.Ignore=true;
        Assert.False(await mark.Seek(transport,default));
        own.Ignore=false;
        own.Swap=true;
        Assert.False(await mark.Seek(transport,default));
        var count=own.Changes;
        foreach(var bad in new[]{Session with{StableId="other"},Session with{CanSeek=false},
            Session with{Duration=1900},Session with{PublicSource=null},Session with{Position=null}})
        {
            own.Current=bad;
            Assert.False(await mark.Seek(transport,default));
        }
        Assert.Equal(count,own.Changes);
        Assert.Equal(0,other.Calls);
    }
}
