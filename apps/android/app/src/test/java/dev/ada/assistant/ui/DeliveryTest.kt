package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Test
import java.util.UUID

class DeliveryTest {
    private val scope=UUID.randomUUID()
    private val mode=ModeChoice(scope,"home","home","manual",1,4,true,false,true,true,"UTC",0,10,null,true,13000)
    private val lease=DispatchResult("claimed",UUID.randomUUID(),UUID.randomUUID(),5000)
    @Test fun callLockDozeRevocationExpiredOrStolen()=runBlocking {
        var now=100L
        var stage=0
        var checks=0
        suspend fun attempt(limit:Int,result:DispatchResult=lease.copy(state="authorized"),late:Boolean=false):Boolean {
            checks=0
            return tryDelivery(mode,"speech",{++checks<=limit},{now},{stage++;lease},{
                stage++
                assertEquals(lease.item_id,it.item_id)
                if(late)now+=7000
                result
            })!=null
        }
        assertFalse(attempt(0))
        assertEquals(0,stage)
        assertFalse(attempt(1))
        assertEquals(1,stage)
        assertFalse(attempt(2))
        assertFalse(attempt(9,lease.copy(state="authorized",lease_id=UUID.randomUUID())))
        assertFalse(attempt(9,lease.copy(state="authorized",expires_at=99)))
        assertTrue(attempt(9))
        assertFalse(attempt(9,late=true))
    }

    @Test fun genericPayloadOnlyAndNoTransportFallback()=runBlocking {
        assertEquals("Open ADA when convenient.",NOTICE_TEXT)
        assertEquals("Is now a good time?",NEUTRAL)
        assertNull(tryDelivery(mode.copy(notices=false),"notice",{true},{100},{error("no claim")},{error("no delivery")}))
        assertNull(tryDelivery(mode.copy(speech_allowed=false),"speech",{true},{100},{error("no claim")},{error("no delivery")}))
        assertNull(tryDelivery(mode,"notice",{true},{100},{lease.copy(state="held")},{error("no delivery")}))
        assertEquals(3600L,tryDelivery(mode,"notice",{true},{100},{lease},{lease.copy(state="authorized",expires_at=3700)}))
    }
}
