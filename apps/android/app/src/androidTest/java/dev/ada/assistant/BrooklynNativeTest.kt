package dev.ada.assistant

import android.os.SystemClock
import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import dev.ada.assistant.audio.*
import dev.ada.assistant.ui.SpeechPlayback
import dev.ada.assistant.ui.SpeechVoice
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

/** Runs the real voice. Install it first with scripts/install_brooklyn.py. The words are invented. */
@RunWith(AndroidJUnit4::class)
class BrooklynNativeTest {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val runtime = LocalSpeechFactory.create(instrumentation.targetContext)

    @Before fun needsTheVoice() = assumeTrue("Brooklyn is not on this device", runtime.brooklynInstalled)

    @Test fun shePlaysAsSheSpeaksAndStopsWhenAsked() = runtime.brooklyn().use { voice ->
        val began = SystemClock.elapsedRealtime()
        var first = 0L; var size = 0; var loudest = 0f
        voice.speak("Hello, I’m ADA 😀. How are you today?", 0, 1f, { false }) { part ->
            if (first == 0L) first = SystemClock.elapsedRealtime() - began
            size += part.size; part.forEach { loudest = maxOf(loudest, kotlin.math.abs(it)) }; true
        }
        assertTrue("$size samples", size in 24_000..240_000)
        assertTrue("silent", loudest > .05f)
        assertTrue("the whole sentence came at once after $first ms", first < SystemClock.elapsedRealtime() - began)
        var parts = 0
        voice.speak("This is a long answer that nobody wants to finish. ".repeat(230), 0, 1f, { false }) { ++parts < 2 }
        assertEquals(2, parts)
        assertThrows(IllegalStateException::class.java) { voice.speak("Hello", 0, 1f, { false }) { error("speaker gone") } }
        assertTrue(voice.generate("Yes", 0, 1f) { false }.isNotEmpty())
    }

    private fun play(playback: SpeechPlayback, text: String, speed: Float): Pair<String?, Long> {
        val done = CountDownLatch(1); var error: String? = null
        val began = SystemClock.elapsedRealtime()
        instrumentation.runOnMainSync { playback.play(text, BROOKLYN_VOICE, speed) { error = it; done.countDown() } }
        assertTrue(done.await(40, TimeUnit.SECONDS))
        return error to SystemClock.elapsedRealtime() - began
    }

    @Test fun thePlayerFinishesAtEverySpeed() {
        ActivityScenario.launch(androidx.activity.ComponentActivity::class.java).use {
            val stack = PrivateSpeechStack(instrumentation.targetContext)
            var voices = emptyList<SpeechVoice>()
            instrumentation.runOnMainSync { stack.playback.initialize { voices = it } }
            repeat(50) { if (voices.isEmpty()) Thread.sleep(100) }
            assertEquals(listOf(BROOKLYN_VOICE), voices.map { it.id }.filter { it.startsWith("neural/") })
            try {
                val text = "The meeting moved to Thursday, so everyone has more time to prepare. Bring the plan with you."
                val times = listOf(1f, .75f, 1.25f, 1.5f).associateWith { speed ->
                    val (error, time) = play(stack.playback, text, speed)
                    assertNull("speed $speed", error); time
                }
                instrumentation.sendStatus(0, android.os.Bundle().apply { putString("brooklyn_ms", times.toString()) })
                assertTrue(times.toString(), times.getValue(1.5f) < times.getValue(1f) && times.getValue(1f) < times.getValue(.75f))
            } finally { instrumentation.runOnMainSync { stack.playback.close(); stack.capture.close() } }
        }
    }
}
