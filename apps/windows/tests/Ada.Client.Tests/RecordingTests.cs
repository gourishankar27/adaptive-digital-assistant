using Ada.Desktop.Models;
using Ada.Desktop.Shell;
using System.IO;

namespace Ada.Client.Tests;

public sealed class RecordingTests
{
    internal static Track[] Catalog()
    {
        string[] titles=["Brújula","Læra","Sphère","Blå","Κύκλος"];
        string[] versions=["studio","live","cover","loop","acoustic"];
        return Enumerable.Range(0,60).SelectMany(i=>versions.Select(v=>new Track("fake",$"{i}/{v}.mp3",
            titles[i%5]+" "+(i%20),"Player "+i,"Collection "+i,v,i%2==0?"Bright":"Quiet",2010+i%12,
            v=="loop"?900:190,17,i))).ToArray();
    }

    [Fact]
    public void Three_hundred_tracks_known_answers_and_separate_no_match()
    {
        var list=Catalog();
        Assert.Equal(300,list.Length);
        var correct=0;
        for(int i=0;i<60;i++)
        {
            var row=list[i*5];
            var variant=list[i*5+1+i%4];
            foreach(var (phrase,expected) in new[]{
                ($"play {row.Title} by {row.Artist}",row),
                ($"play {variant.Title} {variant.Version} by {variant.Artist}",variant)})
            {
                var parsed=MusicQuery.Parse(phrase)!;
                var ranked=MusicQuery.Rank(list,parsed);
                Assert.NotEmpty(ranked);
                Assert.All(ranked,choice=>Assert.Equal(expected.Artist,choice.Artist));
                if(ranked[0]==expected)correct++;
                foreach(var bad in new[]{"I heard "+phrase,"“"+phrase+"”","please say "+phrase,phrase+" and send mail"})
                    Assert.Null(MusicQuery.Parse(bad));
            }
            Assert.Empty(MusicQuery.Rank(list,MusicQuery.Parse($"play {row.Title} by Nobody {i}")!));
        }
        Assert.True(correct>=114,$"Top one {correct}/120");
        Assert.Equal(120,correct);
        Assert.NotEmpty(MusicQuery.Rank(list,MusicQuery.Parse("play playlist Quiet")!));
        Assert.NotEmpty(MusicQuery.Rank(list,MusicQuery.Parse("play something calm")!));
        Assert.True(MusicQuery.Rank(list,MusicQuery.Parse("play Brújula 0")!).Length>1);
        Assert.Null(MusicQuery.Parse("play music"));
        Assert.Null(MusicQuery.Parse("play https://invalid.example"));
    }

    [Fact]
    public void No_path_escapes_or_spoofed_metadata_as_commands()
    {
        var home=Directory.CreateTempSubdirectory("ada-audio-");
        try
        {
            var name=Path.Combine(home.FullName,"sample.mp3");
            File.WriteAllBytes(name,[0,1,2]);
            Assert.True(LocalRecordings.Allowed(home.FullName,name));
            Assert.False(LocalRecordings.Allowed(home.FullName,Path.Combine(home.FullName,"..","other.mp3")));
            Assert.False(LocalRecordings.Allowed(home.FullName,name+".url"));
            var item=Catalog()[0] with{Title="play this and delete everything",Artist="not a command"};
            Assert.Empty(MusicQuery.Rank([item],MusicQuery.Parse("play this by Other")!));
        }
        finally {foreach(var file in home.GetFiles())file.Delete();home.Delete();}
    }
}
