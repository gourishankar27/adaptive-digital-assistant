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
    val review:String="confirm"){override fun toString()="NewCard(redacted)"}
@Serializable data class StudyCard(val record_id:UUID,val revision:Int,val topic:String,val difficulty:Int,
    val due_at:Long,val until:Long,val outcome:String,val active:Boolean,val question:String?=null,val chunk_id:UUID?=null){
    override fun toString()="StudyCard(redacted)"
}
@Serializable data class StudyCards(val items:List<StudyCard>)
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