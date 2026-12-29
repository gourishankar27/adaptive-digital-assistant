package dev.ada.assistant.audio

/** The detector can briefly expose a hit while draining a batch of feature frames. */
internal inline fun drainKeywords(ready: () -> Boolean, decode: () -> Unit,
    hit: () -> Boolean, reset: () -> Unit): Boolean {
    while (ready()) {
        decode()
        if (hit()) {
            reset()
            return true
        }
    }
    return false
}

/** Eligibility for a reviewed, foreground-only draft. Nothing here authorizes sending it. */
internal data class WakeTurn(
    val optedIn: Boolean, val visible: Boolean, val privateDisplay: Boolean,
    val currentLease: Boolean, val idle: Boolean, val continuous: Boolean,
    val canUseMicrophone: Boolean, val inCall: Boolean,
) {
    fun mayDraft() = optedIn && visible && privateDisplay && currentLease && idle && continuous &&
        canUseMicrophone && !inCall
}
