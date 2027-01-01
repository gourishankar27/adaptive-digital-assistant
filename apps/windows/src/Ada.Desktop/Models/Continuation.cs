using Ada.Desktop.Voice;
using Ada.Client;

namespace Ada.Desktop.Models;

public sealed partial class ReaderModel
{
    private sealed record Checkpoint(MessageRow Answer,Guid Conversation,Guid Scope,string Text,SentenceReader Sentences);
    private Checkpoint? checkpoint;
    private Task player=Task.CompletedTask;
    private long interrupted;
    public Command ContinueDraft {get;}
    public Command Resume {get;}
    public bool CanContinue=>Playing && checkpoint is {} mark && IsCurrent(mark);
    public bool CanResume=>!Playing && checkpoint is {} mark && IsCurrent(mark) && !app.Listener.On;

    private bool IsCurrent(Checkpoint mark)=>app.Page==Page.Chat && app.Chat.Selected?.Id==mark.Conversation &&
        mark.Sentences.Pending && app.Mind.Enabled("continue_thought",mark.Scope) &&
        mark.Answer.State==RowState.Settled && mark.Answer.Text==mark.Text && app.Chat.Messages.Contains(mark.Answer);

    internal void OptionsChanged()
    {
        if(checkpoint is {} old && !IsCurrent(old)) Stop();
        RefreshMark();
    }

    private void RefreshMark()
    {
        Raise(nameof(CanContinue));
        Raise(nameof(CanResume));
    }

    private void Interrupt(bool restore)
    {
        var old=checkpoint;
        if(Playing)
        {
            StopCore();
            interrupted=Environment.TickCount64;
        }
        if(old is not null && IsCurrent(old))
        {
            if(restore)app.Chat.Continue(old.Answer);
        }
        else checkpoint=null;
        RefreshMark();
    }

    internal async Task DrainForInput(CancellationToken cancel)
    {
        Interrupt(false);
        try { await player.WaitAsync(TimeSpan.FromSeconds(2),cancel); }
        catch(TimeoutException) {throw new MicrophoneException("The speaker is still closing. Press the microphone again.");}
        if(Environment.TickCount64-interrupted<150)await Task.Delay(150,cancel);
        cancel.ThrowIfCancellationRequested();
        if(Playing)throw new MicrophoneException("Stop playback before speaking.");
    }

    private async Task ResumeAsync()
    {
        if(!CanResume || checkpoint is not {} mark)return;
        await app.TryAsync(async api=>
        {
            var reply=await api.RequestAsync(mark.Answer.RequestId);
            var consent=await api.FeaturesAsync(mark.Scope);
            if(!ReferenceEquals(checkpoint,mark) || app.Api!=api || !CanResume)return;
            if(reply.Status!="completed" || reply.Response!=mark.Text || reply.RequestId!=mark.Answer.RequestId ||
                reply.ConversationId!=mark.Conversation || !consent.Features.Any(x=>x.Feature=="continue_thought" && x.Effective))
            {
                Stop();
                app.Notice="Reopen the answer to check whether it can still be read.";
                return;
            }
            row=mark.Answer;
            row.Reading=true;
            await SpeakAsync(mark.Sentences);
        });
    }

    private async Task PlayAfter(Task previous,IVoice engine,SentenceReader reading,CancellationToken stop)
    {
        await previous;
        stop.ThrowIfCancellationRequested();
        await Task.Run(()=>reading.Play(engine.Speak,stop),stop);
    }

    private static async Task Released(Task task)
    {
        try { await task.ConfigureAwait(false); }
        catch(Exception error) when(error is not OutOfMemoryException) { /* Reported by SpeakAsync. */ }
    }
}

public sealed partial class ChatModel
{
    private Guid? repeat;
    private bool separately;
    public Command SendSeparately {get;}
    public bool CheckDuplicate=>repeat!=null;

    private void ResetRepeat()
    {
        repeat=null;
        Raise(nameof(CheckDuplicate));
    }

    private async Task ConfirmSeparate()
    {
        if(repeat==null || turn?.Request!=repeat || !CanSend || !app.Listener.CanExtend)return;
        ResetRepeat();
        separately=true;
        await SendAsync();
    }

    internal void Continue(MessageRow answer)
    {
        if(turn is not {Original:{} source} last || last.Answer!=answer || !last.First ||
           last.Conversation!=Selected?.Id || !app.Listener.CanExtend || draft.Length>0 ||
           !TalkFlow.Restorable(source.Text,Schedules.IsOpen || Schedules.Pending || Schedules.Busy || Panel.Visible))
        {
            app.Notice="The earlier answer or action stays in place. Continue in a separate draft.";
            return;
        }
        Replace(source);
        spoken=last.Spoken;
        app.Notice="The earlier answer stays in chat. Finish your thought here.";
    }
}
