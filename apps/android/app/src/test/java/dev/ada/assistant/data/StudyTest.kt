package dev.ada.assistant.data
import org.junit.Assert.*
import org.junit.Test
class StudyTest{
    @Test fun deliberateBreakOnly(){
        assertTrue(studyBreak("I have five minutes free to study."))
        assertFalse(studyBreak("Example: I have five minutes free to study."))
        assertFalse(studyBreak("I have five minutes free to study. Not today."))
    }
    @Test fun neverAcceptSwappedQuote(){
        val v=java.util.UUID.randomUUID()
        val pin=DatedLine(v,2,6,"a".repeat(64),"Test","2026-01-01T12:00:00+00:00","UTC",v,"typed_owner")
        assertTrue(pin.equivalent(pin))
        assertFalse(pin.equivalent(pin.copy(quote="Fake")))
        assertFalse(pin.equivalent(pin.copy(date="2026-02-01T12:00:00+00:00")))
        assertFalse(pin.equivalent(pin.copy(origin="model_generated")))
    }
    @Test fun codepointRange(){
        assertEquals("12",studySpan("🙂 12",2,4))
        assertNull(studySpan("🙂 12",2,5))
        assertNull(studySpan("🙂 12",-1,1))
    }
}