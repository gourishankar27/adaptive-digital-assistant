using System.Text.RegularExpressions;

namespace Ada.Desktop.Voice;

/// <summary>Only an engine returning after playback can move the sentence boundary.</summary>
internal sealed class SentenceReader(string text,bool split=true)
{
    private readonly string[] parts=split
        ? Regex.Split(text,@"(?<!\b[A-Z]\.)(?<!\bDr\.)(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<=[.?!])\s+(?=[\p{Lu}\p{N}""“])")
        : [text];
    private int index;
    public int Index=>Volatile.Read(ref index);
    public bool Pending=>Index<parts.Length;
    public void Play(Action<string,CancellationToken> speak,CancellationToken stop)
    {
        while(!stop.IsCancellationRequested && Pending)
        {
            speak(parts[Index],stop);
            if(stop.IsCancellationRequested)return;
            Interlocked.Increment(ref index);
        }
    }
}
