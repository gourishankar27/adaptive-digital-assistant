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
 * Used once, never replayed after a lock or a delay, and only in memory.
 */
object WakeCalls {
    const val FRESH_MS = 12_000L
    private val mutable = MutableStateFlow<WakeCall?>(null)
    val waiting = mutable.asStateFlow()
    fun heard(call: WakeCall) { mutable.value = call }
    fun take(call: WakeCall, now: Long) = mutable.compareAndSet(call, null) && call.fresh(now)
    fun clear() { mutable.value = null }
}
