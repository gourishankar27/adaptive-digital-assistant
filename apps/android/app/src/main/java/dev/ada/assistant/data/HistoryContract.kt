@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val PRIVATE_HISTORY = "ada-history-v1"
val recordSources = mapOf("notes" to "Reviewed notes", "objects" to "Where I left it",
    "people" to "People I named", "journal_index" to "Journal summaries", "vocabulary" to "Speech vocabulary", "projects" to "Reviewed project activity")

@Serializable data class HistoryQuery(val source:String, val query:String="", val offset:Int=0,
    val start:Long=0,val end:Long?=null) { override fun toString()="HistoryQuery(redacted)" }

@Serializable data class NoteChange(
    val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val record_id:UUID,val source:String,val observed_at:Long,val title:String,val text:String,
    val aliases:List<String> = emptyList(),val subject_ids:List<UUID> = emptyList(),
    val parent_ids:List<UUID> = emptyList(),val file_revision:String?=null,val review:String="confirm",
    val object_event:String?=null,val crop_rgb:String?=null,val crop_consent:String?=null,val meeting_event:String?=null,val feeling:Int?=null,
) { override fun toString()="NoteChange(redacted)" }

@Serializable data class HistoryObservation(
    val record_id:UUID,val source:String,val observed_at:Long,val title:String,val text:String,
    val reviewed:Boolean,val revision:Int,val aliases:List<String> = emptyList(),val subject_ids:List<UUID> = emptyList(),
    val parent_ids:List<UUID> = emptyList(),val uncertainty:String?=null,val expires_at:Long?=null,
    val object_event:String?=null,val has_crop:Boolean=false,val meeting_event:String?=null,val feeling:Int?=null,
) { override fun toString()="HistoryObservation(redacted)" }

@Serializable data class HistoryPage(val items:List<HistoryObservation>,val next_offset:Int?=null)

@Serializable data class EraseSelection(
    val operation_id:UUID,val source:String,val target:String,val target_id:UUID?,val expected_epoch:Long,
    val expected_sequence:Long,val include:List<UUID> = emptyList(),
) { override fun toString()="EraseSelection(redacted)" }
@Serializable data class EraseMatch(val id:UUID,val source:String,val title:String,val explicit:Boolean) {
    override fun toString()="EraseMatch(redacted)"
}
@Serializable data class HistoryErasePlan(
    val operation_id:UUID,val issued_at:Long,val preview_hash:String,val affected:Int,val aliases:List<String>,
    val matches:List<EraseMatch>,val ambiguous:List<EraseMatch>,val files:List<String>,
    val review_required:List<UUID>,val exclusions:List<String>,
) { override fun toString()="HistoryErasePlan(redacted)" }
@Serializable data class EraseReview(val change:EraseSelection,val issued_at:Long,val preview_hash:String,val review:String="confirm") {
    override fun toString()="EraseReview(redacted)"
}
@Serializable data class HistoryCleanup(val operation_id:UUID,val sequence:Long,val state:String,val pending_files:Int)

@Serializable data class ObjectLookup(val query:String){override fun toString()="ObjectLookup(redacted)"}
@Serializable data class ObjectCrop(val crop_rgb:String){override fun toString()="ObjectCrop(redacted)"}
@Serializable data class LabelChoice(val record_id:UUID,val title:String,val observed_at:Long){
    override fun toString()="LabelChoice(redacted)"
}
@Serializable data class LastSeen(val latest:HistoryObservation?=null,val choices:List<LabelChoice> = emptyList())

internal fun PreviewRGB.centerSample():String?{
    if(width<32 || height<32)return null
    val bytes=ByteArray(3072)
    for(y in 0 until 32){
        val start=3*((y+(height-32)/2)*width+(width-32)/2)
        rgb.copyInto(bytes,y*96,start,start+96)
    }
    return try{java.util.Base64.getEncoder().encodeToString(bytes)}finally{bytes.fill(0)}
}
