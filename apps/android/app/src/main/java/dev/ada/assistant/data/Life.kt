@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val LIFE="ada-life-v1"

@Serializable data class MeetingRequest(val query:String,val person_id:UUID?=null) {
    override fun toString()="MeetingRequest(redacted)"
}
@Serializable data class MeetingCard(
    val choices:List<LabelChoice> = emptyList(),val profile:HistoryObservation?=null,
    val conversation:HistoryObservation?=null,val commitments:List<HistoryObservation> = emptyList(),
    val notes_enabled:Boolean=false
) {
    override fun toString()="MeetingCard(redacted)"
    fun matches(q:MeetingRequest):Boolean {
        val id=q.person_id ?: return profile==null && conversation==null && commitments.isEmpty()
        fun valid(i:HistoryObservation,event:String)=notes_enabled && i.reviewed && i.source=="notes" &&
            i.subject_ids==listOf(id) && i.meeting_event==event
        return choices.isEmpty() && profile?.record_id==id && profile.reviewed && profile.source=="people" &&
            (conversation==null || valid(conversation,"conversation")) && commitments.all{valid(it,"open")}
    }
}

val lifeSources=listOf("notes","objects","people","projects","journal_index","energy","listening","steps","heart","sleep","work","schedules")

@Serializable data class LifeQuery(val start:String,val end:String,val timezone:String,val sources:List<String>,
    val query:String="",val similar:Boolean=false,val rating:Int?=null,val offset:Int=0,val expected_snapshot:String?=null){
    override fun toString()="LifeQuery(redacted)"
}
@Serializable data class LifeFact(val source:String,val record_id:UUID,val revision:Int,val at:Long,val day:String,
    val evidence:String,val label:String,val text:String="",val rating:Int?=null,val minutes:Int?=null,val value:Int?=null,
    val original_offset:Int?=null,val original_zone:String?=null,val fragment:Boolean=false,val started:Long?=null){
    override fun toString()="LifeFact(redacted)"
}
@Serializable data class Coverage(val records:Int,val days:Int,val missing:Int)
@Serializable data class LifePage(val items:List<LifeFact>,val matched:List<String>,val conflicts:List<String>,
    val excluded:List<String>,val coverage:Map<String,Coverage>,val snapshot:String,
    val next_offset:Int?=null,val clarifier:String?=null){
    override fun toString()="LifePage(redacted)"
    fun matches(q:LifeQuery)=items.size<=32 && (q.expected_snapshot==null || snapshot==q.expected_snapshot) &&
        snapshot.matches(Regex("[0-9a-f]{64}")) && (coverage.keys+excluded).toSet()==q.sources.toSet() &&
        items.all{it.day in q.start..q.end && it.day in matched && it.source in coverage && it.revision>0} &&
        (next_offset==null || next_offset==q.offset+32)
}

@Serializable data class RecapSelection(val start:String,val end:String,val timezone:String,val sources:List<String>,
    val kind:String,val omit:List<UUID> = emptyList()){override fun toString()="RecapSelection(redacted)"}
@Serializable data class Recap(val snapshot:String,val text:String,val items:List<LifeFact>,val excluded:List<String>,
    val record_id:UUID?=null){override fun toString()="Recap(redacted)"}
@Serializable data class RecapKeys(val ids:List<UUID>)
@Serializable data class RecapSave(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val record_id:UUID,val selection:RecapSelection,val snapshot:String,val review:String="confirm")
@Serializable data class RecapExport(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val selection:RecapSelection,val snapshot:String)
const val RECAP_WRITER="ada-recap-writer-v1"
@Serializable data class RecapWrite(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val selection:RecapSelection,val snapshot:String,val include_sensitive:Boolean=false)
@Serializable data class RecapStatement(val text:String,val sources:List<LifeFact>){override fun toString()="RecapStatement(redacted)"}
@Serializable data class WrittenRecap(val snapshot:String,val statements:List<RecapStatement>,val used:Int,val records:Int,val left_out:Int,val withheld:Int=0){
    override fun toString()="WrittenRecap(redacted)"
    /** Every sentence must point at records that are open in this recap. */
    fun matches(r:Recap)=snapshot==r.snapshot && statements.size in 1..10 && used in 1..r.items.size && records>=used && left_out>=0 && withheld>=0 &&
        statements.all{it.text.isNotBlank() && it.text.length<=301 && it.sources.isNotEmpty() && r.items.containsAll(it.sources)}
}
@Serializable data class ExportReview(val destination:String,val text:String,val warning:String,val issued_at:Long,val preview_hash:String){
    override fun toString()="ExportReview(redacted)"
    fun matches(r:Recap,id:UUID)=destination.endsWith("/summary-$id.txt") && text==r.text &&
        warning.isNotBlank() && preview_hash.matches(Regex("[0-9a-f]{64}"))
}
@Serializable data class ExportTap(val change:RecapExport,val issued_at:Long,val preview_hash:String,val review:String="confirm")

@Serializable data class DayPattern(val start:String,val end:String,val timezone:String,val group:String,val minutes:Int,
    val sources:List<String> = listOf("notes","sleep"))
@Serializable data class DayPair(val day:String,val minutes:Int,val rating:Int,val sleep_id:UUID,val sleep_revision:Int,
    val note_id:UUID,val note_revision:Int){override fun toString()="DayPair(redacted)"}
@Serializable data class DayComparison(val pairs:List<DayPair>,val eligible:Int,val missing_nights:Int,val unmatched:List<String>,
    val above:Int,val below:Int,val summary:String,val proposal:String?=null,val caution:String){
    override fun toString()="DayComparison(redacted)"
}
@Serializable data class Routine(val question:String,val timezone:String,val baseline:String,val start:String,val end:String,
    val change:String,val outcome:String,val stop_rule:String,val review_day:String){
    override fun toString()="Routine(redacted)"
}
@Serializable data class RoutineWrite(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val action:String,val revision:Int,val record_id:UUID,val plan:Routine?=null,val day:String?=null,
    val result:String?=null,val review:String="confirm"){override fun toString()="RoutineWrite(redacted)"}
@Serializable data class RoutineItem(val record_id:UUID,val revision:Int,val plan:Routine,val stopped:Boolean,val review_due:Boolean,
    val log:Map<String,String>,val summary:String){
    override fun toString()="RoutineItem(redacted)"
    fun matches(b:RoutineWrite)=b.record_id==record_id && b.revision+1==revision && when(b.action){
        "accept"->b.plan==plan && !stopped
        "record"->b.day!=null && log[b.day]==b.result && !stopped
        "stop"->stopped
        else->false
    }
}
@Serializable data class RoutineLog(val items:List<RoutineItem>)
