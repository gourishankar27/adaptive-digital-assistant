package dev.ada.assistant.audio

import dev.ada.assistant.data.SessionIdentity
import java.util.UUID

/** Process-local permission to listen is never an authentication credential. */
object WakeAuthority {
    data class Grant(
        val identity: SessionIdentity, val conversation: UUID, val scope: UUID,
        val dataEpoch: Long, val expiresAt: Long, val persistent: Boolean = false,
        val sessionId: UUID? = null, val leaseId: UUID = UUID.randomUUID(),
        val offlineAllowed: Boolean = false, val suspended: Boolean = false,
    )

    private var grant: Grant? = null
    @Volatile var stopped: (() -> Unit)? = null

    @Synchronized fun arm(value: Grant, now: Long = System.currentTimeMillis()) {
        require(value.dataEpoch >= 0 && value.expiresAt > now && !value.suspended)
        require(value.persistent || (!value.offlineAllowed && value.expiresAt - now <= 900_000))
        revoke()
        grant = value
    }

    /** Only a server-verified, unexpired grant may be used for private operations. */
    @Synchronized fun current(now: Long = System.currentTimeMillis()) =
        grant?.takeIf { !it.suspended && it.expiresAt > now }

    /** For local cues, microphone control and re-verification only. */
    @Synchronized fun listener(now: Long = System.currentTimeMillis()) =
        grant?.takeIf { it.offlineAllowed || (!it.suspended && it.expiresAt > now) }

    @Synchronized fun offline(expected: Grant): Boolean {
        if (grant !== expected) return false
        if (!expected.offlineAllowed) {
            revoke()
            return false
        }
        if (!expected.suspended) grant = expected.copy(suspended = true)
        return true
    }

    /**
     * The server could not be reached. An ordinary grant stays usable until the expiry the server
     * already verified, so one dropped connection cannot silently end listening. Nothing is extended.
     */
    @Synchronized fun unreachable(expected: Grant, now: Long = System.currentTimeMillis()): Boolean =
        if (expected.offlineAllowed) offline(expected)
        else grant === expected && listener(now) === expected

    /** True when this lease ran out while the server was unreachable, rather than being revoked. */
    @Synchronized fun expired(leaseId: UUID, now: Long = System.currentTimeMillis()) =
        grant?.let { it.leaseId == leaseId && !it.offlineAllowed && it.expiresAt <= now } == true

    @Synchronized fun extend(expected: Grant, replacement: Grant, now: Long = System.currentTimeMillis()): Boolean =
        current(now) === expected && verified(expected, replacement, now)

    /** A callback for an earlier check cannot overwrite a rearm, sign-out or newer verification. */
    @Synchronized fun verified(expected: Grant, replacement: Grant, now: Long = System.currentTimeMillis()): Boolean {
        if (listener(now) !== expected || replacement.suspended || replacement.expiresAt <= now) return false
        if (expected.sessionId != null && expected.sessionId != replacement.sessionId) return false
        if (expected.copy(expiresAt = replacement.expiresAt, sessionId = replacement.sessionId,
                suspended = false) != replacement) return false
        grant = replacement
        return true
    }

    fun sameLease(expected: Grant) = listener()?.leaseId == expected.leaseId

    @Synchronized fun revokeLease(leaseId: UUID) {
        if (grant?.leaseId == leaseId) revoke()
    }

    @Synchronized fun revoke() {
        grant = null
        stopped?.invoke()
    }
}
