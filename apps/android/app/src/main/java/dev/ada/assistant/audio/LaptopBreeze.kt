package dev.ada.assistant.audio

import dev.ada.assistant.data.LaptopSound
import dev.ada.assistant.data.LaptopVoiceNotReady
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicLong

const val LAPTOP_BREEZE = "laptop/breeze"

/** How the last answer was spoken. [problem] is set when the phone's own voice had to take over. */
data class LaptopReport(val firstSoundMs: Long?, val problem: Problem?, val gaps: Int = 0) {
    enum class Problem { NotReady, NoSound, Broke }
    fun words() = when (problem) {
        null -> "Last time Breeze spoke, %.1f seconds after the words were ready%s.".format(java.util.Locale.US, (firstSoundMs ?: 0) / 1000.0,
            if (gaps == 0) "" else ", but the connection was slow and left a gap")
        Problem.NotReady -> "Last time the voice on this phone spoke, because Breeze was not ready."
        Problem.NoSound -> "Last time the voice on this phone spoke, because no sound came from your laptop."
        Problem.Broke -> "Last time the connection to your laptop broke off or was too slow, and the voice on this phone finished."
    }
}

/** One request to the laptop: whole sentences, and the silence that follows them. */
internal data class LaptopPiece(val text: String, val pauseMs: Int)

/** Short requests, so that little has to be said again when the connection breaks. */
internal fun laptopPieces(text: String, limit: Int = 600): List<LaptopPiece> =
    text.trim().split(Regex("\\n\\s*\\n")).filter { it.isNotBlank() }.flatMap { paragraph ->
        val parts = mutableListOf<String>()
        for (sentence in paragraph.trim().split(Regex("(?<=[.!?…])\\s+"))) {
            var rest = sentence
            while (rest.length > limit) {
                val cut = rest.lastIndexOf(' ', limit).takeIf { it > 0 } ?: if (rest[limit - 1].isHighSurrogate()) limit - 1 else limit
                parts += rest.substring(0, cut); rest = rest.substring(cut).trim()
            }
            if (rest.isEmpty()) continue
            if (parts.isNotEmpty() && parts.last().length + rest.length < limit) parts[parts.lastIndex] += " $rest" else parts += rest
        }
        parts.mapIndexed { at, part -> LaptopPiece(part, if (at < parts.lastIndex) 250 else 600) }
    }.let { all -> all.dropLast(1) + all.takeLast(1).map { it.copy(pauseMs = 0) } }

/** What is still to be said after hearing [seconds] of [text]: from the start of the sentence that broke off. */
internal fun unheard(text: String, seconds: Double): String {
    val heard = (seconds * LETTERS_A_SECOND).toInt()
    val starts = listOf(0) + Regex("(?<=[.!?…])\\s+").findAll(text).map { it.range.last + 1 }
    return text.substring(starts.last { it <= heard })
}
private const val LETTERS_A_SECOND = 14
private const val MOST_GAPS = 2

/**
 * Speaks with Breeze on the owner's laptop. The sound is fetched as fast as it comes and waits in memory,
 * so a short drop of the connection is not heard. [standIn] speaks when the laptop does not.
 */
class LaptopBreeze(
    private val open: (String) -> LaptopSound, private val standIn: () -> LocalVoiceSynthesizer,
    private val patienceMs: Long = 3_000, private val report: (LaptopReport) -> Unit,
) : LocalVoiceSynthesizer {
    override val sampleRate get() = 24_000
    override val changesSpeed get() = false
    private object Said
    private object Finished
    private class Broken(val why: LaptopReport.Problem)

    private inner class Line(private val pieces: List<LaptopPiece>) : AutoCloseable {
        val waiting = LinkedBlockingQueue<Any>(900) // More than two minutes of sound.
        val samples = AtomicLong()
        @Volatile private var over = false
        @Volatile private var sound: LaptopSound? = null
        private val reader = Thread({ fetch() }, "laptop-voice").apply { isDaemon = true; start() }
        private fun put(item: Any) {
            if (item is FloatArray) samples.addAndGet(item.size.toLong())
            while (!over && !waiting.offer(item, 100, TimeUnit.MILLISECONDS)) Unit
        }
        private fun fetch() {
            try {
                for (piece in pieces) {
                    open(piece.text).use { line ->
                        sound = line
                        while (!over) put(line.read() ?: break)
                    }
                    if (over) return
                    put(Said)
                    if (piece.pauseMs > 0) put(FloatArray(sampleRate / 1000 * piece.pauseMs))
                }
                put(Finished)
            } catch (error: Exception) {
                if (!over) runCatching { put(Broken(if (error is LaptopVoiceNotReady) LaptopReport.Problem.NotReady else LaptopReport.Problem.Broke)) }
            }
        }
        val done get() = !reader.isAlive
        override fun close() { over = true; sound?.hangUp(); waiting.clear() }
    }

    override fun speak(text: String, voice: Int, speed: Float, cancelled: () -> Boolean, heard: SpokenAudio) {
        val begin = System.nanoTime()
        fun since() = (System.nanoTime() - begin) / 1_000_000
        val pieces = laptopPieces(text)
        var at = 0; var played = 0L; var first: Long? = null
        var problem: LaptopReport.Problem? = null
        var gaps = 0; var silentAt = 0L // When everything that was handed over has been heard.
        Line(pieces).use { line ->
            while (problem == null) {
                while (first != null && line.waiting.isEmpty() && !line.done && !cancelled() && since() < silentAt) Thread.sleep(5)
                if (line.waiting.isEmpty() && !line.done) {
                    // At the start, or when the connection is too slow: one longer wait instead of many gaps.
                    if (first != null && ++gaps > MOST_GAPS) { problem = LaptopReport.Problem.Broke; break }
                    val enough = line.samples.get() + sampleRate * (if (first == null) 3L else 15L) / 10
                    val end = since() + patienceMs
                    while (!cancelled() && !line.done && since() < end && line.samples.get() < enough) Thread.sleep(10)
                    if (line.waiting.isEmpty() && !line.done) problem = if (first == null) LaptopReport.Problem.NoSound else LaptopReport.Problem.Broke
                }
                if (cancelled()) return
                when (val item = line.waiting.poll()) {
                    is FloatArray -> {
                        if (first == null) { first = since(); report(LaptopReport(first, null)) }
                        played += item.size
                        silentAt = maxOf(silentAt, since()) + (item.size * 1000L / sampleRate / speed).toLong()
                        if (!heard.accept(item)) return
                    }
                    Said -> { at++; played = 0 }
                    Finished -> { if (gaps > 0) report(LaptopReport(first, null, gaps)); return }
                    is Broken -> problem = if (first == null && item.why == LaptopReport.Problem.Broke) LaptopReport.Problem.NoSound else item.why
                }
            }
        }
        report(LaptopReport(first, problem, gaps))
        if (at == pieces.size) return
        val rest = (listOf(unheard(pieces[at].text, played.toDouble() / sampleRate)) + pieces.drop(at + 1).map { it.text }).joinToString("\n\n")
        standIn().use { it.speak(rest, voice, speed, cancelled, heard) }
    }
    override fun generate(text: String, voice: Int, speed: Float, cancelled: () -> Boolean): FloatArray = error("Breeze speaks while it makes the sound")
    override fun close() {}
}
