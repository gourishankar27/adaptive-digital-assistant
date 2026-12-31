package dev.ada.assistant.ui

import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class VoiceComposerTest {
    private val ready = VoiceState(enabled = true, longFormEnabled = true)

    @Test fun anIdleChatShowsNothingAboutVoice() {
        assertNull(voiceStop(ready))
        assertNull(voiceStatusLine(ready))
        assertNull(voiceStatusLine(ready.copy(longFormEnabled = false)))
        assertNull(voiceStatusLine(VoiceState(notice = "Voice is off")))
    }

    @Test fun listeningAfterHelloAdaCanBeStopped() {
        val listening = ready.copy(phase = VoicePhase.Recording, durationMs = 4_200)
        assertEquals(VoiceStop.Listening, voiceStop(listening))
        assertEquals("Recording · 4s / 2h · tap Stop to finish", voiceStatusLine(listening))
        assertEquals("Listening · pause when you are done", voiceStatusLine(listening.copy(wakeNotice = "Listening · pause when you are done")))
        assertNull(voiceStop(ready.copy(phase = VoicePhase.Transcribing)))
    }

    @Test fun readingAnAnswerCanBeStoppedButTheGreetingShowsNoStop() {
        assertEquals(VoiceStop.Reading, voiceStop(ready.copy(playing = true, playbackRequest = UUID.randomUUID())))
        assertEquals(VoiceStop.Reading, voiceStop(ready.copy(playbackLoading = true, playbackRequest = UUID.randomUUID())))
        assertNull(voiceStop(ready.copy(playing = true)))
        assertNull(voiceStop(ready.copy(playbackRequest = UUID.randomUUID())))
    }

    @Test fun aProblemStaysVisible() {
        assertEquals("No transcript was recognized.", voiceStatusLine(ready.copy(phase = VoicePhase.Error, notice = "No transcript was recognized.")))
        assertEquals("Setting up continuous recording…", voiceStatusLine(ready.copy(modelWork = true)))
    }
}
