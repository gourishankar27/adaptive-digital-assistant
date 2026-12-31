package dev.ada.assistant.audio

import dev.ada.assistant.data.safeSpeechText
import dev.ada.assistant.ui.SpeechPlayback
import dev.ada.assistant.ui.SpeechVoice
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
    @Test fun formattingIsNotReadAloudAndListLinesStaySeparate() {
        assertEquals("Next steps. Buy milk. Call mom, please. Then rest.",
            safeSpeechText("## Next steps\n\n- **Buy** milk\n* Call *mom*, please\n\nThen rest."))
        assertEquals("Day, Task. Monday, Gym.", safeSpeechText("| Day | Task |\n| --- | :--: |\n| Monday | Gym |\n\n").removeSuffix(".") + ".")
        assertEquals("1. Open it. 2. Save it", safeSpeechText("1. Open it\r\n2. Save it"))
        assertEquals("2 * 3 * 4 and snake_case stay, -5 too", safeSpeechText("2 * 3 * 4 and snake_case stay, -5 too"))
    }
    @Test fun aVoiceThatMakesWholePiecesStillStopsWhenAsked() {
        val made = mutableListOf<String>()
        val voice = object : LocalVoiceSynthesizer {
            override val sampleRate = 24_000
            override fun generate(text: String, voice: Int, speed: Float, cancelled: () -> Boolean) = FloatArray(1).also { made += text }
            override fun close() = Unit
        }
        val text = "word ".repeat(200)
        voice.speak(text, 1, 1f, { false }) { true }
        assertEquals(text, made.joinToString("")); made.clear()
        voice.speak(text, 1, 1f, { false }) { false }
        assertEquals(1, made.size); made.clear()
        voice.speak(text, 1, 1f, { true }) { true }
        assertEquals(0, made.size)
    }
    @Test fun adaCanSpeakBeforeAndroidListsItsOwnVoices() {
        class Voices(val answer: List<SpeechVoice>?) : SpeechPlayback {
            var ready: ((List<SpeechVoice>) -> Unit)? = null
            override fun initialize(ready: (List<SpeechVoice>) -> Unit) { this.ready = ready; answer?.let(ready) }
            override fun play(text: String, voice: String, speed: Float, finished: (String?) -> Unit) = Unit
            override fun stop() = Unit
            override fun close() = Unit
        }
        val slow = Voices(null); val seen = mutableListOf<List<String>>()
        SelectablePlayback(slow, Voices(listOf(SpeechVoice(BROOKLYN_VOICE, "Brooklyn", "en-US"))))
            .initialize { list -> seen += list.map { it.id } }
        assertEquals(listOf(listOf(BROOKLYN_VOICE)), seen)
        slow.ready!!(listOf(SpeechVoice("a", "Android", "en-US")))
        assertEquals(listOf("platform/a", BROOKLYN_VOICE), seen.last())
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
