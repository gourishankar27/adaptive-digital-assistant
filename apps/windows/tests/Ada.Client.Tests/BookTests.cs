using Ada.Desktop.Shell;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Xml;

namespace Ada.Client.Tests;

public class BookTests
{
    [Fact]
    public void SplitsUtf8WithoutMovingCharacters()
    {
        string body="Preface\n# First\n"+string.Concat(Enumerable.Repeat("🙂中 ",140000))+"\n# Last\nEnd";
        var book=BookImporter.Parse("A",BookImporter.Chapters(body));
        Assert.Equal(body,string.Concat(book.Text));
        Assert.Equal(0,book.Parts.First().Chapter);
        Assert.Equal(2,book.Parts.Last().Chapter);
        int offset=0;
        foreach(var part in book.Parts)
        {
            Assert.Equal(offset,part.Offset);
            Assert.InRange(part.Size,1,204799);
            offset+=part.Size;
        }
        Assert.Equal(Encoding.UTF8.GetByteCount(body),offset);
        Assert.True(offset>1024*1024);
    }

    private static MemoryStream Package(string page="<html><body><p>Amber</p></body></html>",string? extra=null)
    {
        var file=new MemoryStream();
        using(var zip=new ZipArchive(file,ZipArchiveMode.Create,true))
        {
            void Add(string path,string data)
            {
                using var output=zip.CreateEntry(path).Open();
                output.Write(Encoding.UTF8.GetBytes(data));
            }
            Add("mimetype","application/epub+zip");
            Add("META-INF/container.xml","<container><rootfile full-path='text/package.opf'/></container>");
            Add("text/package.opf","<package><manifest><item id='a' media-type='application/xhtml+xml' href='a.xhtml'/>"+
                "<item id='b' media-type='application/xhtml+xml' href='b.xhtml'/></manifest>"+
                "<spine><itemref idref='b'/><itemref idref='a'/></spine></package>");
            Add("text/a.xhtml",page);
            Add("text/b.xhtml","<html><body>First</body></html>");
            if(extra!=null)Add(extra,"<ignored/>");
        }
        file.Position=0;
        return file;
    }
    [Fact]
    public void ReadsDeclaredSpine()
    {
        using var stream=Package();
        var book=BookImporter.Parse("Example",BookImporter.Spine(stream));
        Assert.Equal(new[]{"First","Amber"},book.Text);
    }
    [Theory]
    [InlineData("../note.xhtml")]
    [InlineData("text/%2e%2e/note.xhtml")]
    [InlineData("META-INF/encryption.xml")]
    [InlineData("text/A.xhtml")]
    [InlineData("C:/test.xhtml")]
    public void UnsafeArchives(string name)
    {
        using var stream=Package(extra:name);
        Assert.Throws<InvalidDataException>(()=>BookImporter.Spine(stream).ToArray());
    }
    [Theory]
    [InlineData("<a href='https://example.invalid'/>")]
    [InlineData("<object/>")]
    [InlineData("<script/>")]
    [InlineData("<a onclick='x()'/>")]
    public void ActiveMarkup(string html)
    {
        using var stream=Package("<html><body>"+html+"</body></html>");
        Assert.Throws<InvalidDataException>(()=>BookImporter.Spine(stream).ToArray());
    }
    [Fact]
    public void BoundExpansionAndRejectBadInput()
    {
        using var bomb=Package(new string('a',200000));
        Assert.Throws<InvalidDataException>(()=>BookImporter.Spine(bomb).ToArray());
        using var huge=Package(new string('a',BookImporter.Limit+1));
        Assert.Throws<InvalidDataException>(()=>BookImporter.Spine(huge).ToArray());
        using var corrupt=new MemoryStream("bad zip"u8.ToArray());
        Assert.Throws<InvalidDataException>(()=>BookImporter.Spine(corrupt).ToArray());
        using var entity=Package("<!DOCTYPE html [<!ENTITY x SYSTEM 'file:///unavailable'>]><html><body>&x;</body></html>");
        Assert.Throws<XmlException>(()=>BookImporter.Spine(entity).ToArray());
    }
}
