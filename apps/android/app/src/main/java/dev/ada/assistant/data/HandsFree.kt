@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val HANDS_FREE="ada-hands-free-v1"
const val UNREVIEWED="spoken_unreviewed"
const val ZIPFORMER="3810755ce7c3ab26b42a8bcf39d191308fa27fb0f53358823ba46141d03b7eb3"
const val SPOKEN_PARAKEET="sherpa.parakeet.tdt.v2"
const val PARAKEET="b6678f0e972a038eb45f0f891c3a6be4a810131570e1d4b4702112a7b5aacfbb"
/** The server accepts each model only under its own name. */
val SPOKEN_ENGINES=mapOf(ZIPFORMER to "sherpa.zipformer.en.v1",PARAKEET to SPOKEN_PARAKEET)

@Serializable data class WakeLease(val lease_id:UUID,val device_id:UUID,val data_epoch:Long){
    fun turn(scope:UUID,text:String,duration:Long,model:String=ZIPFORMER):SpokenTurn {
        require(eligibleSpoken(text) && duration in 1L..60000L)
        val key=UUID.randomUUID()
        return SpokenTurn(lease_id,device_id,data_epoch,scope,key,key,duration,text,text,
            engine_id=SPOKEN_ENGINES.getValue(model),model_sha256=model)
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
        SPOKEN_ENGINES[model_sha256]==engine_id && engine_version=="1.13.8" && language=="en-US"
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
/** Long enough to think of the next words. The person chose five seconds. */
const val SPEECH_PAUSE_MS=5000L
/**
 * [quiet] is how long the microphone has heard no speech, when the recorder can tell.
 * [longest] ends a turn even while someone is speaking.
 */
fun captureDeadline(elapsed:Long,lastWords:Long?,quiet:Long?=null,longest:Long=59000)=when {
    // Words appear a moment after speech, so someone who has just started talking is not cut off.
    lastWords==null && elapsed>=8000 && (quiet==null || quiet>=4000 || elapsed>=16000)->"drop"
    lastWords!=null && (pauseEnds(elapsed-lastWords,quiet,SPEECH_PAUSE_MS) || elapsed>=longest)->"finish"
    else->"wait"
}
/**
 * New words can appear a moment after they were spoken, so a pause also needs a quiet microphone.
 * In a loud room the microphone is never quiet, so no new words for long enough is a pause as well.
 */
fun pauseEnds(sinceWords:Long,quiet:Long?,pause:Long)=
    sinceWords>=pause && (quiet==null || quiet>=pause || sinceWords>=pause+3000)
/** Reading a sentence again may change its commas and capitals. Those are not new words. */
fun spokenKey(text:String)=text.filter(Char::isLetterOrDigit).lowercase()
