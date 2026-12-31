package dev.ada.assistant.audio

import org.junit.Assert.*
import org.junit.Test

class MicFirstTest {
    private fun yields(steps: ScreenApp.() -> Unit) = ScreenApp().apply(steps).current in MicFirst.packages

    @Test fun yieldsOnlyWhileVoiceRecorderIsOnScreen() {
        assertFalse(yields { })
        assertTrue(yields { resumed(MicFirst.VOICE_RECORDER) })
        assertFalse(yields { resumed("com.example.other") })
        assertFalse(yields { resumed(MicFirst.VOICE_RECORDER); paused(MicFirst.VOICE_RECORDER) })
        assertFalse(yields { resumed(MicFirst.VOICE_RECORDER); resumed("com.example.other") })
    }

    @Test fun aLatePauseOfThePreviousAppDoesNotHideVoiceRecorder() {
        assertTrue(yields { resumed("com.example.other"); resumed(MicFirst.VOICE_RECORDER); paused("com.example.other") })
    }

    @Test fun replayingOverlappingEventsEndsInTheSameState() {
        val leave: ScreenApp.() -> Unit = {
            resumed(MicFirst.VOICE_RECORDER); paused(MicFirst.VOICE_RECORDER); resumed("com.example.home")
        }
        assertFalse(yields { leave(); leave() })
        assertTrue(yields { leave(); resumed(MicFirst.VOICE_RECORDER); leave(); resumed(MicFirst.VOICE_RECORDER) })
    }
}
