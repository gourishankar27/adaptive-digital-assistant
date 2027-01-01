using Ada.Desktop.Shell;
using System.IO;

namespace Ada.Client.Tests;

public sealed class ShelfOutputTests
{
    [Fact]
    public void Interrupted_save_leaves_no_file_and_retry_preserves_existing_work()
    {
        var folder=Directory.CreateTempSubdirectory("ada-test-shelf-").FullName;
        var output=Path.Combine(folder,"draft.txt");
        try
        {
            using var cancel=new CancellationTokenSource();
            byte[] draft="A circuit like a river"u8.ToArray();
            Assert.Throws<OperationCanceledException>(()=>TermFile.WriteBytes(output,draft,".txt",cancel.Token,cancel.Cancel));
            Assert.Empty(Directory.GetFiles(folder));
            TermFile.WriteBytes(output,draft,".txt",default);
            Assert.Throws<InvalidDataException>(()=>TermFile.WriteBytes(output,[4,5],".txt",default));
            Assert.Equal(draft,File.ReadAllBytes(output));
        }
        finally { File.Delete(output); Directory.Delete(folder); }
    }
}
