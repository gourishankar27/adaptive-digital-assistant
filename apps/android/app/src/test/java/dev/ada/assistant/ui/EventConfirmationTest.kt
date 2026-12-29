package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class EventConfirmationTest {
    private val now=System.currentTimeMillis()
    private val op=UUID.randomUUID()
    private val scope=UUID.randomUUID()
    private val account=UUID.randomUUID()
    private val draft=EventDraft(op,0,1,account,"Example","2027-02-01T15:00","UTC",30)
    private val preview=EventPreview(UUID.randomUUID(),op,scope,account,"Fixture","Example",
        "2027-02-01T15:00","2027-02-01T15:30","UTC","One",now+50000)
    @Test fun noFreeFormApproval(){
        assertEquals("spoken",preview.spoken(" Yes.",true,true,now)?.method)
        assertNull(preview.spoken("yes and send",true,true,now))
        assertNull(preview.spoken("yes?",true,true,now))
        assertNull(preview.spoken("yes",false,true,now))
        assertNull(preview.spoken("yes",true,false,now))
        assertNull(preview.spoken("yes",true,true,now+60000))
    }
    @Test fun exactFieldsAndExpiry(){
        assertTrue(preview.matches(draft,scope,now))
        assertFalse(preview.matches(draft.copy(title="Another"),scope,now))
        assertFalse(preview.matches(draft.copy(minutes=45),scope,now))
        assertFalse(preview.matches(draft.copy(account_id=UUID.randomUUID()),scope,now))
        assertFalse(preview.matches(draft,scope,now+60000))
        assertFalse(preview.toString().contains("Example"))
        assertNull(preview.tap(false,now))
        assertEquals(op,preview.tap(true,now)?.operation_id)
    }
}
