package dev.ada.assistant

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import androidx.test.platform.app.InstrumentationRegistry
import dev.ada.assistant.audio.AudioSession
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Plays and records nothing. It only asks Android for the sound the way other apps do. */
class AudioInterruptionNativeTest {
    private val context = InstrumentationRegistry.getInstrumentation().targetContext
    private val manager = context.getSystemService(Context.AUDIO_SERVICE) as AudioManager

    private fun during(gain: Int, usage: Int): Pair<Int, List<String>> {
        var ended = 0
        val seen = mutableListOf<String>()
        val session = AudioSession(context, { synchronized(seen) { seen += it } }) { ended++ }
        val other = AudioFocusRequest.Builder(gain).setAudioAttributes(AudioAttributes.Builder().setUsage(usage).build())
            .setOnAudioFocusChangeListener({ }, Handler(Looper.getMainLooper())).build()
        try {
            InstrumentationRegistry.getInstrumentation().runOnMainSync { assertTrue(session.acquire()) }
            assertEquals(AudioManager.AUDIOFOCUS_REQUEST_GRANTED, manager.requestAudioFocus(other))
            Thread.sleep(700)
        } finally {
            manager.abandonAudioFocusRequest(other)
            InstrumentationRegistry.getInstrumentation().runOnMainSync { session.release() }
        }
        return ended to synchronized(seen) { seen.toList() }
    }

    @Test fun aNotificationSoundDoesNotStopAda() =
        assertEquals(0 to listOf("focus_request_granted", "focus_duck_loss"),
            during(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK, AudioAttributes.USAGE_NOTIFICATION))

    @Test fun anAppThatTakesTheSoundStopsAda() {
        assertEquals(1 to listOf("focus_request_granted", "focus_transient_loss"),
            during(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT, AudioAttributes.USAGE_MEDIA))
        assertEquals(1 to listOf("focus_request_granted", "focus_loss"),
            during(AudioManager.AUDIOFOCUS_GAIN, AudioAttributes.USAGE_MEDIA))
    }
}
