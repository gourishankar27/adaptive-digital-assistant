package dev.ada.assistant.data

import java.util.UUID
import org.junit.Test
import org.junit.Assert.*

class LifeTest {
    @Test fun cardMustMatchSelection(){
        val id=UUID.randomUUID()
        val q=MeetingRequest("Test",id)
        val item=HistoryObservation(id,"people",1,"Test","private",true,1)
        val card=MeetingCard(profile=item,notes_enabled=false)
        assertTrue(card.matches(q))
        assertFalse(card.matches(q.copy(person_id=null)))
        assertFalse(card.copy(profile=item.copy(record_id=UUID.randomUUID())).matches(q))
        assertFalse(card.copy(commitments=listOf(item)).matches(q))
        assertFalse(card.toString().contains("private"))
    }
}