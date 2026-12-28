package dev.ada.assistant.audio

import dev.ada.assistant.data.*
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class LaptopPlaybackTest {
    @Test fun noRepeatedStaleOrGappedAudio() {
        val player=PlaybackCursor(UUID.randomUUID(),3,1L)
        val request=player.next()
        val first=PlaybackFrame(request, "Bella",24000,"AQI=",false,false)
        assertThrows(IllegalArgumentException::class.java){player.consume(first.copy(binding=request.copy(attempt=1)))}
        assertThrows(IllegalArgumentException::class.java){player.consume(first.copy(binding=request.copy(frame=2)))}
        assertThrows(IllegalArgumentException::class.java){player.consume(first.copy(rate=0))}
        assertArrayEquals(byteArrayOf(1,2),player.consume(first))
        assertThrows(IllegalArgumentException::class.java){player.consume(first)}
        val last=first.copy(binding=player.next(),last=true)
        player.consume(last)
        assertEquals(1,player.next().sentence)
        val final=last.copy(binding=player.next(),complete=true)
        player.consume(final)
        assertTrue(player.done)
        assertThrows(IllegalArgumentException::class.java){player.consume(final)}
    }
}