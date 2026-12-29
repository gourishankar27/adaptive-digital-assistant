package dev.ada.assistant.data
import org.junit.Assert.*
import org.junit.Test
class StudyTest{
    @Test fun deliberateBreakOnly(){
        assertTrue(studyBreak("I have five minutes free to study."))
        assertFalse(studyBreak("Example: I have five minutes free to study."))
        assertFalse(studyBreak("I have five minutes free to study. Not today."))
    }
    @Test fun codepointRange(){
        assertEquals("12",studySpan("🙂 12",2,4))
        assertNull(studySpan("🙂 12",2,5))
        assertNull(studySpan("🙂 12",-1,1))
    }
}