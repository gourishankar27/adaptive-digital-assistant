using Ada.Desktop.Shell;
using System.IO;
using System.Text;

namespace Ada.Client.Tests;

public sealed class DictionaryTests
{
    [Fact]
    public void Readable_bounded_round_trip_and_hostile_file_rejection()
    {
        Term[] data=Enumerable.Range(1,300).Select(i=>new Term("Node"+i,"Étude","example","studio")).ToArray();
        var raw=TermFile.Encode(data);
        Assert.Equal(data,TermFile.Decode(raw));
        Assert.Throws<DecoderFallbackException>(()=>TermFile.Decode([0xff,0xfe,0xff]));
        var example=Encoding.UTF8.GetString(TermFile.Encode([data[0]]));
        foreach(var s in new[] { example.Replace("v1","v3"),example.Replace("example","ex\tample"),
            example.Replace("studio","stu\u0007dio"),example+"node1\tDifferent\t\t\n",example.Replace("Node","=Node")})
            Assert.Throws<InvalidDataException>(()=>TermFile.Decode(Encoding.UTF8.GetBytes(s)));
        Assert.Throws<InvalidDataException>(()=>TermFile.Decode(new byte[270000]));
        Assert.Throws<InvalidDataException>(()=>TermFile.Encode([..data,new Term("x","test")]));
        foreach(string invalid in new[]{@"\\host\folder\terms.tsv",@"C:\folder\..\terms.tsv",@"\\?\C:\terms.tsv",
            @"C:\CON.tsv",@"C:\folder\terms:stream.tsv","evil.tsv"})
            Assert.Throws<InvalidDataException>(()=>TermFile.Local(invalid,false));
    }

    [Fact]
    public void Interrupted_export_does_not_replace_or_leave_a_partial_file()
    {
        var dir=Directory.CreateTempSubdirectory("ada-words-synthetic-").FullName;
        var name=Path.Combine(dir,"sample.tsv");
        Term[] data=[new("KF","Kalman filter")];
        try
        {
            using var cancel=new CancellationTokenSource();
            Assert.Throws<OperationCanceledException>(()=>TermFile.Export(name,data,cancel.Token,cancel.Cancel));
            Assert.Empty(Directory.GetFiles(dir));
            TermFile.Export(name,data,default);
            Assert.Throws<InvalidDataException>(()=>TermFile.Export(name,[new("KF","Other")],default));
            Assert.Equal(data,TermFile.Read(name));
        }
        finally { File.Delete(name); Directory.Delete(dir); }
    }
}
