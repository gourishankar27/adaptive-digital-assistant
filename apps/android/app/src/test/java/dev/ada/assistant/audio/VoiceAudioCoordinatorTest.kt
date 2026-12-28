package dev.ada.assistant.audio

import org.junit.After
import org.junit.Assert.*
import org.junit.Test

class VoiceAudioCoordinatorTest {
    @Test fun offlineStopDuringAudioInterruptionPreventsLateResume() {
        assertTrue(register())
        val capture = Any()
        assertTrue(VoiceAudioCoordinator.acquire(capture,VoiceAudioCoordinator.Use.Capture) {})
        VoiceAudioCoordinator.unregisterWake(wake)
        VoiceAudioCoordinator.release(capture)
        assertEquals(listOf("pause"),events)
        assertFalse(VoiceAudioCoordinator.wakeMayListen(wake))
    }

    private val wake = Any()
    private val events = mutableListOf<String>()
    private fun register() = VoiceAudioCoordinator.registerWake(wake, { events += "pause" }, { events += "resume" })

    @After fun clear() {
        VoiceAudioCoordinator.unregisterWake(wake)
        assertFalse("Each test must release what it acquired", VoiceAudioCoordinator.busy())
    }

    @Test fun captureAndPlaybackPauseTheWakeWithoutRevokingIt() {
        for (use in listOf(VoiceAudioCoordinator.Use.Capture, VoiceAudioCoordinator.Use.Playback)) {
            events.clear()
            assertTrue(register())
            val owner = Any(); var interrupted = false
            assertTrue(VoiceAudioCoordinator.acquire(owner, use) { interrupted = true })
            assertEquals(listOf("pause"), events)
            assertFalse(interrupted)
            assertFalse(VoiceAudioCoordinator.wakeMayListen(wake))
            assertTrue("Pausing keeps the wake registered", VoiceAudioCoordinator.busy())
            VoiceAudioCoordinator.release(owner)
            assertEquals(listOf("pause", "resume"), events)
            assertTrue(VoiceAudioCoordinator.wakeMayListen(wake))
            VoiceAudioCoordinator.unregisterWake(wake)
        }
    }

    @Test fun releaseResumesExactlyOnceAndRepeatedReleaseIsANoOp() {
        register()
        val owner = Any()
        VoiceAudioCoordinator.acquire(owner, VoiceAudioCoordinator.Use.Capture) {}
        VoiceAudioCoordinator.acquire(owner, VoiceAudioCoordinator.Use.Capture) {}
        VoiceAudioCoordinator.release(owner)
        VoiceAudioCoordinator.release(owner)
        assertEquals(listOf("pause", "resume"), events)
    }

    @Test fun handoffResumesOnlyAfterTheLastOwnerReleases() {
        register()
        val capture = Any(); val playback = Any(); var captureInterrupted = false
        VoiceAudioCoordinator.acquire(capture, VoiceAudioCoordinator.Use.Capture) { captureInterrupted = true }
        VoiceAudioCoordinator.acquire(playback, VoiceAudioCoordinator.Use.Playback) {}
        assertTrue(captureInterrupted)
        VoiceAudioCoordinator.release(capture) // stale: playback owns audio now
        assertEquals(listOf("pause"), events)
        VoiceAudioCoordinator.release(playback)
        assertEquals(listOf("pause", "resume"), events)
    }

    @Test fun registeringWhileBusyStartsPausedAndNeverPreempts() {
        val owner = Any(); var interrupted = false
        VoiceAudioCoordinator.acquire(owner, VoiceAudioCoordinator.Use.Capture) { interrupted = true }
        assertFalse(register())
        assertFalse(interrupted)
        assertFalse(VoiceAudioCoordinator.wakeMayListen(wake))
        assertTrue(events.isEmpty())
        VoiceAudioCoordinator.release(owner)
        assertEquals(listOf("resume"), events)
        assertTrue(VoiceAudioCoordinator.wakeMayListen(wake))
    }

    @Test fun unregisteredWakeIsNeverResumedAndStaleUnregisterKeepsTheNewOne() {
        register()
        val owner = Any()
        VoiceAudioCoordinator.acquire(owner, VoiceAudioCoordinator.Use.Capture) {}
        VoiceAudioCoordinator.unregisterWake(wake)
        VoiceAudioCoordinator.release(owner)
        assertEquals(listOf("pause"), events)

        val replacement = Any(); val replacementEvents = mutableListOf<String>()
        register()
        assertTrue(VoiceAudioCoordinator.registerWake(replacement, { replacementEvents += "pause" }, { replacementEvents += "resume" }))
        VoiceAudioCoordinator.unregisterWake(wake) // stale service instance
        assertTrue(VoiceAudioCoordinator.wakeMayListen(replacement))
        VoiceAudioCoordinator.unregisterWake(replacement)
    }
}
