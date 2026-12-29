@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val PERSONAL="ada-personal-v1"

@Serializable data class SpeakerStatus(val record_id:UUID?=null,val revision:Int,val samples:Int,val sessions:Int,
    val similar:Boolean?=null,val replay_risk:Boolean,val private_audio:Boolean,val reset_required:Boolean=false)

@Serializable data class VoiceCheck(
    val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val record_id:UUID?,val revision:Int,val action:String,val route:String?,val sample:List<Int>?,
    val clean:Boolean,val live:Boolean,@kotlinx.serialization.SerialName("private") val alone:Boolean,val elapsed_ms:Int,val os_checked:Boolean,
    val foreground:Boolean,val unlocked:Boolean,val review:String="confirm",val model:String="bands-v1",
){ override fun toString()="VoiceCheck(redacted)" }

@Serializable data class VoiceMeasures(
    val route:String,val rate:Int,val pause:Int,val pitch:Int,val energy:Int,
    val clean:Boolean,val live:Boolean,val alone:Boolean,val well:Boolean,val stable:Boolean,
    val foreground:Boolean,val unlocked:Boolean,
){ override fun toString()="VoiceMeasures(redacted)" }
@Serializable data class EnergyChange(
    val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val record_id:UUID?,val revision:Int,val action:String,val level:String?,val style:String,
    val signal:VoiceMeasures?,val review:String="confirm",
){ override fun toString()="EnergyChange(redacted)" }
@Serializable data class EnergyItem(
    val record_id:UUID,val revision:Int,val at:Long,val expires_at:Long,val level:String?=null,
    val confidence:String,val origin:String,val style:String,val corrected:Boolean,
){ override fun toString()="EnergyItem(redacted)" }
@Serializable data class EnergyPage(val items:List<EnergyItem>,val low:Int,val high:Int,
    val steady:Int,val missing:Int,val reply:String){
    override fun toString()="EnergyPage(redacted)"
}

@Serializable data class ClipInfo(val record_id:UUID,val revision:Int,val created_at:Long,val due_at:Long,val duration_ms:Int,val quarantined:Boolean)
@Serializable data class ClipAction(
    val operation_id:UUID,val expected_epoch:Long,val expected_sequence:Long,val expected_revision:Int,
    val action:String,val record_id:UUID?,val revision:Int,val due_at:Long?,val pcm:String?,val digest:String?,
    val foreground:Boolean,val unlocked:Boolean,val alone:Boolean,val safe_route:Boolean,val os_checked:Boolean,
    val review:String="confirm",
){ override fun toString()="ClipAction(redacted)" }
@Serializable data class ClipPage(val items:List<ClipInfo>,val playing:UUID?=null,val pcm:String?=null,val digest:String?=null){
    override fun toString()="ClipPage(redacted)"
}
