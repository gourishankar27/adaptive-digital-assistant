using System.Text.RegularExpressions;
using Ada.Client;

namespace Ada.Desktop.Models;

internal static class TalkFlow
{
    private static readonly Regex Filler=new(@"^(?:(?:u+h+|u+m+|h+m+|e+r+m*|ah+|cough(?:ing)?|sigh|music|silence|noise|applause|inaudible|blank audio)\b|[\s\p{P}])+$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    private static readonly Regex Effect=new(@"\b(send|delete|open|write|save|launch|schedule|remind|create|approve|confirm|cancel|pay|post|buy|start|run|stop|move|email|download|install)\b",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    private static readonly Regex Ending=new(@"(?:[,—:…]|\.\.\.|\b(?:about|between|because|and|but|or|so|that|to|the|my|an?|with|when|for|of|if|like|from|until|where|into|is|then|as|than))$",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    private static readonly Regex NewQuestion=new(@"^(?:(?:who|what|why|how|when|where|can|could|do|did|would|is|are|will|tell|explain|please|another|instead|actually)\b|(?:yes|no|okay|tomorrow)[.!]?$)",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    public static bool Words(string value)=>!string.IsNullOrWhiteSpace(value) && !Filler.IsMatch(value.Trim());
    public static bool Restorable(string text,bool receipt)=>!receipt && Words(text) && !Effect.IsMatch(text) &&
        !Regex.IsMatch(text.Trim(),@"^(ok(ay)?|yes|no|mm[- ]?hm|uh[- ]?huh)[.!]?$",RegexOptions.IgnoreCase);

    public static bool Similar(string first,string next,long milliseconds)
    {
        if(milliseconds is <0 or >60000)return false;
        static string[] Terms(string s)=>Regex.Split(s.Trim().ToLowerInvariant(),@"[^\p{L}\p{N}]+").Where(x=>x.Length>0).ToArray();
        var left=Terms(first);
        var right=Terms(next);
        if(left.Length==0 || right.Length==0)return false;
        if(left.SequenceEqual(right))return true;
        // Bounded, order-sensitive overlap. Two different short answers stay separate.
        if(Math.Min(left.Length,right.Length)<3)return false;
        var pairs=left.Zip(left.Skip(1)).ToHashSet();
        var other=right.Zip(right.Skip(1)).ToHashSet();
        return 2*pairs.Intersect(other).Count()>=.8*(pairs.Count+other.Count) ||
            (Math.Abs(left.Length-right.Length)<=1 && left.Intersect(right).Count()==Math.Min(left.Length,right.Length));
    }

    public static bool Joinable(string one,string two,long ms)
    {
        var first=one.Trim();
        var next=two.Trim();
        if(ms is <0 or >20000 || first.Length+next.Length+1>AdaApi.MaxMessage ||
           first.Length==0 || !Words(next) || Effect.IsMatch(first) || Effect.IsMatch(next) ||
           next.Contains('\n') || first.Contains('\n') || NewQuestion.IsMatch(next))return false;
        if(Ending.IsMatch(first))return true;
        if(".?!。！？".Contains(first[^1]))return false;
        return Regex.IsMatch(next,@"^(?:and|or|but|because|which|as well as|including|instead of)\s+\S",RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    }
    public static string Append(string first,string next)
    {
        first=first.TrimEnd();next=next.TrimStart();
        return first+(first.Length>0 && next.Length>0 && !".,;:!?)]}".Contains(next[0])?" ":"")+next;
    }
    public static DraftOrigins Combine(DraftOrigins a,DraftOrigins b)
    {
        var left=a.Text.Trim();
        var right=b.Text.Trim();
        var text=Append(left,right);
        var prefix=a.Codes.Substring(a.Text.Length-a.Text.TrimStart().Length,left.Length);
        var suffix=b.Codes.Substring(b.Text.Length-b.Text.TrimStart().Length,right.Length);
        string space=text.Length>left.Length+right.Length?(prefix.EndsWith('T') && suffix.StartsWith('T')?"T":"?"):"";
        return new(text,prefix+space+suffix);
    }
    internal static bool Cancelled(StreamStatus state,Guid conversation,Guid request)=>
        state.Available && state.ConversationId==conversation && state.RequestId==request &&
        state is {Attempt:1,StreamState:"cancelled",Provisional:"",Result:{Attempt:1,Status:"failed",ErrorCode:"request_cancelled",Response:null}} &&
        state.Result.ConversationId==conversation && state.Result.RequestId==request;
}

internal sealed record JoinMark(Guid Original,int Attempt,int Boundary);

public sealed partial class ChatModel
{
    private bool joining,offeredJoin;
    private JoinMark? draftJoin;
    internal JoinMark? LastJoin=>turn?.Joined;
    internal bool HasJoinedDraft=>draftJoin!=null;
    public Command JoinThought {get;}
    internal bool Flow=>ScopeId is Guid sid && app.Mind.Enabled("talk_flow",sid);
    private bool ReadyToCombine(Turn mine)=>turn==mine && !app.Locked && app.Link==Link.Online && app.Page==Page.Chat &&
        selected?.Id==mine.Conversation && mine.Memory && UseMemory && mine.Original!=null && mine.First &&
        !mine.SawText && mine.Answer.Text.Length==0 && !Loading && !Listener.On && !Composing &&
        !Schedules.IsOpen && !Schedules.Pending && !Schedules.Busy && !Panel.Visible && Flow;

    public bool OfferJoin=>turn is {Active:true,Answer.State:RowState.Writing} mine && !joining &&
        app.Api?.Attempt is {Number:1} attempt && attempt.Request==mine.Request && draft.Length>0 &&
        ReadyToCombine(mine) && TalkFlow.Joinable(mine.Question,draft,Environment.TickCount64-mine.Started);
    private void UpdateJoin()
    {
        if(OfferJoin==offeredJoin)return;
        offeredJoin=!offeredJoin;
        Raise(nameof(OfferJoin));
    }

    private async Task JoinAsync()
    {
        if(!OfferJoin || turn is not {} mine || app.Api is not {} api || ScopeId is not Guid scope ||
            app.Mind.State is not {} grant || grant.ScopeId!=scope)return;
        var part=origins;
        var original=mine.Original!;
        var stop=mine.Stop.Token;
        joining=true;
        Raise(nameof(CanSend));UpdateJoin();
        try
        {
            var applied=false;
            await app.TryAsync(async live=>
            {
                var ack=await live.StopForJoinAsync(mine.Request,grant,stop);
                if(ack.RequestId!=mine.Request || ack.Attempt!=1 || ack.Outcome!="requested" || ack.ObservedState!="running")return;
                await mine.Ended.Task.WaitAsync(TimeSpan.FromSeconds(25),stop);
                if(!ReadyToCombine(mine) || live!=api || origins!=part || mine.Active || live.Session.Pending!=null)return;
                var result=await live.StatusAsync(mine.Request,stop);
                if(!TalkFlow.Cancelled(result,mine.Conversation,mine.Request)||!ReadyToCombine(mine)||origins!=part ||
                    app.Api!=live || mine.Answer.State!=RowState.NoAnswer || grant.Revision!=app.Mind.State?.Revision)return;
                var joined=TalkFlow.Combine(original,part);
                Vocabulary.Clear();
                Replace(joined);
                spoken|=mine.Spoken;
                draftJoin=new(mine.Request,1,mine.Question.Length);
                mine.Answer.Joined=true;
                mine.Answer.Problem="Stopped before answering. Review the combined draft.";
                applied=true;
                app.Notice="Review the combined draft before sending.";
            },_=>{});
            if(!applied && !stop.IsCancellationRequested && turn==mine && !app.Locked)
                app.Notice="The two messages stayed separate. Check the first answer before sending.";
        }
        catch(TimeoutException)
        {
            if(turn==mine && !app.Locked)app.Notice="The stop is unconfirmed. Your draft is still separate.";
        }
        finally
        {
            joining=false;
            Raise(nameof(CanSend));UpdateJoin();
        }
    }
}
