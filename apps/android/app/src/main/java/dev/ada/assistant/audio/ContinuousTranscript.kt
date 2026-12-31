package dev.ada.assistant.audio

import dev.ada.assistant.data.*
import java.util.UUID

/** Endpoints commit an internal segment, never the recording/turn. No PCM is retained. */
class ContinuousTranscript {
    private val rows = mutableListOf<TranscriptSegmentDto>()
    fun segments(): List<TranscriptSegmentDto> = rows.toList()
    fun text(partial: String = ""): String = (rows.map { it.text } + partial.takeIf { it.isNotBlank() }.orEmpty()).filter { it.isNotEmpty() }.joinToString(" ")
    fun commit(text: String, endMs: Long): Boolean {
        if (text.isBlank()) return false
        require(rows.size < 512 && voiceTextValid(text,LONG_VOICE_TEXT))
        val next = text(text)
        require(voiceTextValid(next,LONG_VOICE_TEXT))
        require(endMs in 1..LONG_VOICE_DURATION && (rows.lastOrNull()?.end_ms ?: 0) <= endMs)
        rows += TranscriptSegmentDto(UUID.randomUUID(),rows.size,endMs,text,voiceHash(text))
        return true
    }
}

interface StreamingSpeechDecoder : AutoCloseable {
    fun accept(samples: FloatArray)
    fun ready(): Boolean
    fun decode()
    fun text(): String
    fun endpoint(): Boolean
    fun reset()
    fun finish()
}
interface WakeWordDecoder : AutoCloseable { fun accept(samples: FloatArray): Boolean }
/** Takes 24 kHz audio as it is made. Returning false stops the voice. */
fun interface SpokenAudio { fun accept(samples: FloatArray): Boolean }
interface LocalVoiceSynthesizer : AutoCloseable {
    val sampleRate: Int
    /** False when the player has to change the speed instead. */
    val changesSpeed: Boolean get() = true
    fun speak(text: String, voice: Int, speed: Float, cancelled: () -> Boolean, heard: SpokenAudio) {
        var at = 0
        while (at < text.length && !cancelled()) {
            val end = spokenPieceEnd(text, at)
            if (!heard.accept(generate(text.substring(at, end), voice, speed, cancelled))) return
            at = end
        }
    }
    fun generate(text: String, voice: Int, speed: Float, cancelled: () -> Boolean): FloatArray
}

interface LocalSpeechRuntime {
    val available: Boolean
    val installed: Boolean
    val modelDigest: String
    val listening: ListeningEngine get() = ListeningEngine.Zipformer
    /** Loads the listening model early, so that the first words appear sooner. */
    fun prepare() {}
    fun install()
    fun remove()
    fun recognizer(): StreamingSpeechDecoder
    fun wakeDetector(): WakeWordDecoder
    fun synthesizer(): LocalVoiceSynthesizer
    val brooklynInstalled: Boolean get() = false
    fun brooklyn(): LocalVoiceSynthesizer = error("Brooklyn is not installed")
}
