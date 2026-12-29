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
