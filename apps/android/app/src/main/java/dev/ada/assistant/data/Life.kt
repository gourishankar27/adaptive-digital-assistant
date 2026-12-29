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