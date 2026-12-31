package dev.ada.assistant.audio

import org.junit.Assert.*
import org.junit.Test

class WakeRetryPolicyTest {
    @Test fun callsPauseBothOfflineAndOnlineWithoutConsumingRouteRetries() {
        val policy = WakeRetryPolicy()
        assertTrue(pauseForCall(android.media.AudioManager.MODE_IN_CALL))
        assertTrue(pauseForCall(android.media.AudioManager.MODE_IN_COMMUNICATION))
        assertTrue(pauseForCall(android.media.AudioManager.MODE_RINGTONE))
        assertFalse(pauseForCall(android.media.AudioManager.MODE_NORMAL))
        repeat(6) {
            policy.opened(it * 200L)
            policy.closed(it * 200L + 100)
        }
        assertEquals(1000L, policy.failed(1600))
    }

    @Test fun outagesBackOffIndependentlyFromMicFaultsAndCpuLease() {
        val network = WakeNetworkDelay { 0L }
        assertEquals(listOf(30000L,60000L,120000L,240000L,480000L,600000L,600000L),
            List(7) { network.next(offline = true) })
        assertEquals(30000L, network.next(offline = false))
        assertEquals(30000L, network.next(offline = true))
        assertTrue(WakeNetworkDelay.RENEW_MS < WakeNetworkDelay.CPU_MS)
        assertTrue(WakeNetworkDelay.CPU_MS <= 900000L)
    }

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

    @Test fun onlyRecordingsFromSomewhereElseMakeTheWakeYield() {
        assertFalse(WakeSharing.others(emptyList(), null))
        assertFalse(WakeSharing.others(listOf(7), 7))
        assertTrue(WakeSharing.others(listOf(7, 9), 7))
        // Once the wake has closed its own microphone, any session belongs to someone else.
        assertTrue(WakeSharing.others(listOf(7), null))
    }

    @Test fun theWakeLooksForTheKeyboardMicrophoneOnlyWithAdaInFront() {
        assertEquals(5, (0 until 50).count { WakeSharing.checkNow(it, true) })
        assertEquals(0, (0 until 50).count { WakeSharing.checkNow(it, false) })
    }

    @Test fun yieldingToOtherAppsNeverUsesUpTheRetries() {
        val policy = WakeRetryPolicy()
        repeat(20) { policy.opened(it * 100L); policy.closed(it * 100L + 20) }
        assertEquals(0, policy.failures)
        assertEquals(1_000L, policy.failed(5_000))
    }
}
