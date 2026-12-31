package dev.ada.assistant.audio

import dev.ada.assistant.data.SessionIdentity
import java.util.UUID
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Who was listening when the phrase was heard. It holds no sound, words or credential. */
data class WakeCall(val identity: SessionIdentity, val dataEpoch: Long, val conversation: UUID, val at: Long) {
    constructor(grant: WakeAuthority.Grant, at: Long) : this(grant.identity, grant.dataEpoch, grant.conversation, at)
    fun fresh(now: Long) = now - at in 0..WakeCalls.FRESH_MS
}

/**
 * One "Hello Ada" on an unlocked phone, kept just long enough for ADA to come to the front.
 * Used once, never replayed after a lock or a delay, and only in memory. A turn that was cut off
 * before the microphone opened may be offered [again] within the same time limit.
 */
object WakeCalls {
    const val FRESH_MS = 12_000L
    private val mutable = MutableStateFlow<WakeCall?>(null)
    val waiting = mutable.asStateFlow()
    fun heard(call: WakeCall) { mutable.value = call }
    fun take(call: WakeCall, now: Long) = mutable.compareAndSet(call, null) && call.fresh(now)
    /** A newer wake wins, and the original time limit still applies. */
    fun again(call: WakeCall, now: Long) = call.fresh(now) && mutable.compareAndSet(null, call)
    fun clear() { mutable.value = null }
}
