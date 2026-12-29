@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val OBSERVATIONS="ada-observations-v1"
const val OBS_DAY=86400000L
val sensorSources=mapOf("sleep" to "Sleep sessions","steps" to "Steps","heart" to "Heart rate","listening" to "Local listening")

@Serializable data class SensorAccess(
    val version:String,val source:String,val scope_id:UUID,val epoch:Long,val sequence:Long,val revision:Int,
    val enabled:Boolean,val warning:String,val origin:String?=null,val automatic:Boolean=false,
    val cursor_revision:Int=0,val next_cursor:String?=null,val last_sync:Long?=null,val last_operation:UUID?=null
){override fun toString()="SensorAccess(redacted)"}

@Serializable data class SensorChoice(
    val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val enabled:Boolean,val origin:String,val automatic:Boolean,val review:String="confirm"
){override fun toString()="SensorChoice(redacted)"}

@Serializable data class SensorReading(
    val external_id:String,val source_version:Long,val deleted:Boolean=false,val start:Long?=null,val end:Long?=null,
    val offset:Int?=null,val end_offset:Int?=null,val quality:String="unknown",val value:Int?=null,val sample_count:Int?=null,
    val title:String?=null,val artist:String?=null,val track_id:String?=null,val played_ms:Long?=null,val input_kind:String?=null
){override fun toString()="SensorReading(redacted)"}

data class SensorPage(val from:Long,val until:Long,val rows:List<SensorReading>,val cursor:String?,
    val source:String,val origin:String,val more:Boolean=false){
    fun matches(a:SensorAccess)=a.enabled && source==a.source && origin==a.origin && until>from && from>=0 &&
        until-from<=30*OBS_DAY && rows.size<=32 && rows.distinctBy {it.external_id}.size==rows.size &&
        rows.all{it.source_version<=System.currentTimeMillis() && (it.deleted || it.start!=null && it.end!=null &&
                it.start>=from && it.start<it.end && it.end<=until)}
    override fun toString()="SensorPage(redacted)"
}
@Serializable data class SensorBatch(
    val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val origin:String,val start:Long,val end:Long,val cursor_revision:Int,val next_cursor:String?,
    val items:List<SensorReading>,val reviewed_ids:List<String>,val mode:String,val backfill:Boolean
){override fun toString()="SensorBatch(redacted)"}
@Serializable data class SensorReceipt(val scope_id:UUID,val operation_id:UUID,val accepted:Int,
    val unchanged:Int,val deleted:Int,val sequence:Long,val cursor_revision:Int)
@Serializable data class SensorCorrection(val wake:Long?=null,val out_of_bed:Long?=null,val alarm:Long?=null,
    val title:String?=null,val artist:String?=null) {
    override fun toString()="SensorCorrection(redacted)"
}
@Serializable data class SensorObservation(val record_id:UUID,val revision:Int,val source:String,val origin:String,
    val item:SensorReading,val correction:SensorCorrection?=null,val received_at:Long,val automatic:Boolean){
    override fun toString()="SensorObservation(redacted)"
}
@Serializable data class SensorReview(val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,
    val expected_revision:Int,val record_id:UUID,val record_revision:Int,val action:String,
    val correction:SensorCorrection?=null,val review:String="confirm")
@Serializable data class SensorQuery(val start:Long,val end:Long,val offset:Int=0,val manage:Boolean=false)
@Serializable data class SensorTimeline(val scope_id:UUID,val source:String,val items:List<SensorObservation>,
    val coverage:Int,val missing_days:Int,val overlaps:Int,val sleep_ms:Long,val steps:Long,val played_ms:Long,
    val stale:Boolean,val next_offset:Int?=null,val matched:Int=0,val uncertain:Int=0){override fun toString()="SensorTimeline(redacted)"}

data class HealthCursor(val start:Long,val end:Long,val page:Long,val changes:String){
    init {require(start>=0 && end>start && end-start<=30*OBS_DAY && page>=-1 && changes.isNotBlank())}
    fun encode()="$start:$end:$page:$changes"
    override fun toString()="HealthCursor(redacted)"
    companion object {
        fun parse(text:String?):HealthCursor?=runCatching {
            val v=requireNotNull(text).split(":",limit=4)
            HealthCursor(v[0].toLong(),v[1].toLong(),v[2].toLong(),v[3])
        }.getOrNull()
    }
}
