package dev.ada.assistant.audio

internal const val JOINED_WAKE_TAG = "HELLO_ADA_JOINED"

/**
 * A phrase can straddle the spotter's decoding blocks. Start the second stream
 * 160 ms out of phase by feeding silence once. Both then consume the same live
 * frames immediately. The streams share the model and retain no audio here.
 */
internal class WakeStreams<S : Any>(
    staggered: Boolean,
    open: () -> S,
    private val feed: (S, FloatArray) -> String,
    private val release: (S) -> Unit,
) : WakeWordDecoder {
    private val primary = open()
    private val secondary = try {
        if (staggered) open().also { stream ->
            try {
                feed(stream, FloatArray(2560))
            } catch (failure: Throwable) {
                release(stream)
                throw failure
            }
        } else null
    } catch (failure: Throwable) {
        release(primary)
        throw failure
    }
    private var duplicateWindow = 0

    override fun accept(samples: FloatArray): Boolean {
        val first = feed(primary, samples).isNotEmpty()
        // Always advance both streams, including on a match in the first one.
        // Only the blended pronunciations get an extra chance. Accepting the
        // standard spelling twice also picks up more similar-sounding names.
        val second = feed(secondary ?: return first, samples) == JOINED_WAKE_TAG
        duplicateWindow = (duplicateWindow - samples.size).coerceAtLeast(0)
        if (duplicateWindow > 0 || (!first && !second)) return false
        // Merge the two reports of one utterance. The service still owns its
        // separate five-second alert cooldown and all launch permissions.
        duplicateWindow = 16000
        return true
    }

    override fun close() {
        try { secondary?.let(release) } finally { release(primary) }
    }
}
