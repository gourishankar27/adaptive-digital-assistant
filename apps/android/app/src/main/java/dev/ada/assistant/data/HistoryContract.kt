@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val PRIVATE_HISTORY = "ada-history-v1"
val recordSources = mapOf("notes" to "Reviewed notes", "objects" to "Where I left it",
    "people" to "People I named", "journal_index" to "Journal summaries")

@Serializable data class HistoryQuery(val source:String, val query:String="", val offset:Int=0,
    val start:Long=0,val end:Long?=null) { override fun toString()="HistoryQuery(redacted)" }

@Serializable data class NoteChange(
    val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val record_id:UUID,val source:String,val observed_at:Long,val title:String,val text:String,
    val aliases:List<String> = emptyList(),val subject_ids:List<UUID> = emptyList(),
    val parent_ids:List<UUID> = emptyList(),val file_revision:String?=null,val review:String="confirm",
) { override fun toString()="NoteChange(redacted)" }

@Serializable data class HistoryObservation(
    val record_id:UUID,val source:String,val observed_at:Long,val title:String,val text:String,
    val reviewed:Boolean,val revision:Int,val aliases:List<String> = emptyList(),val subject_ids:List<UUID> = emptyList(),
    val parent_ids:List<UUID> = emptyList(),val uncertainty:String?=null,val expires_at:Long?=null,
) { override fun toString()="HistoryObservation(redacted)" }

@Serializable data class HistoryPage(val items:List<HistoryObservation>,val next_offset:Int?=null)
