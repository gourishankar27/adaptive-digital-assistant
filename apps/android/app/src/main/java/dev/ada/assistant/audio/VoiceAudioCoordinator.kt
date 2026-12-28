package dev.ada.assistant.audio

/**
 * One process-wide microphone/speaker lease.
 *
 * Capture and playback own the lease exclusively; a newer owner interrupts an older one.
 * The Hello Ada wake is a separate registration that never competes: an owner pauses it,
 * and the last owner's release resumes it. Pausing is not revocation; the wake grant
 * ([WakeAuthority]) is untouched. Callbacks run outside the lock, on the caller's thread,
 * and `pause` runs before [acquire] returns so the wake microphone is closed first.
 */
object VoiceAudioCoordinator {
    enum class Use { Capture, Playback }

    private class Wake(val token: Any, val pause: () -> Unit, val resume: () -> Unit) {
        var paused = false
    }

    private var owner: Any? = null
    private var revoke: (() -> Unit)? = null
    private var wake: Wake? = null

    fun acquire(token: Any, next: Use, interrupted: () -> Unit): Boolean {
        check(next == Use.Capture || next == Use.Playback)
        val previous: (() -> Unit)?
        val pauseWake: (() -> Unit)?
        synchronized(this) {
            if (owner === token) return true
            previous = revoke
            owner = token
            revoke = interrupted
            pauseWake = wake?.takeIf { !it.paused }?.let { it.paused = true; it.pause }
        }
        pauseWake?.invoke()
        previous?.invoke()
        return synchronized(this) { owner === token }
    }

    fun release(token: Any) {
        val resumeWake: (() -> Unit)?
        synchronized(this) {
            if (owner !== token) return
            owner = null
            revoke = null
            resumeWake = wake?.takeIf { it.paused }?.let { it.paused = false; it.resume }
        }
        resumeWake?.invoke()
    }

    /**
     * Registers the single wake listener, replacing any stale registration.
     * Returns true when the microphone is free now; false means it starts paused and
     * [resume] is called once the current owner releases.
     */
    @Synchronized fun registerWake(token: Any, pause: () -> Unit, resume: () -> Unit): Boolean {
        val entry = Wake(token, pause, resume).apply { paused = owner != null }
        wake = entry
        return !entry.paused
    }

    @Synchronized fun unregisterWake(token: Any) {
        if (wake?.token === token) wake = null
    }

    /** True only while [token] is the registered wake and no capture/playback owns audio. */
    @Synchronized fun wakeMayListen(token: Any) = wake?.token === token && wake?.paused == false

    @Synchronized fun busy() = owner != null || wake != null
}
