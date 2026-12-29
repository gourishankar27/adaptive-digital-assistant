package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.test.*
import kotlinx.coroutines.ExperimentalCoroutinesApi
import org.junit.Assert.*
import org.junit.Test

private fun noConnectedCalls():AdaApi=java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader,arrayOf(AdaApi::class.java)){_,_,_->error("Unexpected call")} as AdaApi
@OptIn(ExperimentalCoroutinesApi::class)
class ConnectedTest {
    @Test fun stopMismatchAndNoVoiceWhenDisabled()=runTest{
        val scope=UUID.randomUUID()
        val account=UUID.randomUUID()
        val a=ConnectedGrant(CONNECTED,scope,"calendar",0,0,1,true,"",account,7,false,System.currentTimeMillis()+200000,"Demo")
        var calls=0
        var wrong=true
        val api=object:AdaApi by noConnectedCalls(){
            override suspend fun accounts(c:ConnectionCredential,id:UUID)=ApiResult.Success(listOf(ConnectedAccount(account,"calendar","Demo")))
            override suspend fun calendarGrant(c:ConnectionCredential,id:UUID,b:ConnectedChoice?)=ApiResult.Success(a)
            override suspend fun calendarRead(c:ConnectionCredential,id:UUID,b:CalendarRead):ApiResult<PrivateCard>{
                calls++
                val now=System.currentTimeMillis()
                return ApiResult.Success(PrivateCard(id,b.operation_id,if(wrong)UUID.randomUUID() else account,"read","Demo",b.timezone,now,now+110000,listOf("Sensitive")))
            }
        }
        val ctrl=ConnectedController(api,this){fail()}
        val c=ConnectionCredential.parse("https://cards.example/","fixture",false)!!
        c.dataEpoch=0
        ctrl.bind(c,true)
        ctrl.open(scope);runCurrent()
        ctrl.readDay("2026-07-01","UTC",1,"",true);runCurrent()
        assertEquals(0,calls)
        ctrl.readDay("2026-07-01","UTC",1,"",false);runCurrent()
        assertNull(ctrl.state.value.card)
        wrong=false
        ctrl.open(scope);runCurrent()
        ctrl.readDay("2026-07-01","UTC",1,"",false);runCurrent()
        assertEquals(2,calls)
        assertFalse(ctrl.state.value.card.toString().contains("Sensitive"))
        ctrl.clear()
        assertNull(ctrl.state.value.card)
    }
    @Test fun onlyKnownSpokenWindows(){
        assertEquals(1,parseSpokenDate("What do I have tomorrow?"))
        assertEquals(0,parseSpokenDate("today"))
        assertNull(parseSpokenDate("today and open my inbox"))
        assertNull(parseSpokenDate("this summer"))
    }
}
