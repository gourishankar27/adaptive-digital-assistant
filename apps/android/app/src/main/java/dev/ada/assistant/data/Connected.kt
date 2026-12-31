@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val CONNECTED="ada-connected-v1"
private val temporaryWords=Regex("""\b(?:gmail|google\s+drive|calendar|inbox|my\s+(?:e-?mails?|meetings?|appointments?|schedule)|what do i have (?:today|tomorrow)|when is my next (?:meeting|appointment))\b""",RegexOption.IGNORE_CASE)
private const val NAMED_DAY="""(?:today|tonight|tomorrow|(?:the )?day after tomorrow|(?:(?:this|next|the coming) )?(?:mon|tues|wednes|thurs|fri|satur|sun)day|(?:this|next) (?:week|weekend|month)|(?:the )?(?:next|coming) (?:few|couple of|\d{1,2}|two|three|four|five|six|seven|ten|fourteen|fifteen) (?:days|weeks))"""
private const val OPENING="""^(?:(?:(?:hey|hi|ok|okay)[, ]+)?ada[, ]+)?(?:(?:so|and|hey|hi|ok|okay)[, ]+)?(?:can you (?:please )?tell me |please tell me |tell me )?"""
/** Whole questions about the owner's days that never say "calendar". Anything longer stays an ordinary message. */
private val dayQuestions=listOf(
    """what(?:'s| is| all is) (?:in|on|coming up|planned|scheduled|lined up|for)(?: for| on| in)? $NAMED_DAY""",
    """what (?:do|will) i have (?:(?:planned|scheduled|coming up|going on) )?(?:for |on |in )?$NAMED_DAY""",
    """(?:do i have|have i got|is there) (?:anything|something|any plans|any events)(?: (?:planned|scheduled|coming up|going on))?(?: for| on| in)? $NAMED_DAY""",
    """(?:am i|will i be) (?:free|busy|available)(?: on| in)? $NAMED_DAY(?: (?:morning|afternoon|evening|night))?""",
    """(?:what does|how does|how is) my (?:day|week|weekend|month) look(?:ing)?(?: like)?""",
    """what(?:'s| is) (?:on )?my agenda(?: for)?(?: $NAMED_DAY)?""",
).map{Regex("$OPENING$it[ .?!]*$",RegexOption.IGNORE_CASE)}
private val followUp=Regex("""^(?:(?:and|so|ok|okay)[, ]+)?(?:(?:what|how) about )?(?:for |on |in )?$NAMED_DAY[ .?!]*$""",RegexOption.IGNORE_CASE)
private fun plain(text:String)=text.trim().replace('\u2019','\'').replace(Regex("""\s+""")," ")
fun temporaryIntent(text:String)=temporaryWords.containsMatchIn(text) || plain(text).let{words->dayQuestions.any{it.matches(words)}}
/** "And what about Friday?" right after a calendar answer. */
fun calendarFollowUp(text:String)=followUp.matches(plain(text))
private val changesCalendar=Regex("""\b(?:add|create|book|put|move|cancel|delete|remove|reschedule|set up|change)\b""",RegexOption.IGNORE_CASE)
fun calendarChange(text:String)=changesCalendar.containsMatchIn(text)
private val otherSources=Regex("""\b(?:gmail|google\s+drive|inbox|e-?mails?)\b""",RegexOption.IGNORE_CASE)
/** Calendar wording that Chat can answer. Mail and Drive keep their separate page. */
fun calendarQuestion(text:String)=temporaryIntent(text) && !otherSources.containsMatchIn(text)
const val MAIL_ASK="ada-mail-ask-v1"
private val mailWords=Regex("""\b(?:gmail|inbox|e-?mails?|mail)\b""",RegexOption.IGNORE_CASE)
private val asksForMail=Regex("""^(?:(?:hey |ok |okay )?ada[, ]+)?(?:please )?(?:do|did|have|has|is|are|was|were|any|what|which|who|show|check|read|find|look|tell me|can you (?:show|check|read|find|look))\b.*\b(?:(?:any|new|latest|recent) (?:e-?mails?|mail)|(?:e-?mails?|mail) (?:from|about|today|yesterday|this|last|come|came|arrive)|e-?mail(?:ed)? me|(?:my|the) (?:gmail|inbox|e-?mails?|mail))\b""",RegexOption.IGNORE_CASE)
private val changesMail=Regex("""\b(?:should|how|write|draft|compose|reply|respond|answer|send|rewrite|proofread|delete|archive|say|google\s+drive|calendar)\b""",RegexOption.IGNORE_CASE)
/** A question about received mail. Writing help and ordinary talk about an e-mail stay normal messages. */
fun mailQuestion(text:String):Boolean{
    val words=text.trim().replace(Regex("""\s+""")," ")
    return mailWords.containsMatchIn(words) && asksForMail.containsMatchIn(words) && !changesMail.containsMatchIn(words)
}
const val TEMPORARY_NOTICE="Use Temporary Calendar from the message menu for connected data. This request was not sent."
fun parseSpokenDate(phrase:String):Int?{
    val value=phrase.trim().trimEnd('.','?','!').lowercase()
    val match=Regex("""(?:(?:calendar|what do i have|what is on my calendar|what's on my calendar|show my calendar for) )?(today|tomorrow)""").matchEntire(value)?:return null
    return if(match.groupValues[1]=="today")0 else 1
}
@Serializable data class ConnectedAccount(val account_id:UUID,val purpose:String,val label:String){
    override fun toString()="ConnectedAccount(redacted)"
}
@Serializable data class ConnectedGrant(val version:String,val scope_id:UUID,val source:String,val epoch:Long,
    val sequence:Long,val revision:Int,val enabled:Boolean,val warning:String,val account_id:UUID?=null,
    val days:Int=7,val voice:Boolean=false,val expires_at:Long=0,val label:String?=null,val checked:Boolean=false,
    val last_operation:UUID?=null){override fun toString()="ConnectedGrant(redacted)"}
@Serializable data class ConnectedChoice(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,
    val expected_revision:Int,val enabled:Boolean,val account_id:UUID,val days:Int,val voice:Boolean,val expires_at:Long,
    val review:String="confirm")
@Serializable data class CalendarRead(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Int,
    val account_id:UUID,val origin:String,val day:String,val timezone:String,val days:Int,val query:String?=null){
    override fun toString()="CalendarRead(redacted)"
}
@Serializable data class CalendarQuestion(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Int,
    val account_id:UUID,val timezone:String,val question:String,val origin:String){
    override fun toString()="CalendarQuestion(redacted)"
}
@Serializable data class CalendarAnswer(val scope_id:UUID,val operation_id:UUID,val account_id:UUID,val state:String,
    val label:String,val timezone:String,val observed_at:Long,val expires_at:Long,val day:String,val days:Int,val asked_days:Int,
    val words:String?=null,val lines:List<String> = emptyList(),val partial:Boolean=false,val challenge:ProviderPrompt?=null,
    val sender:String?=null){
    override fun toString()="CalendarAnswer(redacted)"
}
@Serializable data class ProviderPrompt(val challenge_id:UUID,val title:String,val message:String){
    override fun toString()="ProviderPrompt(redacted)"
}
@Serializable data class ProviderChoice(val challenge_id:UUID,val choice:String,val unlocked:Boolean,val foreground:Boolean)
@Serializable data class PrivateCard(val scope_id:UUID,val operation_id:UUID,val account_id:UUID,val state:String,
    val label:String,val timezone:String,val observed_at:Long,val expires_at:Long,val lines:List<String> = emptyList(),
    val partial:Boolean=false,val challenge:ProviderPrompt?=null){
    override fun toString()="PrivateCard(redacted)"
}

@Serializable data class EventDraft(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Int,
    val account_id:UUID,val title:String,val start_local:String,val timezone:String,val minutes:Int){
    override fun toString()="EventDraft(redacted)"
}
@Serializable data class EventPreview(val preview_id:UUID,val operation_id:UUID,val scope_id:UUID,val account_id:UUID,
    val label:String,val title:String,val start_local:String,val end_local:String,val timezone:String,val effects:String,val expires_at:Long){
    override fun toString()="EventPreview(redacted)"
    fun matches(d:EventDraft,scope:UUID,now:Long)=runCatching {
        scope_id==scope && d.account_id==account_id && operation_id==d.operation_id && title==d.title && timezone==d.timezone &&
            start_local==d.start_local && java.time.LocalDateTime.parse(start_local).plusMinutes(d.minutes.toLong())==
            java.time.LocalDateTime.parse(end_local) && expires_at-now in 1L..65000L && effects.isNotBlank()
    }.getOrDefault(false)
    fun spoken(text:String,safe:Boolean,enabled:Boolean,now:Long):EventConfirm?{
        val value=text.trim().lowercase()
        if(!enabled || value !in setOf("yes","yes."))return null
        return tap(safe,now)?.copy(method="spoken",response="yes")
    }
    fun tap(safe:Boolean,now:Long)=if(safe && expires_at>now)EventConfirm(operation_id,preview_id,true,true,"tap") else null
}
@Serializable data class EventConfirm(val operation_id:UUID,val preview_id:UUID,val unlocked:Boolean,val foreground:Boolean,
    val method:String,val response:String?=null) {override fun toString()="EventConfirm(redacted)"}

@Serializable data class CalendarEdit(val operation_id:UUID,val expected_epoch:Long,val expected_revision:Int,
    val account_id:UUID,val title:String,val start_local:String,val timezone:String,val minutes:Int,val action:String,val new_start_local:String?){
    override fun toString()="CalendarEdit(redacted)"
}
@Serializable data class CalendarReview(val preview_id:UUID,val operation_id:UUID,val scope_id:UUID,val account_id:UUID,
    val label:String,val title:String,val start_local:String,val end_local:String,val timezone:String,val effects:String,
    val expires_at:Long,val action:String,val new_start_local:String?,val new_end_local:String?){
    override fun toString()="CalendarReview(redacted)"
    fun matches(d:CalendarEdit,scope:UUID,now:Long)=runCatching{
        fun end(start:String?)=java.time.LocalDateTime.parse(start).plusMinutes(d.minutes.toLong())
        action==d.action && action in setOf("move","delete") && d.account_id==account_id && d.operation_id==operation_id &&
            scope_id==scope && d.title==title && d.timezone==timezone && effects.isNotBlank() &&
            start_local==d.start_local && new_start_local==d.new_start_local && expires_at-now in 1L..65000L &&
            end(start_local)==java.time.LocalDateTime.parse(end_local) &&
            (if(action=="delete")new_start_local==null && new_end_local==null else end(new_start_local)==java.time.LocalDateTime.parse(new_end_local))
    }.getOrDefault(false)
    fun tap(safe:Boolean,now:Long)=if(safe && expires_at>now)ChangeTap(operation_id,preview_id) else null
}
@Serializable data class ChangeTap(val operation_id:UUID,val preview_id:UUID,val unlocked:Boolean=true,val foreground:Boolean=true,val method:String="tap")
@Serializable data class CalendarHold(val operation_id:UUID?=null,val state:String)
@Serializable data class CalendarChecked(val operation_id:UUID,val checked:Boolean=true,val unlocked:Boolean=true,val foreground:Boolean=true,val method:String="tap")
