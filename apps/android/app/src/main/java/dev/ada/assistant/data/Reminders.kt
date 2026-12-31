@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val REMINDER_ASK="ada-reminder-ask-v1"
private val reminderWords=Regex("""^\W*(?:(?:hey|hi|hello|ok|okay)\s+)?(?:ada\W+)?(?:(?:please|can you|could you|will you|would you)\s+)*(?:"""+
    """remind me\s+(?:to|that|in|at|on|by|every|each|tomorrow|tonight|today|next|this|later|again|daily|weekly|about(?!\s+(?:what|how|why|where|when|who|which|our)\b))\b|"""+
    """set (?:me )?(?:a|another) reminder\b|don['’]t let me forget\b)""",RegexOption.IGNORE_CASE)
private val timeFirst=Regex("""^\W*(?:every|each|tomorrow|tonight|today|at|on|in|next|this|by)\b[^.?!]{0,40}\bremind me to\b""",RegexOption.IGNORE_CASE)
/** A request for a new reminder. "Remind me what we decided" stays an ordinary question. */
fun reminderRequest(text:String)=reminderWords.containsMatchIn(text) || timeFirst.containsMatchIn(text)

@Serializable data class ReminderQuestion(val timezone:String,val message:String){
    override fun toString()="ReminderQuestion(redacted)"
}
@Serializable data class ReminderSuggestion(val version:String,val scope_id:UUID,val text:String,val timezone:String,
    val day:String?=null,val start_local:String?=null,val needs:String?=null,val frequency:String,val count:Int){
    override fun toString()="ReminderSuggestion(redacted)"
}
