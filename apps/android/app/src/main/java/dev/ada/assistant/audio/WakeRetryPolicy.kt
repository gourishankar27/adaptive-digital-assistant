package dev.ada.assistant.audio

/**
 * Consecutive wake-microphone failures (route change, mute, read error, or silence that no
 * other recording explains).
 * Each failure waits a little longer; the fifth in a row gives up. A microphone that stayed
 * open for [cleanWindowMs] before failing or pausing resets the count.
 */
class WakeRetryPolicy(
    private val maxFailures: Int = 5,
    private val cleanWindowMs: Long = 30_000,
    private val delaysMs: List<Long> = listOf(1_000, 2_000, 4_000, 8_000),
) {
    var failures = 0
        private set
    private var openedAt: Long? = null

    fun opened(now: Long) { openedAt = now }

    /** A pause or deliberate stop is not a failure. */
    fun closed(now: Long) { forgiveIfClean(now); openedAt = null }

    /** Returns the delay before retrying, or null to give up. */
    fun failed(now: Long): Long? {
        forgiveIfClean(now)
        openedAt = null
        failures++
        if (failures >= maxFailures) return null
        return delaysMs[(failures - 1).coerceAtMost(delaysMs.lastIndex)]
    }

    private fun forgiveIfClean(now: Long) {
        val start = openedAt ?: return
        if (now - start >= cleanWindowMs) failures = 0
    }
}

/** Server checks cannot spend the five microphone retries or determine CPU lease length. */
class WakeNetworkDelay(private val jitter: () -> Long = { kotlin.random.Random.nextLong(0, 5001) }) {
    private var waitMs = 30_000L

    fun next(offline: Boolean): Long {
        if (!offline) {
            waitMs = 30_000L
            return waitMs
        }
        val next = (waitMs + jitter()).coerceIn(30_000L, 600_000L)
        waitMs = (waitMs * 2).coerceAtMost(600_000L)
        return next
    }

    companion object {
        const val CPU_MS = 600_000L
        const val RENEW_MS = 480_000L
    }
}

internal fun pauseForCall(mode: Int): Boolean = mode == android.media.AudioManager.MODE_IN_CALL ||
    mode == android.media.AudioManager.MODE_IN_COMMUNICATION || mode == android.media.AudioManager.MODE_RINGTONE

/** Hello Ada is the lowest-priority microphone user on the phone. */
internal object WakeSharing {
    /** How long the microphone must stay free before the wake listens again. */
    const val QUIET_MS = 1_000L

    /** True when a recording other than the wake's own session [mine] is active. */
    fun others(activeSessions: List<Int>, mine: Int?): Boolean = activeSessions.any { it != mine }

    /**
     * Android's hidden MediaRecorder.AudioSource.HOTWORD. The phone's own "Hey Google" check records
     * for a second or two at a time beside other apps, so it is no reason to stop listening.
     */
    const val HOTWORD_SOURCE = 1999

    /** Every tenth 20 ms frame, and only with ADA in front. Behind another app, Android silences the wake itself. */
    fun checkNow(frame: Int, adaInFront: Boolean): Boolean = adaInFront && frame % 10 == 0
}
