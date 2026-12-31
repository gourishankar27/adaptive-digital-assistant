package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import org.junit.Assert.*
import org.junit.Test
import java.util.UUID

class PromiseTest{
    @Test fun onlyCompletedOwnerWords(){
        val area=UUID.randomUUID()
        val e=EventDto(UUID.randomUUID(),"user","I'll call Lee tomorrow.","user_explicit",UUID.randomUUID(),"completed",1000,UUID.randomUUID())
        assertTrue(possiblePromise(e,1100))
        assertFalse(possiblePromise(e.copy(content="I will try to do it"),1100))
        assertFalse(possiblePromise(e.copy(content="I will do it if possible"),1100))
        assertFalse(possiblePromise(e.copy(role="assistant"),1100))
        assertFalse(possiblePromise(e.copy(trust_class=UNREVIEWED),1100))
        assertFalse(possiblePromise(e.copy(request_status="failed"),1100))
        assertFalse(possiblePromise(e,86401000))
        for(text in listOf("Ugh, I need to finish the slides before Monday","I’m going to visit Mom on Sunday")){
            assertFalse(text,possiblePromise(e.copy(content=text),1100))
            assertTrue(text,possiblePromise(e.copy(content=text),1100,wide=true))
        }
        for(text in listOf("Do I have to call Lee?","The weather is nice","I will "+"x".repeat(1000)))
            assertFalse(text,possiblePromise(e.copy(content=text),1100,wide=true))
        assertFalse(possiblePromise(e.copy(trust_class=UNREVIEWED),1100,wide=true))
        val pin=SourcePinDto(e.source_version_id,1,voiceHash(e.content),0,e.content.length)
        val card=PromiseCard(area,e.id,e.request_id,UUID.randomUUID(),"call Lee tomorrow","Lee","tomorrow","Review",pin)
        assertTrue(card.valid(e,area))
        assertFalse(card.valid(e.copy(content="I will go"),area))
        assertFalse(card.valid(e,UUID.randomUUID()))
    }
}
