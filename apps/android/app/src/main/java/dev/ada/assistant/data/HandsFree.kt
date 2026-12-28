@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val HANDS_FREE="ada-hands-free-v1"
const val UNREVIEWED="spoken_unreviewed"
private const val ZIPFORMER="3810755ce7c3ab26b42a8bcf39d191308fa27fb0f53358823ba46141d03b7eb3"

@Serializable data class WakeLease(val lease_id:UUID,val device_id:UUID,val data_epoch:Long){
    fun turn(scope:UUID,text:String,duration:Long):SpokenTurn {
        require(eligibleSpoken(text) && duration in 1L..60000L)
        val key=UUID.randomUUID()
        return SpokenTurn(lease_id,device_id,data_epoch,scope,key,key,duration,text,text)
    }
    override fun toString()="WakeLease(redacted)"
}
@Serializable data class HeldWake(val lease_id:UUID,val device_id:UUID,val data_epoch:Long,val ttl_ms:Long) {
    fun valid(request:WakeLease)=WakeLease(lease_id,device_id,data_epoch)==request && ttl_ms in 1..70000
}
@Serializable data class SpokenTurn(
    val lease_id:UUID,val device_id:UUID,val data_epoch:Long,val scope_id:UUID,
    val request_id:UUID,val transcript_id:UUID,val duration_ms:Long,val content:String,val transcript:String,
    val origin:String="android_wake",val version:String=HANDS_FREE,val engine_id:String="sherpa.zipformer.en.v1",
    val engine_version:String="1.13.8",val model_sha256:String=ZIPFORMER,val language:String="en-US"
) {
    fun valid(body:ChatInputDto)=eligibleSpoken(content) && request_id==transcript_id &&
        body==ChatInputDto(request_id,content,use_memory=false) && content==transcript && data_epoch>=0 &&
        duration_ms in 1L..60000L && version==HANDS_FREE && origin=="android_wake" &&
        engine_id=="sherpa.zipformer.en.v1" && engine_version=="1.13.8" && model_sha256==ZIPFORMER && language=="en-US"
    override fun toString()="SpokenTurn(redacted)"
}
@Serializable data class SpokenEndorsement(val operation_id:UUID,val source_version_id:UUID,
    val data_epoch:Long,val expected_hash:String,val review:String="confirm")

data class HandsFreeGate(val unlocked:Boolean,val verified:Boolean,val privateDisplay:Boolean,
    val foreground:Boolean,val optIn:Boolean,val idle:Boolean){
    fun mayListen()=unlocked && verified && privateDisplay && foreground && optIn && idle
}
fun eligibleSpoken(text:String)=voiceTextValid(text) && text.trim().split(Regex("\\s+")).size>=2 &&
    !Regex("\\b(e-?mails?|inbox|gmail|calendar|meetings?|appointments?|schedule|send|delete|approve|confirm|stop|cancel|purchase)\\b",
        RegexOption.IGNORE_CASE).containsMatchIn(text)
fun captureDeadline(elapsed:Long,lastWords:Long?)=when {
    lastWords==null && elapsed>=8000->"drop"
    lastWords!=null && (elapsed-lastWords>=1800 || elapsed>=59000)->"finish"
    else->"wait"
}