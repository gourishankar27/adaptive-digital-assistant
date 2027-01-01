using System.IO;
using System.Text.RegularExpressions;
using StorageFile=Windows.Storage.StorageFile;

namespace Ada.Desktop.Shell;

internal sealed record Track(string Root,string Relative,string Title,string Artist,string Album,string Version,string List,
    int Year,int Duration,long Size,long Modified)
{
    public string Name=>string.Join(" · ",new[]{Title,Artist,Version}.Where(s=>s!=""));
    public string Detail=>string.Join(" · ",new[]{Album,Year>0?Year.ToString():"",List,Duration>0?TimeSpan.FromSeconds(Duration).ToString("c"):""}.Where(s=>s!=""));
    public string Id=>Playing.Hash(Root,Relative,Size.ToString(),Modified.ToString());
}
internal sealed record AudioLibrary(string Root,Track[] Items);
internal interface IMusicSource
{
    Task<AudioLibrary> Index(string root,CancellationToken stop);
}
internal sealed class LocalRecordings:IMusicSource
{
    internal static bool DirectoryAllowed(string path)
    {
        if(!Path.IsPathFullyQualified(path) || path.StartsWith(@"\\") || !Directory.Exists(path))return false;
        var folder=new DirectoryInfo(path);
        if(folder.Parent==null || new DriveInfo(folder.Root.FullName).DriveType is not (DriveType.Fixed or DriveType.Removable))return false;
        for(var d=folder;d!=null;d=d.Parent)
            if((d.Attributes&(FileAttributes.ReparsePoint|FileAttributes.Offline))!=0)return false;
        return true;
    }
    internal static bool Allowed(string root,string file)
    {
        if(!DirectoryAllowed(root) || !Path.IsPathFullyQualified(file) || file.StartsWith(@"\\") ||
           file.AsSpan(2).Contains(':') || !File.Exists(file) || !DirectoryAllowed(Path.GetDirectoryName(file)!))return false;
        var rel=Path.GetRelativePath(root,file);
        return !Path.IsPathRooted(rel) && !rel.StartsWith("..") &&
            (File.GetAttributes(file)&(FileAttributes.ReparsePoint|FileAttributes.Offline))==0 &&
            Path.GetExtension(file).ToLowerInvariant() is ".mp3" or ".flac" or ".wav" or ".m4a" or ".wma" or ".mp4";
    }
    internal static FileStream Hold(Track item)
    {
        var path=Path.GetFullPath(Path.Combine(item.Root,item.Relative));
        if(!Allowed(item.Root,path))throw new InvalidDataException();
        var handle=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read);
        try
        {
            if(handle.Length!=item.Size || File.GetLastWriteTimeUtc(handle.SafeFileHandle).Ticks!=item.Modified ||
                !Allowed(item.Root,path))throw new InvalidDataException();
            return handle;
        }
        catch {handle.Dispose();throw;}
    }
    private static string Short(string? raw)=>new((raw??"").Where(ch=>!char.IsControl(ch) &&
        char.GetUnicodeCategory(ch)!=System.Globalization.UnicodeCategory.Format).Take(160).ToArray());

    public async Task<AudioLibrary> Index(string root,CancellationToken stop)
    {
        if(!DirectoryAllowed(root))throw new InvalidDataException();
        var options=new EnumerationOptions{IgnoreInaccessible=true,RecurseSubdirectories=true,MaxRecursionDepth=8,
            AttributesToSkip=FileAttributes.System|FileAttributes.Hidden|FileAttributes.ReparsePoint|FileAttributes.Offline};
        var result=new List<Track>();
        foreach(var path in Directory.EnumerateFiles(root,"*",options).Take(10000))
        {
            stop.ThrowIfCancellationRequested();
            if(result.Count==2000)break;
            try
            {
                if(!Allowed(root,path))continue;
                var file=new FileInfo(path);
                var stamp=file.LastWriteTimeUtc.Ticks;
                var size=file.Length;
                if(size<1 || size>4L*1024*1024*1024)continue;
                var entry=await StorageFile.GetFileFromPathAsync(path).AsTask(stop);
                var tags=await entry.Properties.GetMusicPropertiesAsync().AsTask(stop);
                var title=Short(string.IsNullOrWhiteSpace(tags.Title)?Path.GetFileNameWithoutExtension(path):tags.Title);
                var version=Regex.Match(title+" "+file.Name,@"\b(live|cover|remix|instrumental|loop|acoustic|original)\b",RegexOptions.IgnoreCase);
                var folder=Short(file.Directory!.Name);
                var item=new Track(root,Path.GetRelativePath(root,path).Replace('\\','/'),title,Short(tags.Artist),Short(tags.Album),
                    version.Success?version.Value.ToLowerInvariant():"studio",folder,(int)tags.Year,(int)tags.Duration.TotalSeconds,size,stamp);
                using var verify=Hold(item);
                if(title!="" && item.Duration is >=0 and <=604800)result.Add(item);
            }
            catch(Exception e) when(e is not (OperationCanceledException or OutOfMemoryException)){}
        }
        return new(root,[..result]);
    }
}
