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
