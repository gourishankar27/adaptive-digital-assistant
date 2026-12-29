package dev.ada.assistant.data

import org.junit.Assert.*
import org.junit.Test

class MusicChoiceTest {
    @Test fun onlyChosenLocalTitle(){
        val c=MusicChoice()
        assertNull(c.select("guess",null,emptyList()))
        val first=c.select("calm",null,emptyList())!!
        assertEquals("demo0",first.track.id)
        assertEquals("First sample",first.query)
        assertFalse(first.query.contains("calm"))
        c.reject(first)
        val second=c.select("calm",null,emptyList())!!
        assertEquals("demo1",second.track.id)
        c.reject(second)
        assertNull(c.select("calm",null,emptyList()))
        assertNull(localSearch("Open this playlist"))
        assertNull(localSearch("First sample and second sample"))
        assertEquals("demo0",localSearch("First sample")?.id)
    }
    @Test fun personalChoiceOnlyFromPermittedCatalog(){
        val c=MusicChoice()
        assertEquals("demo1",c.select("focus","demo1",emptyList())?.track?.id)
        assertEquals("demo0",c.select("focus","unknown",listOf("demo0","other"))?.track?.id)
        assertFalse(c.select("focus",null,listOf("demo0"))!!.toString().contains("focus"))
    }
}