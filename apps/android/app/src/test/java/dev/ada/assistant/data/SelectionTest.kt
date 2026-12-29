package dev.ada.assistant.data
import org.junit.Assert.*
import org.junit.Test
class SelectionTest{
    @Test fun expiresAndRejectsSensitiveInput(){
        for(x in listOf("api_key=demo","a".repeat(4097),"# workspace instructions","a\u0000b"))assertNull(selectedCode(x,1000))
        val s=selectedCode("if (a) b()",1000)!!
        assertTrue(s.valid(1000,true))
        assertFalse(s.valid(999,true))
        assertFalse(s.valid(301000,true))
        assertFalse(s.valid(2000,false))
        assertEquals("",s.prompt(true,0))
        assertTrue(s.prompt(false,0).contains("invariant"))
    }
}