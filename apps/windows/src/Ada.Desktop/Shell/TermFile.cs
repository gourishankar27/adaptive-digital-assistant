using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Shell;

internal static class TermFile
{
    private const string Header="ADA Words v1\tterm\tmeaning\theard\tcontext";
    private const int Limit=256*1024;
    private static readonly UTF8Encoding Strict=new(false,true);
    internal static string Local(string path,bool read,string extension=".tsv")
    {
        if (path.Length>240 || !Regex.IsMatch(path,@"^[A-Za-z]:\\") || path.AsSpan(2).Contains(':') ||
            !path.EndsWith(extension,StringComparison.OrdinalIgnoreCase) || path.Any(char.IsControl) ||
            path!=Path.GetFullPath(path) || new DriveInfo(path[..3]).DriveType!=DriveType.Fixed)
            throw new InvalidDataException();
        var parts=path[3..].Split('\\');
        foreach (var part in parts)
            if (part.Length==0 || part!=part.Trim().TrimEnd('.') || part.IndexOfAny(Path.GetInvalidFileNameChars())!=-1 ||
                Regex.IsMatch(part,@"^(con|prn|aux|nul|conin\$|conout\$|(lpt|com)[0-9¹²³])(\.|$)",RegexOptions.IgnoreCase))
                throw new InvalidDataException();
        for (var p=Path.GetDirectoryName(path);p!=null;p=Path.GetDirectoryName(p))
            if (!Directory.Exists(p) || File.GetAttributes(p).HasFlag(FileAttributes.ReparsePoint)) throw new InvalidDataException();
        if (read ? !File.Exists(path) || File.GetAttributes(path).HasFlag(FileAttributes.ReparsePoint)
                 : File.Exists(path) || Directory.Exists(path)) throw new InvalidDataException();
        return path;
    }

    internal static Term[] Read(string path)
    {
        using var input=new FileStream(Local(path,true),FileMode.Open,FileAccess.Read,FileShare.Read);
        if (input.Length is <= 0 or > Limit) throw new InvalidDataException();
        var bytes=new byte[input.Length];
        input.ReadExactly(bytes);
        return Decode(bytes);
    }
    internal static Term[] Decode(byte[] bytes)
    {
        if (bytes.Length>Limit) throw new InvalidDataException();
        string body=Strict.GetString(bytes).Replace("\r\n","\n");
        var lines=(body.EndsWith('\n') ? body[..^1] : body).Split('\n');
        if (lines.Length is <2 or >301 || lines[0]!=Header) throw new InvalidDataException();
        HashSet<string> seen=new(StringComparer.OrdinalIgnoreCase);
        List<Term> terms=[];
        foreach (string line in lines.Skip(1))
        {
            string[] fields=line.Split('\t');
            if (fields.Length!=4 || fields[0].Length is 0 or >64 || fields[1].Length is 0 or >128 ||
                fields[2].Length>90 || fields[3].Length>48 || !seen.Add(fields[0].Normalize()) ||
                fields.Any(x=>x!=x.Trim() || x.Any(char.IsControl) || Regex.IsMatch(x,@"^[=+@\-]|\p{Cf}|\p{Zl}|\p{Zp}")))
                throw new InvalidDataException();
            terms.Add(new(fields[0],fields[1],fields[2],fields[3]));
        }
        return terms.ToArray();
    }
    internal static byte[] Encode(Term[] terms)
    {
        var data=Strict.GetBytes(Header+"\n"+string.Concat(terms.Select(v=>$"{v.TermText}\t{v.Meaning}\t{v.Heard}\t{v.Context}\n")));
        if (!Decode(data).SequenceEqual(terms)) throw new InvalidDataException();
        return data;
    }
    internal static void Export(string path,Term[] entries,CancellationToken ct,Action? written=null)
    {
        WriteBytes(path,Encode(entries),".tsv",ct,written);
    }
    internal static void WriteBytes(string path,byte[] data,string extension,CancellationToken ct,Action? written=null)
    {
        if(extension is not (".tsv" or ".json" or ".txt" or ".png") || data.Length>Limit)throw new InvalidDataException();
        ct.ThrowIfCancellationRequested();
        var target=Local(path,false,extension);
        var staging=Path.Combine(Path.GetDirectoryName(target)!,Guid.NewGuid().ToString("N")+".partial");
        var mine=false;
        try
        {
            using (var output=new FileStream(staging,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            {
                mine=true;
                output.Write(data);
                output.Flush(true);
            }
            written?.Invoke();
            Local(target,false,extension);
            ct.ThrowIfCancellationRequested();
            File.Move(staging,target,overwrite:false);
            mine=false;
        }
        finally { if (mine) File.Delete(staging); }
    }
}
