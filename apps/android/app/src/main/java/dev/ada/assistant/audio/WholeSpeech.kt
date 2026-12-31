package dev.ada.assistant.audio

import kotlin.math.sqrt

private const val RATE = 16_000
private const val FRAME = 320

/** Tells speech from the room's own noise, in 20 ms steps. It decides only when to stop or split. */
class SpeechLevel {
    private val recent = FloatArray(200)
    private var count = 0L
    private var loud = 0
    @Volatile private var quiet = 0L // The recorder thread writes, the screen reads.
    var voiced = false
        private set
    /** Milliseconds since the last speech. */
    val quietMs get() = quiet * 20

    fun add(samples: FloatArray) {
        var at = 0
        while (at + FRAME <= samples.size) { frame(energy(samples, at, FRAME)); at += FRAME }
    }

    private fun frame(level: Float) {
        recent[(count++ % recent.size).toInt()] = level
        var floor = Float.MAX_VALUE
        for (i in 0 until minOf(count, recent.size.toLong()).toInt()) floor = minOf(floor, recent[i])
        loud = if (level > maxOf(0.004f, floor * 2.5f)) loud + 1 else 0
        // One or two loud frames are a click or a tap on the table.
        if (loud >= 3) { quiet = 0; voiced = true } else quiet++
    }

    fun clearVoiced() { voiced = false }
}

internal fun energy(samples: FloatArray, from: Int, length: Int): Float {
    var sum = 0.0
    for (i in from until from + length) sum += samples[i] * samples[i]
    return sqrt(sum / length).toFloat()
}

/**
 * Runs a model that reads whole stretches of speech as if it were a streaming one. The current stretch
 * is read again about twice a second, so words appear while the person speaks and earlier ones are
 * corrected. A stretch ends at a clear pause, or at the quietest moment once it reaches 20 seconds.
 */
class WholeSpeechDecoder(private val read: (FloatArray) -> String, private val release: () -> Unit) : StreamingSpeechDecoder {
    private val level = SpeechLevel()
    private var audio = FloatArray(RATE * 8)
    private var size = 0
    private var decoded = 0
    private var words = ""
    private var keepFrom = 0
    private var ended = false
    private var finishing = false
    private var done = false

    override fun accept(samples: FloatArray) {
        if (size + samples.size > audio.size) {
            val larger = audio.copyOf(maxOf(audio.size * 2, size + samples.size))
            audio.fill(0f); audio = larger
        }
        samples.copyInto(audio, size)
        size += samples.size
        level.add(samples)
    }

    private fun paused() = words.isNotEmpty() && size >= SPLIT_AFTER && level.quietMs >= 2_000

    override fun ready(): Boolean {
        if (ended) return false
        if (finishing) return !done
        val waiting = size - decoded
        return size >= LONGEST || paused() || (level.voiced && (level.quietMs >= 300 || waiting >= RATE / 2 + size / 20)) ||
            waiting >= RATE * 3 / 2 + size / 20
    }

    override fun decode() {
        val end = when {
            finishing || paused() -> size
            size >= LONGEST -> quietest()
            else -> null
        }
        val stretch = audio.copyOf(end ?: size)
        words = try { read(stretch).trim() } finally { stretch.fill(0f) }
        decoded = size
        level.clearVoiced()
        if (finishing) done = true
        else if (end != null) { ended = true; keepFrom = end }
    }

    /** The quietest fifth of a second near the end, so that a word is not cut in two. */
    private fun quietest(): Int {
        val span = RATE / 5
        var best = size
        var lowest = Float.MAX_VALUE
        var at = size - RATE * 5
        while (at + span <= size) {
            val now = energy(audio, at, span)
            if (now < lowest) { lowest = now; best = at + span / 2 }
            at += FRAME
        }
        return best
    }

    override fun text() = words
    override fun endpoint() = ended

    override fun reset() {
        audio.copyInto(audio, 0, keepFrom, size)
        val left = size - keepFrom
        audio.fill(0f, left, size)
        size = left; decoded = 0; keepFrom = 0; words = ""; ended = false
    }

    override fun finish() { finishing = true }
    override fun close() { audio.fill(0f); release() }

    private companion object {
        const val LONGEST = RATE * 20
        const val SPLIT_AFTER = RATE * 8
    }
}
