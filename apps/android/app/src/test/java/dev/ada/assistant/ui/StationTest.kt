package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import org.junit.Assert.*
import org.junit.Test
import java.util.UUID

class StationTest {
    @Test fun onlyReviewedProjectSample(){
        val g=StationGrant(UUID.randomUUID(),0,UUID.randomUUID(),listOf("project"),false,9000,true)
        assertNull(g.input("project_public","",1000))
        assertNull(g.input("project","file.txt",1000))
        val b=g.input("project","",1000)!!
        val a=SourceAccess(PRIVATE_HISTORY,"projects",g.scope_id,0,1,1,true,"")
        val r=StationResult(b.operation_id,g.scope_id,"completed",8000,
            listOf("Demo","2026-06-09 UTC / 7 days / Local / 2 commits / 0 pulls / 0 pushes / partial"),true)
        val n=r.projectSample(b,g,a,1200)!!
        assertEquals(n.record_id,r.projectSample(b,g,a,1200)?.record_id)
        assertNull(r.projectSample(b,g,a.copy(enabled=false),1200))
        assertNull(r.copy(lines=listOf("Demo","Run script")).projectSample(b,g,a,1200))
        assertNull(r.projectSample(b,g,a,8000))
    }
    @Test fun previewIsBoundAndTapOnly(){
        val g=StationGrant(UUID.randomUUID(),0,UUID.randomUUID(),listOf("workspace"),true,9000,true)
        val req=g.input("workspace","",1000)!!
        val card=StationPreview(req.operation_id,UUID.randomUUID(),"workspace","Selected folder","a".repeat(64),"Open editor",5000)
        assertTrue(card.matches(req,1200))
        assertFalse(card.matches(req,5000))
        assertFalse(card.matches(req.copy(action="view"),1200))
        assertFalse(card.matches(req.copy(operation_id=UUID.randomUUID()),1200))
        assertEquals("tap",card.decision(req,true).method)
    }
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