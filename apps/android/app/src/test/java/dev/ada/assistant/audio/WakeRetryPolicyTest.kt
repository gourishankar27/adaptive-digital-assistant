package dev.ada.assistant.audio

import org.junit.Assert.*
import org.junit.Test

class WakeRetryPolicyTest {
    @Test fun backsOffThenGivesUpOnTheFifthFailureInARow() {
        val policy = WakeRetryPolicy()
        val delays = (1..4).map { policy.opened(it * 100L); policy.failed(it * 100L + 50) }
        assertEquals(listOf(1_000L, 2_000L, 4_000L, 8_000L), delays)
        policy.opened(1_000)
        assertNull(policy.failed(1_050))
        assertEquals(5, policy.failures)
    }

    @Test fun aCleanListeningWindowForgivesEarlierFailures() {
        val policy = WakeRetryPolicy()
        repeat(4) { policy.opened(0); policy.failed(10) }
        policy.opened(1_000)
        assertEquals(1_000L, policy.failed(31_000))
        assertEquals(1, policy.failures)
    }

    @Test fun pausesAreNotFailuresButDoNotHideAFailureStreak() {
        val policy = WakeRetryPolicy()
        repeat(3) { policy.opened(0); policy.failed(10) }
        policy.opened(20); policy.closed(40) // ADA used the microphone briefly
        assertEquals(3, policy.failures)
        policy.opened(50); policy.closed(40_000) // a clean 30 s stretch before pausing
        assertEquals(0, policy.failures)
    }
}
