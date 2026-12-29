package dev.ada.assistant.audio

import org.junit.Assert.*
import org.junit.Test
import kotlin.math.*

class PersonalTest {
    private fun sample(hz:Double)=ByteArray(64000).also { buf->
        for(i in 0 until 32000){
            val t=2*PI*i/16000
            val v=(9000*sin(hz*t)+2500*sin(2*hz*t)).toInt()
            buf[2*i]=v.toByte();buf[2*i+1]=(v shr 8).toByte()
        }
    }
    @Test fun rejectSilenceShortAndClipped(){
        assertNull(voiceBands(ByteArray(64000)))
        assertNull(voiceBands(sample(180.0).copyOf(4000)))
        assertNull(voiceBands(ByteArray(64000){127}))
    }
    @Test fun nearReplayRemainsAThreat(){
        val original=voiceBands(sample(180.0))!!
        val replay=voiceBands(sample(180.0).also {for(i in it.indices step 2) it[i]=(it[i]+3).toByte()})!!
        assertEquals(16,original.size)
        assertTrue(original.sum() in 990..1010)
        assertTrue(original.zip(replay).sumOf{abs(it.first-it.second)}<80)
        assertTrue(original.zip(voiceBands(sample(330.0))!!).sumOf {abs(it.first-it.second)}>180)
    }
}