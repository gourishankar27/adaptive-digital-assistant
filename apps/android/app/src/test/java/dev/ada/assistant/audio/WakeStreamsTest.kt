package dev.ada.assistant.audio

import org.junit.Assert.*
import org.junit.Test

class WakeStreamsTest {
    @Test fun everydayUsesOneStreamWithoutPadding() {
        val sizes = mutableListOf<Int>()
        var opened = 0
        var closed = 0
        WakeStreams(false, { ++opened }, { _, samples -> sizes += samples.size; "HELLO_ADA" }, { closed++ }).use {
            assertTrue(it.accept(FloatArray(320)))
        }
        assertEquals(listOf(320), sizes)
        assertEquals(1, opened)
        assertEquals(1, closed)
    }

    @Test fun staggeredStreamReceivesSilenceAndBothSeeEveryFrameExactlyOnce() {
        var opened = 0
        val frames = mutableListOf<Pair<Int, Int>>()
        val closed = mutableListOf<Int>()
        val audio = floatArrayOf(0.5f)
        WakeStreams(true, { ++opened }, { stream, samples ->
            frames.add(stream to samples.size)
            if (samples.size == 2560) assertTrue(samples.all { it == 0f })
            else assertSame(audio, samples)
            if (stream == 1) "HELLO_ADA" else ""
        }, { closed.add(it) }).use {
            assertTrue(it.accept(audio))
            assertEquals(listOf(2 to 2560, 1 to 1, 2 to 1), frames)
        }
        assertEquals(listOf(2, 1), closed)
    }

    @Test fun secondStreamCanWakeAloneAndEchoesCountOnce() {
        var opened = 0
        var target = 2
        WakeStreams(true, { ++opened }, { stream, block ->
            if (block.size == 320 && stream == target) JOINED_WAKE_TAG else ""
        }, {}).use { detector ->
            val frame = FloatArray(320)
            assertTrue(detector.accept(frame))
            target = 1
            assertFalse(detector.accept(frame))
            target = 0
            repeat(50) { assertFalse(detector.accept(frame)) }
            target = 1
            assertTrue(detector.accept(frame))
        }
    }

    @Test fun standardMatchesInTheOffsetStreamAreIgnored() {
        var opened = 0
        WakeStreams(true, { ++opened }, { stream, _ -> if (stream == 2) "HELLO_ADA" else "" }, {}).use {
            assertFalse(it.accept(FloatArray(320)))
        }
    }

    @Test fun partialSetupCleansUpBothStreams() {
        for (failAtOpen in listOf(true, false)) {
            var opened = 0
            val closed = mutableListOf<Int>()
            assertThrows(IllegalStateException::class.java) {
                WakeStreams(true, {
                    if (++opened == 2 && failAtOpen) error("open")
                    opened
                }, { _, _ -> error("seed") }, { closed.add(it) })
            }
            assertEquals(if (failAtOpen) listOf(1) else listOf(2, 1), closed)
        }
    }
}
