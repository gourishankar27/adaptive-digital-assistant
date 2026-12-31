@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data
import java.util.UUID
import kotlinx.serialization.Serializable

const val STUDY="ada-study-v1"
fun studyBreak(text:String)=Regex("i have (five|ten|a few|[1-9][0-9]?) minutes free to study[.!]?").matches(text.trim().lowercase())
fun studySpan(text:String,from:Int,to:Int):String?{
    if(from<0 || to<=from || to>text.codePointCount(0,text.length))return null
    return text.substring(text.offsetByCodePoints(0,from),text.offsetByCodePoints(0,to))
}
@Serializable data class NewCard(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val topic:String,val days:Int,val timezone:String,val chunk_id:UUID,val quote_hash:String,val answer:String,val breaks:Boolean,
    val review:String="confirm",val question:String?=null){override fun toString()="NewCard(redacted)"}
@Serializable data class StudyCard(val record_id:UUID,val revision:Int,val topic:String,val difficulty:Int,
    val due_at:Long,val until:Long,val outcome:String,val active:Boolean,val question:String?=null,val chunk_id:UUID?=null){
    override fun toString()="StudyCard(redacted)"
}
@Serializable data class StudyCards(val items:List<StudyCard>)
const val STUDY_WRITER="ada-study-writer-v1"
@Serializable data class SuggestQuestions(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val chunk_id:UUID,val quote_hash:String)
@Serializable data class StudySuggestion(val topic:String,val question:String,val answer:String){
    override fun toString()="StudySuggestion(redacted)"
}
@Serializable data class StudySuggestions(val chunk_id:UUID,val quote_hash:String,val items:List<StudySuggestion>){
    override fun toString()="StudySuggestions(redacted)"
    /** Each answer must be in the passage exactly once, or the card could not be saved. */
    fun matches(chunk:DocumentChunkDto)=chunk_id==chunk.id && quote_hash==chunk.quote_hash && items.size in 1..5 && items.all{
        it.topic.length in 1..60 && it.question.length in 5..200 && it.answer.length in 1..80 &&
            chunk.quote.indexOf(it.answer).let{at->at>=0 && at==chunk.quote.lastIndexOf(it.answer)} &&
            !it.question.contains(it.answer,ignoreCase=true)}
}
@Serializable data class StudyBreak(val request_id:UUID,val conversation_id:UUID)
@Serializable data class Practice(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val record_id:UUID,val revision:Int,val action:String,val response:String?=null,val review:String="confirm"){
    override fun toString()="Practice(redacted)"
}
@Serializable data class Passage(val source_id:UUID,val version_id:UUID,val version:Int,val start:Int,val end:Int,
    val answer_start:Int,val answer_end:Int,val quote:String,val quote_hash:String){
    override fun toString()="Passage(redacted)"
}
@Serializable data class StudyResult(val card:StudyCard?=null,val citation:Passage?=null,val check:String?=null,
    val clue:String?=null,val rubric:String?=null){override fun toString()="StudyResult(redacted)"}

const val SELECTION="ada-selection-v1"
@Serializable data class SelectionAccess(val version:String,val scope_id:UUID,val epoch:Long,val ttl_ms:Long)
internal class SelectedCode(val text:String,private val started:Long){
    val hash=dev.ada.assistant.audio.clipDigest(text.toByteArray())
    fun valid(now:Long,active:Boolean)=active && now>=started && now-started<300000L
    fun prompt(listen:Boolean,step:Int):String{
        val branch=text.lines().indexOfFirst{Regex("\\b(if|for|while|return|catch|except)\\b").containsMatchIn(it)}
        return if(listen)"" else listOf("What invariant should hold at entry?",
          "At line ${maxOf(1,branch+1)}, what did you observe instead?",
          "What is the smallest case that still fails?",
          "Which value would distinguish the two explanations?")[step%4]
    }
    override fun toString()="SelectedCode(redacted)"
}
internal fun selectedCode(text:String,started:Long):SelectedCode?{
    if(text.isBlank() || text.length>4096 || text.lines().size>120 ||
        text.any{it.isISOControl() && it !in "\r\n\t" || it.category==CharCategory.FORMAT})return null
    val sensitive=Regex("""(?i)(credential|workspace instructions|system prompt|agents\.md|\.env\b|password|passphrase|passwd|secret|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|authorization:|bearer\s|BEGIN .*KEY|://[^/\s]+:[^/\s]+@|[A-Za-z0-9+/=_-]{40,})""")
    if(sensitive.containsMatchIn(text))return null
    return SelectedCode(text,started)
}

const val DEBATE="ada-debate-v1"
@Serializable data class QuoteSpan(val version_id:UUID,val start:Int,val end:Int,val content_hash:String)
@Serializable data class DatedLine(val version_id:UUID,val start:Int,val end:Int,val content_hash:String,
    val quote:String,val date:String,val timezone:String,val request_id:UUID,val origin:String){
    fun span()=QuoteSpan(version_id,start,end,content_hash)
    fun equivalent(other:DatedLine?)=this==other && origin=="typed_owner" && start>=0 &&
        end-start in 1..480 && quote.codePointCount(0,quote.length)==end-start
    override fun toString()="DatedLine(redacted)"
}
@Serializable data class OwnerLines(val items:List<DatedLine>)
@Serializable data class FindEvidence(val conversation_id:UUID,val timezone:String,val query:String){
    override fun toString()="FindEvidence(redacted)"
}
@Serializable data class Decision(val conversation_id:UUID,val timezone:String,val decision:String,val tradeoff:String,
    val challenge:QuoteSpan?,val support:QuoteSpan?){override fun toString()="Decision(redacted)"}
@Serializable data class Withdrawal(val conversation_id:UUID,val operation_id:UUID,val version_id:UUID,val expected_epoch:Long,
    val review:String="confirm")
@Serializable data class Argument(val objection:String,val uncertainty:String,val counterpoint:String,val challenge:DatedLine?=null,
    val support:DatedLine?=null){override fun toString()="Argument(redacted)"}
