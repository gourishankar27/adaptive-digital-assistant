@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

private const val DAY=86_400_000L
private val outsideChat=Regex(
    """@|\b(?:yes|confirm|approve|accept|delete|send|open|buy|purchase|move|transfer|run|install|execute|gmail|e-?mails?|inbox|calendar|appointments?|meetings?|schedule|play)\b""",
    RegexOption.IGNORE_CASE,
)
fun offlineTextAllowed(text:String)=text.isNotBlank() && text.length<=8000 &&
    text.codePointCount(0,text.length)<=4000 && '\u0000' !in text &&
    text.toByteArray().decodeToString()==text && !outsideChat.containsMatchIn(text)

@Serializable data class OfflineTarget(
    val identity:SessionIdentity,val epoch:Long,val device:UUID,val conversation:UUID,val scope:UUID
) {
    init { require(epoch>=0) }
    fun newDraft(text:String,now:Long)=OfflineDraft(this,UUID.randomUUID(),text,now,now+DAY)
    override fun toString()="OfflineTarget(redacted)"
}

@Serializable data class OfflineDraft(
    val target:OfflineTarget,val request:UUID,val text:String,val createdAt:Long,val expiresAt:Long
) {
    init { require(offlineTextAllowed(text) && createdAt in 1..Long.MAX_VALUE-DAY && expiresAt==createdAt+DAY) }
    fun fresh(active:OfflineTarget,now:Long)=target==active && now in createdAt until expiresAt
    fun edit(newText:String)=copy(text=newText,request=UUID.randomUUID())
    fun pending()=PendingMessage(target.identity,target.conversation,ChatInputDto(request,text,use_memory=false))
    override fun toString()="OfflineDraft(redacted)"
}

@Serializable data class OfflineState(val target:OfflineTarget,val draft:OfflineDraft?=null) {
    init {require(draft==null || draft.target==target)}
}
enum class DispatchChoice { Recover, Block, Send }
fun dispatchChoice(draft:OfflineDraft,result:ApiResult<RequestDto>)=when(result){
    is ApiResult.Failure->if(result.reason==ApiFailure.NotFound) DispatchChoice.Send else DispatchChoice.Block
    is ApiResult.Success->with(result.value) {
        if(request_id==draft.request && conversation_id==draft.target.conversation &&
           input_trust=="user_explicit" && observedState!=ObservedRequestState.Unknown)
            DispatchChoice.Recover else DispatchChoice.Block
    }
}
fun timerSeconds(minutes:String)=minutes.toIntOrNull()?.takeIf{it in 1..1440}?.times(60)
fun clockRequest(seconds:Int,resolved:Boolean,confirmed:Boolean)=seconds in 1..86400 && resolved && confirmed
class ForegroundTimer(private val start:Long,private val seconds:Int) {
    init { require(start>=0 && seconds in 1..86400) }
    fun remaining(now:Long):Int=if(now<start) 0 else (seconds-(now-start)/1000L).coerceAtLeast(0).toInt()
}
