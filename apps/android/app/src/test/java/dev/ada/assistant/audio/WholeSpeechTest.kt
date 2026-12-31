package dev.ada.assistant.audio

import dev.ada.assistant.data.*
import java.io.File
import java.nio.file.Files
import java.security.MessageDigest
import kotlin.math.sin
import org.junit.Assert.*
import org.junit.Test

class WholeSpeechTest {
    private val rate = 16_000
    private var at = 0
    private fun tone(ms: Int, level: Float) = FloatArray(rate * ms / 1000) { (level * sin(2 * Math.PI * 220 * at++ / rate)).toFloat() }
    /** Speech rises and falls several times a second, unlike a steady hum. */
    private fun speech(ms: Int) = tone(ms, .1f).also { for (i in it.indices) if (i % 4_000 >= 3_200) it[i] *= .005f }
    /** The reader reports how much it was given, so that the tests can see every sample arrive. */
    private fun feed(decoder: WholeSpeechDecoder, sound: FloatArray, commits: MutableList<String> = mutableListOf()): List<String> {
        for (start in sound.indices step 320) {
            decoder.accept(sound.copyOfRange(start, minOf(start + 320, sound.size)))
            while (decoder.ready()) decoder.decode()
            if (decoder.endpoint()) { commits += decoder.text(); decoder.reset() }
        }
        return commits
    }

    @Test fun wordsAppearWhileSpeakingAndTheFirstSampleIsAlwaysRead() {
        val sizes = mutableListOf<Int>()
        val decoder = WholeSpeechDecoder({ sizes += it.size; assertEquals(0.5f, it[0], 0f); "words ${it.size}" }, {})
        val speech = speech(3_000).also { it[0] = .5f }
        feed(decoder, speech)
        assertTrue("read ${sizes.size} times", sizes.size in 4..7)
        assertTrue(decoder.text().isNotEmpty())
        decoder.finish()
        while (decoder.ready()) decoder.decode()
        assertEquals(speech.size, sizes.last())
        assertFalse(decoder.ready())
    }

    @Test fun aShortPauseKeepsTheSentenceTogetherAndALongRecordingLosesNothing() {
        var lastRead = 0
        val decoder = WholeSpeechDecoder({ lastRead = it.size; it.size.toString() }, {})
        assertTrue(feed(decoder, speech(3_000) + tone(2_500, .0003f) + speech(1_000)).isEmpty())
        val long = WholeSpeechDecoder({ lastRead = it.size; it.size.toString() }, {})
        val sound = speech(17_000) + tone(400, .0003f) + speech(30_000)
        val commits = feed(long, sound)
        assertTrue(commits.size >= 2)
        assertTrue("split inside the quiet part", commits[0].toInt() in rate * 17 until rate * 17 + rate * 2 / 5)
        long.finish()
        while (long.ready()) long.decode()
        assertEquals(sound.size, commits.sumOf { it.toInt() } + lastRead)
    }

    @Test fun quietIsMeasuredAgainstTheRoom() {
        val level = SpeechLevel()
        level.add(tone(1_000, .02f)); level.add(tone(600, .2f))
        assertEquals(0L, level.quietMs)
        level.add(tone(1_000, .02f))
        assertTrue(level.quietMs in 900..1_000)
        level.add(tone(20, .5f)) // A click is not speech.
        assertTrue(level.quietMs > 900)
    }

    @Test fun aPauseNeedsQuietButALoudRoomCannotKeepListeningForever() {
        assertEquals("wait", captureDeadline(7_000, 2_000, 200))
        assertEquals("finish", captureDeadline(7_000, 2_000, 5_000))
        assertEquals("finish", captureDeadline(10_000, 2_000, 0))
        assertEquals("wait", captureDeadline(59_500, 59_000, 0, 7_200_000))
        assertEquals("wait", captureDeadline(8_000, null, 200))
        assertEquals("drop", captureDeadline(8_000, null, 5_000))
        assertEquals("drop", captureDeadline(16_000, null, 0))
        assertEquals(spokenKey("I'll go today, but"), spokenKey("I'll go today but."))
        assertNotEquals(spokenKey("go"), spokenKey("go now"))
    }

    @Test fun theModelStaysOpenBrieflyAndClosesOnce() {
        var opened = 0; var closed = 0
        val later = mutableListOf<() -> Unit>()
        val warm = WarmEngine({ opened++; "engine" }, { closed++ }, { later += it })
        warm.take(); warm.give(); warm.take()
        later.removeAt(0)()
        assertEquals(0, closed)
        warm.give(); later.removeAt(0)()
        assertEquals(1 to 1, opened to closed)
        var broken = true
        val retry = WarmEngine({ if (broken) error("not yet") else "engine" }, { closed++ }, { later += it })
        assertTrue(runCatching { retry.take() }.isFailure)
        broken = false
        retry.take(); retry.give(); later.removeAt(0)()
        assertEquals(2, closed)
    }

    @Test fun onlyTheExactPinnedFilesAreAccepted() {
        val root = Files.createTempDirectory("listening").toFile()
        try {
            val bytes = "synthetic model".toByteArray()
            val hash = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
            val model = ListeningModel(root, listOf(ListeningFile("model.onnx", bytes.size.toLong(), hash)))
            assertFalse(model.installed)
            val file = File(root, "model.onnx").apply { writeBytes(bytes) }
            assertTrue(model.installed); model.verify(); model.verify()
            file.writeBytes("altered! model!".toByteArray()); file.setLastModified(1_000_000)
            assertTrue(runCatching { model.verify() }.isFailure)
        } finally { root.deleteRecursively() }
    }

    @Test fun aSpokenTurnNamesTheModelThatHeardIt() {
        val lease = WakeLease(java.util.UUID.randomUUID(), java.util.UUID.randomUUID(), 0)
        val turn = lease.turn(java.util.UUID.randomUUID(), "What is a triangle?", 1_500, PARAKEET)
        val body = dev.ada.assistant.data.ChatInputDto(turn.request_id, turn.content, use_memory = false)
        assertEquals(SPOKEN_PARAKEET, turn.engine_id)
        assertTrue(turn.valid(body))
        assertFalse(turn.copy(engine_id = "sherpa.zipformer.en.v1").valid(body))
    }
}
