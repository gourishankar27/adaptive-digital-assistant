@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val JOURNAL = "ada-journal-v1"

@Serializable data class SourceAccess(
    val version:String, val source:String, val scope_id:UUID, val epoch:Long, val sequence:Long,
    val revision:Int, val enabled:Boolean, val warning:String, val retention_days:Int?=null, val last_operation:UUID?=null,
) { override fun toString() = "SourceAccess(redacted)" }

@Serializable data class SourceConsent(
    val operation_id:UUID, val expected_epoch:Long, val expected_sequence:Long, val expected_revision:Int,
    val enabled:Boolean, val review:String="confirm", val retention_days:Int?=null,
) { override fun toString() = "SourceConsent(redacted)" }

@Serializable data class JournalEntry(
    val entry_id:UUID, val filename:String, val day:String, val revision:String,
    val label:String, val reviewed:Boolean, val text:String?=null,
) { override fun toString() = "JournalEntry(redacted)" }

@Serializable data class JournalPage(val items:List<JournalEntry>,val invalid:Int,val more:Boolean)
@Serializable data class JournalSearch(val query:String="",val start:String?=null,val end:String?=null,val offset:Int=0) {
    override fun toString() = "JournalSearch(redacted)"
}
@Serializable data class JournalDraft(val day:String, val text:String) { override fun toString() = "JournalDraft(redacted)" }
@Serializable data class JournalClean(val day:String, val text:String, val diff:String) { override fun toString() = "JournalClean(redacted)" }

@Serializable data class JournalChange(
    val operation_id:UUID, val expected_epoch:Long, val expected_sequence:Long, val expected_revision:Int,
    val action:String, val entry_id:UUID?, val expected_hash:String?, val day:String?, val text:String?,
    val label:String="typed", val selection:List<UUID> = emptyList(), val `protected`:Boolean=false,
) { override fun toString() = "JournalChange(redacted)" }

@Serializable data class JournalPlan(
    val operation_id:UUID, val destination:String, val content:String, val files:List<JournalEntry>,
    val overwrite:Boolean, val warning:String, val conflict:Boolean, val diff:String, val issued_at:Long, val preview_hash:String,
) { override fun toString() = "JournalPlan(redacted)" }

@Serializable data class JournalCommit(
    val change:JournalChange, val issued_at:Long, val preview_hash:String, val review:String="confirm", val passphrase:String?=null,
) { override fun toString() = "JournalCommit(redacted)" }

@Serializable data class JournalReceipt(
    val operation_id:UUID, val action:String, val entry_id:UUID?=null, val state:String, val filename:String, val revision:String?=null,
) { override fun toString() = "JournalReceipt(redacted)" }

@Serializable data class JournalInterrupted(
    val operation_id:UUID, val filename:String, val destination:String, val action:String, val description:String,
    val issued_at:Long, val preview_hash:String, val blocked:Boolean=false,
) { override fun toString()="JournalInterrupted(redacted)" }
@Serializable data class JournalRepair(
    val operation_id:UUID, val issued_at:Long, val preview_hash:String, val review:String="confirm",
) { override fun toString()="JournalRepair(redacted)" }
