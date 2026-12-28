package dev.ada.assistant.data

import java.util.UUID
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class OfflineEssentialsTest {
    private val owner=SessionIdentity("http://localhost:8000/",UUID.randomUUID())
    private val target=OfflineTarget(owner,2,UUID.randomUUID(),UUID.randomUUID(),UUID.randomUUID())
    private val draft=target.newDraft("How does rain form?",1000)
    @Test fun guardBoundariesAndProhibitedContent(){
        assertTrue(draft.fresh(target,1000))
        assertFalse(draft.fresh(target,999))
        assertFalse(draft.fresh(target,1000+86_400_000))
        for(identity in listOf(target.copy(epoch=3),target.copy(device=UUID.randomUUID()),
            target.copy(conversation=UUID.randomUUID()),target.copy(scope=UUID.randomUUID()),
            target.copy(identity=owner.copy(owner=UUID.randomUUID())))) assertFalse(draft.fresh(identity,2000))
        listOf("","   ","i".repeat(4001),"yes","confirm the purchase","send it now","open the file","my email","a@b.example","schedule a meeting","approve","Calendar").forEach{
            assertFalse(offlineTextAllowed(it))
        }
        assertFalse(draft.toString().contains(draft.text))
        val changed=draft.edit("Why does it snow?")
        assertEquals(draft.expiresAt,changed.expiresAt)
        assertNotEquals(draft.request,changed.request)
        assertFalse(changed.pending().body.use_memory)
        assertEquals(changed.request,changed.pending().body.request_id)
    }

    @Test fun explicitClockHandoffAndForegroundOnlyCountdown(){
        assertNull(timerSeconds("0"));assertNull(timerSeconds("1441"));assertNull(timerSeconds("-15"))
        assertNull(timerSeconds("nan"));assertEquals(120,timerSeconds("2"))
        val local=ForegroundTimer(100,120)
        assertEquals(120,local.remaining(101))
        assertEquals(1,local.remaining(120099))
        assertEquals(0,local.remaining(120100))
        assertEquals(0,local.remaining(1))
        assertFalse(clockRequest(0,false,false))
        assertFalse(clockRequest(60,false,true))
        assertFalse(clockRequest(60,true,false))
        assertTrue(clockRequest(60,true,true))
    }

    @Test fun lookupOnlyForExactTargetAndNeverBlindRetry()=runTest{
        val rid=draft.request
        val answer=RequestDto(rid,target.conversation,"completed","Synthetic answer",attempt=1,provider="fixture",model="fixture")
        assertEquals(DispatchChoice.Recover,dispatchChoice(draft,ApiResult.Success(answer)))
        assertEquals(DispatchChoice.Block,dispatchChoice(draft,ApiResult.Success(answer.copy(conversation_id=UUID.randomUUID()))))
        assertEquals(DispatchChoice.Block,dispatchChoice(draft,ApiResult.Success(answer.copy(input_trust=UNREVIEWED))))
        assertEquals(DispatchChoice.Block,dispatchChoice(draft,ApiResult.Failure(ApiFailure.Timeout)))
        assertEquals(DispatchChoice.Send,dispatchChoice(draft,ApiResult.Failure(ApiFailure.NotFound)))
    }
}
