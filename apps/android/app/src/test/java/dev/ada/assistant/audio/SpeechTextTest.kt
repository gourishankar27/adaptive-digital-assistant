package dev.ada.assistant.audio

import dev.ada.assistant.data.safeSpeechText
import org.junit.Assert.*
import org.junit.Test

class SpeechTextTest {
    @Test fun boundedPlaybackDoesNotSplitUnicodeOrReadReasoningAndDebugBlocks() {
        assertEquals("Answer", safeSpeechText("Answer <think>hidden reasoning"))
        assertEquals("A label", safeSpeechText("A [label](https://secret.test) [D12] ```debug```"))
        val text = "x".repeat(3999) + "🫖" + "y".repeat(8000)
        val chunks = speechChunks(safeSpeechText(text), 4000)
        assertEquals(4, chunks.size); assertEquals(safeSpeechText(text), chunks.joinToString(""))
        assertTrue(chunks.all { it.length <= 4000 && it.lastOrNull()?.isHighSurrogate() != true && it.firstOrNull()?.isLowSurrogate() != true })
    }
    @Test fun noPieceIsTooLongForTheLocalVoiceAndNoneIsLost() {
        val edge = "a".repeat(240) + " " + "b".repeat(100)
        val words = List(300) { "word".repeat(1 + it % 3) }.joinToString(" ")
        for (text in listOf(edge, "a".repeat(200) + " " + "c".repeat(39) + " tail " + words, words, "x".repeat(1000), "😀".repeat(400))) {
            val pieces = mutableListOf<String>(); var at = 0
            while (at < text.length) { val end = spokenPieceEnd(text, at); assertTrue(end > at); pieces += text.substring(at, end); at = end }
            assertEquals(text, pieces.joinToString(""))
            assertTrue(pieces.all { it.length <= 240 && !it.last().isHighSurrogate() })
        }
    }
}
