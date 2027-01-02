using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace Ada.Desktop.Shell;

/// <summary>Whole, atomic DPAPI documents bound to the Windows profile, server, ADA owner and space.</summary>
internal sealed class Vault<T> where T:class
{
    private readonly string root,path;
    private readonly byte[] entropy;
    public Vault(string root,string purpose,string server,Guid owner,Guid scope)
    {
        if(owner==Guid.Empty || scope==Guid.Empty || string.IsNullOrWhiteSpace(server))throw new InvalidDataException();
        this.root=Path.GetFullPath(root);
        entropy=SHA256.HashData(Encoding.UTF8.GetBytes($"ADA local v1\n{server}\n{owner:D}\n{scope:D}\n{purpose}"));
        path=Path.Combine(this.root,Convert.ToHexString(entropy)+".local");
    }

    private void Verify()
    {
        if(Directory.Exists(root) && File.GetAttributes(root).HasFlag(FileAttributes.ReparsePoint) ||
            File.Exists(path) && File.GetAttributes(path).HasFlag(FileAttributes.ReparsePoint))throw new InvalidDataException();
    }

    public T? Load()
    {
        Verify();
        if(!File.Exists(path))return null;
        try
        {
            if(new FileInfo(path).Length is <16 or >16*1024*1024)throw new InvalidDataException();
            var bytes=ProtectedData.Unprotect(File.ReadAllBytes(path),entropy,DataProtectionScope.CurrentUser);
            try { return JsonSerializer.Deserialize<T>(bytes)??throw new InvalidDataException(); }
            finally {CryptographicOperations.ZeroMemory(bytes);}
        }
        catch(Exception ex) when(ex is JsonException or CryptographicException) {throw new InvalidDataException("Unreadable local data.");}
    }

    public void Save(T data)
    {
        Directory.CreateDirectory(root);
        Verify();
        var temp=path+"."+Guid.NewGuid().ToString("N");
        var bytes=JsonSerializer.SerializeToUtf8Bytes(data);
        bool mine=false;
        try
        {
            var box=ProtectedData.Protect(bytes,entropy,DataProtectionScope.CurrentUser);
            if(box.Length>16*1024*1024)throw new InvalidDataException("Local storage limit.");
            using(var file=new FileStream(temp,FileMode.CreateNew,FileAccess.Write,FileShare.None))
            {
                mine=true;
                file.Write(box);
                file.Flush(true);
            }
            Verify();
            File.Move(temp,path,true);
            mine=false;
        }
        finally
        {
            CryptographicOperations.ZeroMemory(bytes);
            if(mine)File.Delete(temp);
        }
    }
    public void Clear()
    {
        Verify();
        try { File.Delete(path); }
        catch(DirectoryNotFoundException) when(!Directory.Exists(root)) { } // No profile on first start.
    }
}
