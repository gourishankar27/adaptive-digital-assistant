using Ada.Client;
using System.IO;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Xml;
using System.Xml.Linq;

namespace Ada.Desktop.Shell;

internal record BookUpload(string Title,BookSpec[] Parts,string[] Text);
internal static class BookImporter
{
    internal const int Limit=20*1024*1024;
    private static readonly UTF8Encoding Utf=new(false,true);
    private static void Ensure(bool valid)
    {
        if(!valid)throw new InvalidDataException();
    }

    internal static BookUpload Read(string path)
    {
        string ext=Path.GetExtension(path).ToLowerInvariant();
        Ensure(ext is ".txt" or ".md" or ".markdown" or ".epub");
        using var file=File.OpenRead(TermFile.Local(path,true,ext));
        Ensure(file.Length is >0 and <=Limit);
        var title=Path.GetFileNameWithoutExtension(path);
        Ensure(title.Length is >0 and <=120);
        if(ext==".epub")return Parse(title,Spine(file));
        var raw=new byte[file.Length];
        file.ReadExactly(raw);
        return Parse(title,Chapters(Utf.GetString(raw)));
    }

    internal static IEnumerable<(int,string)> Chapters(string text)
    {
        var matches=Regex.Matches(text,@"(?im)^(?:#{1,2}[ \t]+[^\r\n]+|chapter[ \t]+(?:[0-9]+|[a-z]+)\b[^\r\n]*)");
        Ensure(matches.Count<=101);
        if(matches.Count==0){yield return (1,text);yield break;}
        int n=0;
        if(!string.IsNullOrWhiteSpace(text[..matches[0].Index]))yield return (0,text[..matches[0].Index]);
        for(int i=0;i<matches.Count;i++)
        {
            var end=i+1<matches.Count?matches[i+1].Index:text.Length;
            bool front=n==0 && Regex.IsMatch(matches[i].Value,@"(?i)^#+\s+(preface|contents|foreword|front matter)\b");
            yield return (front?0:++n,text[(i==0 && string.IsNullOrWhiteSpace(text[..matches[0].Index])?0:matches[i].Index)..end]);
        }
    }

    internal static BookUpload Parse(string title,IEnumerable<(int Chapter,string Text)> chapters)
    {
        List<string> texts=[];
        List<BookSpec> parts=[];
        int offset=0;
        foreach(var (chapter,body) in chapters)
        {
            Ensure(!body.Any(c=>c<32 && c is not ('\t' or '\r' or '\n') || c==127));
            var bytes=Utf.GetBytes(body);
            Ensure(offset+bytes.Length<=Limit);
            for(int start=0;start<bytes.Length;)
            {
                var end=Math.Min(start+192*1024,bytes.Length);
                if(end<bytes.Length)
                {
                    var tail=bytes.AsSpan(end-32768,32768);
                    int last=tail.LastIndexOf((byte)'\n');
                    if(last<0)last=tail.LastIndexOf((byte)' ');
                    if(last>=0)end=end-tail.Length+last+1;
                    while((bytes[end]&0xc0)==0x80)end--;
                }
                var slice=bytes.AsSpan(start,end-start);
                var text=Utf.GetString(slice);
                Ensure(!string.IsNullOrWhiteSpace(text) && parts.Count<100);
                texts.Add(text);
                parts.Add(new(chapter,offset,slice.Length,Convert.ToHexStringLower(SHA256.HashData(slice))));
                offset+=slice.Length;
                start=end;
            }
        }
        Ensure(parts.Count>0 && parts[^1].Chapter>0);
        return new(title,[..parts],[..texts]);
    }

    // Resolve container paths without an operating system path or a network URI.
    private static string Location(string name)
    {
        Ensure(name.Length is >0 and <=512 && !name.Any(char.IsControl) &&
            name.IndexOfAny(['\\',':','%','?','#'])<0 && name==name.Normalize() &&
            name.Split('/').All(seg=>seg is not ("" or "." or "..") && seg.Trim()==seg));
        return name;
    }

    private static XDocument Xml(byte[] raw)
    {
        using var stream=new MemoryStream(raw);
        var settings=new XmlReaderSettings { DtdProcessing=DtdProcessing.Prohibit,XmlResolver=null,MaxCharactersInDocument=Limit };
        int nodes=0;
        using(var scan=XmlReader.Create(stream,settings))
            while(scan.Read())
            {
                nodes+=1+scan.AttributeCount;
                Ensure(nodes<=150000 && scan.Depth<=64 && scan.NodeType!=XmlNodeType.ProcessingInstruction);
            }
        stream.Position=0;
        using var reader=XmlReader.Create(stream,settings);
        var doc=XDocument.Load(reader,LoadOptions.PreserveWhitespace);
        foreach(var element in doc.Descendants())
        {
            Ensure(element.Name.LocalName.ToLowerInvariant() is not
                ("script" or "style" or "link" or "svg" or "img" or "object" or "embed" or "iframe" or "base" or "form" or "include"));
            foreach(var att in element.Attributes().Where(x=>!x.IsNamespaceDeclaration))
            {
                var name=att.Name.LocalName.ToLowerInvariant();
                Ensure(!name.StartsWith("on",StringComparison.Ordinal) && name is not
                    ("src" or "srcset" or "style" or "base" or "poster" or "action" or "http-equiv" or "data"));
                if(name=="href" && !att.Value.StartsWith('#'))Location(att.Value.Split('#')[0]);
            }
        }
        return doc;
    }

    internal static IEnumerable<(int,string)> Spine(Stream stream)
    {
        using var zip=new ZipArchive(stream,ZipArchiveMode.Read,true,Utf);
        Ensure(zip.Entries.Count is >=4 and <=512);
        Dictionary<string,byte[]> files=new(StringComparer.OrdinalIgnoreCase);
        long total=0;
        foreach(var entry in zip.Entries)
        {
            Ensure(!entry.IsEncrypted && entry.Length is >=0 and <=Limit && (total+=entry.Length)<=Limit &&
                entry.Length<=100*Math.Max(1,entry.CompressedLength));
            if(entry.FullName.EndsWith('/')){Location(entry.FullName[..^1]);Ensure(entry.Length==0);continue;}
            var path=Location(entry.FullName);
            Ensure(!path.Equals("META-INF/encryption.xml",StringComparison.OrdinalIgnoreCase));
            Ensure(path=="mimetype" || path=="META-INF/container.xml" || Path.GetExtension(path) is ".opf" or ".xhtml");
            var raw=new byte[entry.Length];
            using var source=entry.Open();
            source.ReadExactly(raw);
            Ensure(source.ReadByte()==-1 && Checksum(raw)==entry.Crc32 && files.TryAdd(path,raw));
        }
        byte[] Get(string path)=>files.TryGetValue(path,out var data)?data:throw new InvalidDataException();
        Ensure(Get("mimetype").AsSpan().SequenceEqual("application/epub+zip"u8));
        static string Attr(XElement e,string name)=>e.Attribute(name)?.Value??throw new InvalidDataException();
        var roots=Xml(Get("META-INF/container.xml")).Descendants().Where(e=>e.Name.LocalName=="rootfile").ToList();
        Ensure(roots.Count==1);
        var package=Location(Attr(roots[0],"full-path"));
        var prefix=package[..(package.LastIndexOf('/')+1)];
        var opf=Xml(Get(package));
        Ensure(opf.Root?.Name.LocalName=="package");
        var map=new Dictionary<string,string>();
        foreach(var item in opf.Descendants().Where(x=>x.Parent?.Name.LocalName=="manifest" && x.Name.LocalName=="item"))
        {
            Ensure(Attr(item,"media-type")=="application/xhtml+xml");
            var href=Location(prefix+Location(Attr(item,"href")));
            Ensure(href.EndsWith(".xhtml",StringComparison.Ordinal) && map.TryAdd(Attr(item,"id"),href));
            Get(href);
        }
        Dictionary<string,(bool Front,string Text)> pages=new();
        foreach(var path in files.Keys.Where(x=>x.EndsWith(".xhtml",StringComparison.Ordinal)))
        {
            var page=Xml(Get(path));
            var bodies=page.Descendants().Where(x=>x.Name.LocalName=="body").ToList();
            Ensure(bodies.Count==1);
            var body=bodies[0];
            var front=body.DescendantsAndSelf().Attributes().Any(a=>a.Name.LocalName=="type" &&
                a.Value.Split(' ').Any(s=>s is "frontmatter" or "preface" or "toc" or "titlepage"));
            var projected=new StringBuilder();
            foreach(var node in body.DescendantNodes())
            {
                if(node is XElement e && e.Name.LocalName is "p" or "br" or "li" or "h1" or "h2" or "section")
                    projected.AppendLine();
                if(node is XText text)projected.Append(text.Value);
            }
            pages.Add(path,(front,projected.ToString().Trim()));
        }
        int chapter=0;
        HashSet<string> seen=[];
        foreach(var reference in opf.Descendants().Where(x=>x.Parent?.Name.LocalName=="spine" && x.Name.LocalName=="itemref"))
        {
            if(reference.Attribute("linear")?.Value=="no")continue;
            if(!map.TryGetValue(Attr(reference,"idref"),out var path) || !seen.Add(path))throw new InvalidDataException();
            var page=pages[path];
            Ensure(!page.Front || chapter==0);
            yield return (page.Front?0:++chapter,page.Text);
        }
    }

    private static uint Checksum(byte[] data)
    {
        uint value=uint.MaxValue;
        foreach(byte b in data)
        {
            value^=b;
            for(int i=0;i<8;i++)value=(value&1)==0?value>>1:(value>>1)^0xedb88320;
        }
        return ~value;
    }
}
