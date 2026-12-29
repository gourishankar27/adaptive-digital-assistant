package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import org.junit.Assert.*
import org.junit.Test

class CalendarChangeTest {
    @Test fun onlySameChangeOnUnlockedScreen(){
        val scope=UUID.randomUUID()
        val draft=CalendarEdit(UUID.randomUUID(),0,1,UUID.randomUUID(),"Private","2026-09-01T10:00","UTC",30,"move","2026-09-01T11:00")
        val v=CalendarReview(UUID.randomUUID(),draft.operation_id,scope,draft.account_id,"Fixture",draft.title,draft.start_local,
            "2026-09-01T10:30","UTC","Move on primary",60001,"move",draft.new_start_local,"2026-09-01T11:30")
        assertTrue(v.matches(draft,scope,1))
        assertFalse(v.matches(draft.copy(action="other"),scope,1))
        assertFalse(v.matches(draft.copy(title="Changed"),scope,1))
        assertFalse(v.matches(draft.copy(minutes=60),scope,1))
        assertFalse(v.matches(draft.copy(new_start_local="2026-09-01T10:01"),scope,1))
        assertNull(v.tap(false,1))
        assertNull(v.tap(true,60001))
        assertEquals("tap",v.tap(true,2)?.method)
        assertFalse(v.toString().contains("Private"))
        val deletion=draft.copy(action="delete",new_start_local=null)
        assertFalse(v.matches(deletion,scope,2))
        val review=v.copy(action="delete",new_start_local=null,new_end_local=null)
        assertTrue(review.matches(deletion,scope,2))
        assertFalse(review.matches(draft,scope,2))
        assertFalse(review.copy(new_start_local="2026-09-01T12:00").matches(deletion,scope,2))
    }
}
