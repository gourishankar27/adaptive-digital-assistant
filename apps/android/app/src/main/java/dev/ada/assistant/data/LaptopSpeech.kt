@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.security.MessageDigest
import java.util.Base64
import java.util.UUID
import kotlinx.serialization.Serializable
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull

const val LAPTOP_SPEECH="ada-speech-v1"

internal fun speechOrigin(server:String):Boolean {
    val u=server.toHttpUrlOrNull() ?: return false
    return u.isHttps && u.port==443 && u.host.endsWith(".ts.net") && u.host.count {it=='.'}>=3 &&
        u.username.isEmpty() && u.password.isEmpty() && u.encodedPath=="/" && u.query==null && u.fragment==null
}

internal fun tailAddress(bytes:ByteArray?):Boolean {
    if(bytes==null) return false
    return bytes.size==4 && bytes[0].toInt()==100 && (bytes[1].toInt() and 192)==64 ||
        bytes.size==16 && bytes.take(6).map{it.toInt() and 255}==listOf(253,122,17,92,161,224)
}

@Serializable data class SpeechKey(val version:String=LAPTOP_SPEECH,val device_id:UUID,val stream_id:UUID,val epoch:Long) {
    fun start()=SpeechOpen(version,device_id,stream_id,epoch,"s16le",16000,1,"en-US")
    fun chunk(sequence:Int,bytes:ByteArray):SpeechChunk {
        require(sequence in 0..1199 && bytes.size in 32..8000 && bytes.size%32==0)
        val digest=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        return SpeechChunk(version,device_id,stream_id,epoch,sequence,Base64.getEncoder().encodeToString(bytes),digest)
    }
    fun finish(count:Int):SpeechFinish {
        require(count in 1..1200)
        return SpeechFinish(version,device_id,stream_id,epoch,count)
    }
    override fun toString()="SpeechKey(redacted)"
}

@Serializable data class SpeechOpen(val version:String,val device_id:UUID,val stream_id:UUID,val epoch:Long,
    val format:String,val rate:Int,val channels:Int,val language:String) { override fun toString()="SpeechOpen(redacted)" }
@Serializable data class SpeechChunk(val version:String,val device_id:UUID,val stream_id:UUID,val epoch:Long,
    val sequence:Int,val pcm:String,val sha256:String) { override fun toString()="SpeechChunk(redacted)" }
@Serializable data class SpeechFinish(val version:String,val device_id:UUID,val stream_id:UUID,val epoch:Long,
    val count:Int) { override fun toString()="SpeechFinish(redacted)" }
@Serializable data class SpeechAck(val version:String,val device_id:UUID,val stream_id:UUID,val epoch:Long,
    val next_sequence:Int,val state:String) {
    fun valid(key:SpeechKey,n:Int)=version==LAPTOP_SPEECH && key==SpeechKey(version,device_id,stream_id,epoch) &&
        state=="open" && next_sequence==n && n in 0..1200
    override fun toString()="SpeechAck(redacted)"
}
@Serializable data class LaptopInterpretation(val version:String,val device_id:UUID,val stream_id:UUID,val epoch:Long,
    val transcript_id:UUID,val engine:String,val artifact_sha256:String,val language:String,val origin:String,
    val start_ms:Int,val end_ms:Int,val text:String,val trust:String,val review:String) {
    fun valid(key:SpeechKey,ms:Int)=version==LAPTOP_SPEECH && key==SpeechKey(version,device_id,stream_id,epoch) &&
        engine in setOf("faster-whisper","whisper-onnx") && artifact_sha256.matches(Regex("[a-f0-9]{64}")) &&
        language=="en-US" && origin=="laptop_asr" && start_ms==0 && end_ms==ms && ms in 1..300000 &&
        trust=="generated_interpretation" && review=="required" && text.isNotBlank() && text.codePointCount(0,text.length)<=4000
    override fun toString()="LaptopInterpretation(redacted)"
}

@Serializable data class PlayRequest(
    val version:String,val device_id:UUID,val stream_id:UUID,val epoch:Long,val request_id:UUID,
    val attempt:Int,val sentence:Int,val frame:Int,
){ override fun toString()="PlayRequest(redacted)" }

@Serializable data class PlaybackFrame(val binding:PlayRequest,val voice:String,val rate:Int,val pcm:String,
    val last:Boolean,val complete:Boolean) { override fun toString()="PlaybackFrame(redacted)" }

class PlaybackCursor(id:UUID,attempt:Int,epoch:Long) {
    private var coordinate=PlayRequest(LAPTOP_SPEECH,UUID.randomUUID(),UUID.randomUUID(),epoch,id,attempt,0,0)
    var done=false
        private set
    fun next()=coordinate
    fun consume(frame:PlaybackFrame):ByteArray {
        require(!done && frame.binding==coordinate && frame.voice=="Bella" && frame.rate==24000 &&
            frame.pcm.length<=16000 && (!frame.complete || frame.last))
        val bytes=Base64.getDecoder().decode(frame.pcm)
        require((bytes.isNotEmpty() || frame.complete) && bytes.size%2==0 && bytes.size<=12000 &&
            Base64.getEncoder().encodeToString(bytes)==frame.pcm)
        done=frame.complete
        coordinate=if(frame.last) coordinate.copy(sentence=coordinate.sentence+1,frame=0)
            else coordinate.copy(frame=coordinate.frame+1)
        require(done || coordinate.sentence<=8 && coordinate.frame<96)
        return bytes
    }
}
