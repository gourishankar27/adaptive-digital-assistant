package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class ModeTest {
    private val scope=UUID.randomUUID()
    private val owner=ModeChoice(scope,"home","home","manual",0,4,true,false,true,false,"UTC",1320,480,null,true,2000)
    @Test fun inboxFollowsScopeAndRevision(){
        val inbox=QuietInbox(scope,0,4,emptyList(),mapOf("goal" to -1L))
        assertTrue(inbox.valid(owner))
        assertFalse(inbox.valid(owner.copy(revision=5)))
        assertFalse(inbox.valid(owner.copy(scope_id=UUID.randomUUID())))
        assertFalse(inbox.copy(holds=mapOf("other" to 1L)).valid(owner))
    }
    @Test fun localSilenceAndNoOptimisticChanges(){
        assertTrue(ModePanel(owner,until=2000).canSpeak(1000))
        assertFalse(ModePanel(owner,until=2000).canSpeak(2000))
        assertFalse(ModePanel(owner,until=2000,pending="public").canSpeak(100))
        assertFalse(ModePanel(owner,until=2000,conflict=true).canSpeak(100))
        assertFalse(ModePanel(owner.copy(effective="work"),until=2000).canSpeak(100))
        assertFalse(ModePanel(owner.copy(paused=true),until=2000).canSpeak(100))
        val choice=owner.change("public")
        assertEquals(4L,choice.expected_revision)
        assertTrue(choice.speech)
        assertFalse(owner.copy(revision=3).valid(scope,owner))
        assertFalse(owner.valid(UUID.randomUUID(),owner))
    }
}
