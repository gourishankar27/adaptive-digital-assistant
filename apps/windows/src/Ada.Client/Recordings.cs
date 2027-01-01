namespace Ada.Client;

public sealed record RecordingChoice(string Title,string Artist,string Album,string Kind,string Version,string Mood,bool Shuffle);
public sealed partial class AdaApi
{
    public async Task<RecordingChoice> DescribeRecordingAsync(Guid scope,FeatureState state,string text,CancellationToken stop)
    {
        Check(state.ScopeId==scope);
        var result=await session.SendAsync<RecordingChoice>(HttpMethod.Post,$"v1/scopes/{scope:D}/recording-choice",
            new{OperationId=Guid.NewGuid(),state.Epoch,ExpectedRevision=state.Revision,Request=text},stop,TimeSpan.FromSeconds(10));
        Check(result.Kind is "recording" or "playlist" or "album" or "any" && (!result.Shuffle || text.Contains("shuffle",StringComparison.OrdinalIgnoreCase)) &&
            new[]{result.Title,result.Artist,result.Album,result.Version,result.Mood}.All(f=>f is {Length:<=120} && text.Contains(f,StringComparison.OrdinalIgnoreCase)));
        return result;
    }
}
