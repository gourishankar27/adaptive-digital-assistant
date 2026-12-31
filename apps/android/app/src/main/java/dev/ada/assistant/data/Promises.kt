@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import kotlinx.serialization.Serializable
import java.util.UUID

private val explicit=Regex("""I(?: will|'ll|’ll| promise to) (?:call|text|email|meet|send|finish|review|read|write|study|practice|submit|visit|pay|return|bring|buy|check|help|pick up) [\w][\w :\-]{0,260}[.!]?""",RegexOption.IGNORE_CASE)
private val ambiguous=Regex("""\b(if|or|unless|maybe|might|not|except|possibly|would|but|depending|probably|suppose|pretend|hypothetically|instead|perhaps|and|because)\b""",RegexOption.IGNORE_CASE)
const val PROMISE_NOTICE="ada-promise-notice-v1"
private val hint=Regex("""\bI(?:['’]ll| will| need to| have to| must|['’]m going to| am going to|['’]ve got to| promised)\b""",RegexOption.IGNORE_CASE)
/** With [wide], the server's model decides after the owner's tap. Without it only plain sentences are offered. */
fun possiblePromise(e:EventDto,now:Long,wide:Boolean=false)=e.role=="user" && e.trust_class=="user_explicit" &&
    e.request_status=="completed" && e.created_at in (now-86399999)..now &&
    (explicit.matches(e.content) && !ambiguous.containsMatchIn(e.content) ||
        wide && e.content.codePointCount(0,e.content.length)<=1000 && '?' !in e.content && hint.containsMatchIn(e.content))

@Serializable data class PromiseCard(val scope_id:UUID,val event_id:UUID,val request_id:UUID,val item_id:UUID,
    val action:String,val person:String?=null,val when_text:String?=null,val prompt:String,val pin:SourcePinDto){
    fun valid(e:EventDto,scope:UUID)=scope_id==scope && event_id==e.id && request_id==e.request_id &&
        pin.source_version_id==e.source_version_id && pin.content_hash==voiceHash(e.content) &&
        pin.span_start==0 && pin.span_end==e.content.codePointCount(0,e.content.length) &&
        e.content.contains(action) && action.isNotBlank()
    override fun toString()="PromiseCard(redacted)"
}