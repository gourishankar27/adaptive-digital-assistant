package dev.ada.assistant.audio

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.PlaybackParams
import android.os.Handler
import android.os.Looper
import dev.ada.assistant.data.LaptopSound
import dev.ada.assistant.ui.*
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicLong

class PrivateSpeechStack(context: Context) {
    val runtime=LocalSpeechFactory.create(context.applicationContext)
    val capture=SelectableCapture(AndroidSpeechCapture(context),ContinuousSpeechCapture(context,runtime),runtime)
    val playback=SelectablePlayback(AndroidSpeechPlayback(context),NeuralSpeechPlayback(context,runtime))
}

class SelectableCapture(private val platform: SpeechCapture, private val continuous: SpeechCapture, private val runtime: LocalSpeechRuntime) : SpeechCapture {
    private var useContinuous=false
    private val active get() = if(useContinuous) continuous else platform
    override val availability get() = active.availability
    override val version get() = active.version
    override val adapterInfo get() = active.adapterInfo
    override val longForm get() = useContinuous
    override val longFormAvailable get() = runtime.installed
    override val modelSha256 get() = active.modelSha256
    override val engineId get() = active.engineId
    override val quietMs get() = active.quietMs
    override fun prepare() = active.prepare()
    override fun selectLongForm(enabled: Boolean): Boolean {
        if(enabled && !runtime.installed) return false
        cancel(); useContinuous=enabled; return true
    }
    override fun transcriptSegments() = active.transcriptSegments()
    override fun capturedDurationMs() = active.capturedDurationMs()
    override fun start(language: String, listener: CaptureListener) = active.start(language,listener)
    override fun stop() = active.stop()
    override fun cancel() { platform.cancel(); continuous.cancel() }
    override fun close() { platform.close(); continuous.close() }
}

class SelectablePlayback(private val platform: SpeechPlayback, private val neural: SpeechPlayback) : SpeechPlayback {
    override val adapterInfo get() = SpeechAdapterInfo("ada.local-playback.v2",SpeechTask.Tts,"Installed platform voices; optional local neural voices")
    override fun initialize(ready: (List<SpeechVoice>) -> Unit) {
        neural.initialize { n ->
            // Android's own voices can take seconds to answer. ADA's voice does not wait for them.
            if(n.isNotEmpty()) ready(n)
            platform.initialize { p -> ready(p.map { it.copy(id="platform/${it.id}") }+n) }
        }
    }
    override fun play(text: String, voice: String, speed: Float, finished: (String?) -> Unit) {
        stop()
        if(voice.startsWith("neural/") || voice==LAPTOP_BREEZE) neural.play(text,voice,speed,finished)
        else if(voice.startsWith("platform/")) platform.play(text,voice.removePrefix("platform/"),speed,finished)
        else finished("voice_unavailable")
    }
    override fun laptopVoice(open: ((String) -> LaptopSound)?, report: (LaptopReport) -> Unit) = neural.laptopVoice(open, report)
    override fun stop() { platform.stop(); neural.stop() }
    override fun close() { platform.close(); neural.close() }
}

/** Ends a piece after a space where possible. The local voice refuses more than 240 characters. */
internal fun spokenPieceEnd(text: String, at: Int): Int {
    var end=minOf(text.length,at+240)
    if(end<text.length) { val space=text.lastIndexOf(' ',end-1); if(space>at+80) end=space+1 }
    if(end<text.length && text[end-1].isHighSurrogate()) end--
    return end
}

/** Plays a local voice while it is still speaking. No audio is written to a file. */
class NeuralSpeechPlayback(context: Context, private val runtime: LocalSpeechRuntime) : SpeechPlayback {
    private val executor=Executors.newSingleThreadExecutor()
    private val handler=Handler(Looper.getMainLooper())
    private val generation=AtomicLong()
    private val audio=AudioSession(context) { fail("interrupted") }
    @Volatile private var track: AudioTrack?=null
    private var completion: ((String?) -> Unit)?=null
    private var laptop: ((String) -> LaptopSound)?=null
    private var report: (LaptopReport) -> Unit={}
    override fun laptopVoice(open: ((String) -> LaptopSound)?, report: (LaptopReport) -> Unit): Boolean { laptop=open; this.report=report; return true }
    override val adapterInfo get() = SpeechAdapterInfo(if(runtime.brooklynInstalled) "phonon.brooklyn.q8" else "sherpa.kokoro.en.v019",SpeechTask.Tts,"On this phone; no network or voice cloning")
    override fun initialize(ready: (List<SpeechVoice>) -> Unit) = ready(if(runtime.brooklynInstalled) listOf(
        SpeechVoice(BROOKLYN_VOICE,"Brooklyn · ADA's voice","en-US")) else if(!runtime.installed) emptyList() else listOf(
        SpeechVoice("neural/1","Bella · feminine English · local neural","en-US"),
        SpeechVoice("neural/2","Nicole · feminine English · local neural","en-US"),
        SpeechVoice("neural/3","Sarah · feminine English · local neural","en-US"),
        SpeechVoice("neural/4","Sky · feminine English · local neural","en-US")))
    override fun play(text: String, voice: String, speed: Float, finished: (String?) -> Unit) {
        stop(); val key=generation.get(); completion=finished
        val fromLaptop=laptop?.takeIf { voice==LAPTOP_BREEZE }; val told=report
        val brooklyn=voice==BROOKLYN_VOICE || fromLaptop!=null && runtime.brooklynInstalled
        val sid=if(brooklyn) 0 else if(fromLaptop!=null) 1 else voice.removePrefix("neural/").toIntOrNull() ?: -1
        if(!(if(fromLaptop!=null) true else if(brooklyn) runtime.brooklynInstalled else runtime.installed && sid in 1..4) || text.length>12000 || text.isBlank() || speed !in setOf(.75f,1f,1.25f,1.5f)) { fail("voice_unavailable"); return }
        if(!VoiceAudioCoordinator.acquire(this,VoiceAudioCoordinator.Use.Playback) { fail("interrupted") } || !audio.acquire()) { fail("interrupted"); return }
        executor.execute {
            try {
                val own={ if(brooklyn) runtime.brooklyn() else runtime.synthesizer() }
                (if(fromLaptop!=null) LaptopBreeze(fromLaptop,own) { handler.post { told(it) } } else own()).use { engine ->
                    val minimum=AudioTrack.getMinBufferSize(engine.sampleRate,AudioFormat.CHANNEL_OUT_MONO,AudioFormat.ENCODING_PCM_FLOAT)
                    require(minimum>0)
                    val player=AudioTrack.Builder().setAudioAttributes(speechAudioAttributes())
                        .setAudioFormat(AudioFormat.Builder().setSampleRate(engine.sampleRate).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).setEncoding(AudioFormat.ENCODING_PCM_FLOAT).build())
                        .setTransferMode(AudioTrack.MODE_STREAM).setBufferSizeInBytes(maxOf(minimum,engine.sampleRate/5*4)*2).build()
                    track=player
                    try {
                        require(player.state==AudioTrack.STATE_INITIALIZED)
                        if(speed!=1f && !engine.changesSpeed) player.playbackParams=PlaybackParams().setSpeed(speed).setPitch(1f)
                        player.play()
                        engine.speak(text,sid,speed,{ generation.get()!=key }) { samples ->
                            try {
                                var offset=0
                                while(offset<samples.size && generation.get()==key) {
                                    val written=player.write(samples,offset,minOf(2400,samples.size-offset),AudioTrack.WRITE_BLOCKING)
                                    require(written>0); offset+=written
                                }
                            } finally { samples.fill(0f) }
                            generation.get()==key
                        }
                        if(generation.get()==key) {
                            // AudioTrack writes are backpressured. Drain the small remaining hardware buffer.
                            val deadline=android.os.SystemClock.elapsedRealtime()+1500
                            var previous=player.playbackHeadPosition
                            while(generation.get()==key && android.os.SystemClock.elapsedRealtime()<deadline) {
                                Thread.sleep(50); val next=player.playbackHeadPosition
                                if(next==previous) break
                                previous=next
                            }
                        }
                    } finally { if(track===player) track=null; try { player.stop(); player.flush() } catch (_: Exception) { }; player.release() }
                }
                handler.post { if(generation.get()==key) complete(null) }
            } catch (_: Exception) { handler.post { if(generation.get()==key) complete("playback_failed") } }
        }
    }
    private fun complete(error: String?) { val callback=completion; completion=null; audio.release(); VoiceAudioCoordinator.release(this); callback?.invoke(error) }
    private fun fail(code: String) { stop(); complete(code) }
    override fun stop() {
        generation.incrementAndGet()
        try { track?.pause(); track?.flush() } catch (_: Exception) { }
        audio.release(); VoiceAudioCoordinator.release(this)
    }
    override fun close() { stop(); completion=null; executor.shutdown() }
}
