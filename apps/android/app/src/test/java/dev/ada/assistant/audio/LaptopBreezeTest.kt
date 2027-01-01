package dev.ada.assistant.audio

import dev.ada.assistant.data.LaptopSound
import dev.ada.assistant.data.LaptopVoiceNotReady
import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import org.junit.Assert.*
import org.junit.Test

class LaptopBreezeTest {
    /** Ten parts of 0.1 seconds for every request, each with the number of the request as its sound. */
    private class Laptop(private val breakAt: Int = -1, private val failure: Exception = IOException("gone"), private val delayMs: Long = 0) {
        val asked = mutableListOf<String>()
        val hungUp = CountDownLatch(1)
        var stuck = false
        fun open(text: String): LaptopSound {
            asked += text; val request = asked.size; var part = 0
            return object : LaptopSound {
                override fun read(): FloatArray? {
                    if (stuck) { hungUp.await(20, TimeUnit.SECONDS); throw IOException("closed") }
                    Thread.sleep(delayMs)
                    if ((request - 1) * 10 + part == breakAt) throw failure
                    return if (part++ < 10) FloatArray(2400) { request.toFloat() } else null
                }
                override fun hangUp() = hungUp.countDown()
                override fun close() {}
            }
        }
    }
    private class Phone : LocalVoiceSynthesizer {
        val said = mutableListOf<String>(); var closed = false
        override val sampleRate = 24_000
        override fun speak(text: String, voice: Int, speed: Float, cancelled: () -> Boolean, heard: SpokenAudio) { said += text }
        override fun generate(text: String, voice: Int, speed: Float, cancelled: () -> Boolean) = error("unused")
        override fun close() { closed = true }
    }
    private val phone = Phone()
    private val reports = mutableListOf<LaptopReport>()
    private val heard = mutableListOf<Float>()
    private var samples = 0
    private var played = 0L
    /** [real] takes as long as a loudspeaker with a buffer of 0.4 seconds. */
    private fun speak(laptop: Laptop, text: String, real: Boolean = false, cancelled: () -> Boolean = { false }) =
        LaptopBreeze(laptop::open, { phone }, 500) { reports += it }.speak(text, 0, 1f, cancelled) { part ->
            played = maxOf(played, System.nanoTime()) + part.size * 1_000_000_000L / 24_000
            if (real) Thread.sleep(maxOf(0, (played - System.nanoTime()) / 1_000_000 - 400))
            samples += part.size; if (heard.lastOrNull() != part[0]) heard += part[0]; true
        }

    @Test fun theLaptopSpeaksEverythingInOrderWithPauses() {
        val laptop = Laptop(); val long = "This sentence is here to fill the first request. ".repeat(12).trim()
        speak(laptop, "$long And one more.\n\nThe end.")
        assertEquals(listOf(long, "And one more.", "The end."), laptop.asked)
        assertEquals(listOf(1f, 0f, 2f, 0f, 3f), heard)
        assertEquals(3 * 24_000 + 24 * 250 + 24 * 600, samples)
        assertEquals(1, reports.size); assertNull(reports[0].problem); assertTrue(phone.said.isEmpty())
    }
    @Test fun thePhoneSaysEverythingWhenTheLaptopCannot() {
        speak(Laptop(0, LaptopVoiceNotReady()), "One. Two.")
        speak(Laptop(0), "Three.")
        val begin = System.nanoTime(); val silent = Laptop().apply { stuck = true }
        speak(silent, "Four.")
        assertTrue(System.nanoTime() - begin < 3_000_000_000); assertTrue(silent.hungUp.await(1, TimeUnit.SECONDS))
        assertEquals(listOf("One. Two.", "Three.", "Four."), phone.said); assertEquals(0, samples); assertTrue(phone.closed)
        assertEquals(listOf(LaptopReport.Problem.NotReady, LaptopReport.Problem.NoSound, LaptopReport.Problem.NoSound), reports.map { it.problem })
    }
    @Test fun thePhoneFinishesFromTheSentenceThatBrokeOff() {
        speak(Laptop(breakAt = 9), "Short. This one broke off in the middle. Last.\n\nNext paragraph.")
        assertEquals(9 * 2400, samples)
        assertEquals(listOf("This one broke off in the middle. Last.\n\nNext paragraph."), phone.said)
        assertEquals(LaptopReport.Problem.Broke, reports.last().problem)
    }
    @Test fun aStopHangsUpAndNothingElseSpeaks() {
        val laptop = Laptop().apply { stuck = true }; val begin = System.nanoTime()
        speak(laptop, "Hello.") { System.nanoTime() - begin > 100_000_000 }
        assertTrue(laptop.hungUp.await(1, TimeUnit.SECONDS)); assertTrue(phone.said.isEmpty()); assertTrue(reports.isEmpty())
    }
    @Test fun aNormalConnectionLeavesNoGaps() {
        speak(Laptop(delayMs = 40), "Hello.\n\nAnd a second request.", real = true)
        assertEquals(48_000 + 24 * 600, samples); assertNull(reports.single().problem)
        assertTrue("${reports.single()}", reports.single().firstSoundMs!! in 100..450)
    }
    @Test fun aSlowConnectionIsHeardInFullAndATooSlowOneIsReplaced() {
        speak(Laptop(delayMs = 130), "Hello.", real = true)
        assertEquals(24_000, samples); assertNull(reports.last().problem); assertTrue(phone.said.isEmpty())
        speak(Laptop(delayMs = 400), "Hello. ".repeat(3), real = true)
        assertEquals(LaptopReport.Problem.Broke, reports.last().problem); assertEquals(1, phone.said.size)
    }
    @Test fun piecesKeepEveryWord() {
        val text = "word ".repeat(300) + "end. Next one!\n\n\nLast"
        val pieces = laptopPieces(text)
        assertEquals(text.split(Regex("\\s+")), pieces.joinToString(" ") { it.text }.split(Regex("\\s+")))
        assertTrue(pieces.all { it.text.length <= 600 }); assertEquals(0, pieces.last().pauseMs)
        assertEquals("One. Two.", unheard("One. Two.", 0.2)); assertEquals("Two.", unheard("One. Two.", 60.0))
    }
}
