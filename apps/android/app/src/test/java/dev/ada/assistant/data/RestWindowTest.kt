package dev.ada.assistant.data

import org.junit.Assert.*
import org.junit.Test

class RestWindowTest {
    private val fresh=RestGate(true,true,true,true,true,true)
    private fun second(n:Int)=RestBatch(n*1000L,true,true,true,listOf(980+n%2*40))
    @Test fun permissionPathQualityAndDisconnection(){
        for(bad in listOf(fresh.copy(initiated=false),fresh.copy(paired=false),fresh.copy(connected=false),
            fresh.copy(local=false),fresh.copy(permission=false),fresh.copy(authenticated=false))){
            val w=RestWindow()
            assertTrue(w.append(fresh,second(0)))
            assertFalse(w.append(bad,second(1)))
            assertFalse(w.append(fresh,second(1)))
            assertNull(w.review(fresh,true,1))
        }
        for(b in listOf(second(1).copy(resting=false),second(1).copy(worn=false),second(1).copy(valid=false),
            second(1).copy(intervals=listOf(5)),second(9))){
            val w=RestWindow()
            assertTrue(w.append(fresh,second(0)))
            assertFalse(w.append(fresh,b))
        }
    }
    @Test fun selectedOnly(){
        val w=RestWindow()
        repeat(60){assertTrue(w.append(fresh,second(it)))}
        assertNull(w.review(fresh,false,null))
        val other=RestWindow()
        repeat(60){other.append(fresh,second(it))}
        val value=other.review(fresh,true,2)!!
        assertEquals(40,value.variationMs)
        assertTrue(value.uncertain)
        assertNull(other.review(fresh,true,2))
    }
}