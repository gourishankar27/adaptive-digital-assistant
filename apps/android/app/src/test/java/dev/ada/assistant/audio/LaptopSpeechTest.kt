package dev.ada.assistant.audio
import dev.ada.assistant.data.*
import kotlinx.serialization.json.*
import org.junit.Assert.*
import org.junit.Test
import java.util.UUID

class LaptopSpeechTest {
    private val vectors=adaJson.parseToJsonElement(javaClass.getResource("/laptop-audio-v1.json")!!.readText()).jsonObject
    @Test fun networkAndInterruptedBuffers() {
        assertTrue(tailAddress(byteArrayOf(100,64,0,0)))
        assertFalse(tailAddress(byteArrayOf(100,63,0,0)))
        assertFalse(tailAddress(byteArrayOf(127,0,0,1)))
        assertTrue(speechOrigin("https://host.fixture."+"ts.net/"))
        val batches=SpeechFrames()
        val data=ByteArray(8000){7}
        repeat(4){batches.offer(data.copyOf())}
        val over=data.copyOf()
        assertThrows(IllegalStateException::class.java){batches.offer(over)}
        assertTrue(over.all{it.toInt()==0})
        val copy=data.copyOf()
        val next=SpeechFrames()
        next.offer(copy)
        next.cancel()
        assertTrue(copy.all{it.toInt()==0})
    }
    @Test fun wireAndBinding() {
        val key=adaJson.decodeFromJsonElement<SpeechKey>(vectors.getValue("cancel"))
        assertEquals(vectors["start"],adaJson.encodeToJsonElement(key.start()))
        assertEquals(vectors["chunk"],adaJson.encodeToJsonElement(key.chunk(0,ByteArray(32){it.toByte()})))
        assertEquals(vectors["finish"],adaJson.encodeToJsonElement(key.finish(1)))
        val result=adaJson.decodeFromJsonElement<LaptopInterpretation>(vectors.getValue("result"))
        assertTrue(result.valid(key,1))
        assertFalse(result.copy(review="approve").valid(key,1))
        assertFalse(result.copy(epoch=5).valid(key,1))
        assertFalse(result.copy(stream_id=UUID.randomUUID()).valid(key,1))
        assertFalse(result.valid(key,2))
        val ack=adaJson.decodeFromJsonElement<SpeechAck>(vectors.getValue("ack"))
        assertTrue(ack.valid(key,1))
        assertFalse(ack.valid(key,0))
        assertFalse(ack.copy(device_id=UUID.randomUUID()).valid(key,1))
        assertFalse(result.toString().contains(result.text))
    }
    @Test fun silenceOrLossCannotSubmit() {
        val key=SpeechKey(device_id=UUID.randomUUID(),stream_id=UUID.randomUUID(),epoch=1)
        for (bad in listOf(0,1,31,33,8001)) assertThrows(IllegalArgumentException::class.java){key.chunk(0,ByteArray(bad))}
        assertThrows(IllegalArgumentException::class.java){key.chunk(1200,ByteArray(8000))}
        assertFalse(speechOrigin("http://localhost/"))
        assertFalse(speechOrigin("https://example.com/"))
        assertFalse(speechOrigin("https://example."+"ts.net.evil.invalid/"))
    }
}