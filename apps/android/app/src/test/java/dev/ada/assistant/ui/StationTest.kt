package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import org.junit.Assert.*
import org.junit.Test
import java.util.UUID

class StationTest {
    @Test fun oneRequestOneSessionAndExpiry(){
        val scope=UUID.randomUUID()
        val g=StationGrant(scope,0,UUID.randomUUID(),listOf("summary"),false,8000,true)
        assertNull(g.input("search","notes",1000))
        assertNull(g.input("summary","notes.txt",8000))
        val req=g.input("summary","notes.txt",1000)!!
        val result=StationResult(req.operation_id,scope,"completed",4000,listOf("untrusted"))
        assertTrue(result.valid(req,g,1200))
        assertFalse(result.valid(req,g,4000))
        assertFalse(result.copy(operation_id=UUID.randomUUID()).valid(req,g,1200))
        assertFalse(result.copy(lines=listOf("x".repeat(5000))).valid(req,g,1200))
        assertFalse(result.copy(scope_id=UUID.randomUUID()).valid(req,g,1200))
    }
}