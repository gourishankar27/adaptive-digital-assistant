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

@OptIn(ExperimentalCoroutinesApi::class)
class MailGrantTest {
    @Test fun isolatedMailAndExplicitVoicePermission()=runTest{
        val id=UUID.randomUUID()
        val key=UUID.randomUUID()
        val grant=ConnectedGrant(CONNECTED,id,"gmail",0,0,1,true,"Private",key,7,false,System.currentTimeMillis()+180000,"Fixture")
        var calls=0
        val api=object:AdaApi by noConnectedCalls(){
            override suspend fun accounts(c:ConnectionCredential,id:UUID)=ApiResult.Success(listOf(ConnectedAccount(key,"gmail","Fixture")))
            override suspend fun mailGrant(c:ConnectionCredential,id:UUID,b:ConnectedChoice?)=ApiResult.Success(grant)
            override suspend fun mailRead(c:ConnectionCredential,id:UUID,b:CalendarRead):ApiResult<PrivateCard>{
                val now=System.currentTimeMillis()
                calls++
                return ApiResult.Success(PrivateCard(id,b.operation_id,key,"partial","Fixture",b.timezone,now,now+91000,listOf("Marker"),true))
            }
        }
        val ctrl=ConnectedController(api,this){fail()}
        val c=ConnectionCredential.parse("https://cards.example/","fixture",false)!!
        c.dataEpoch=0
        ctrl.bind(c,true)
        ctrl.open(id,true);runCurrent()
        ctrl.readDay("2026-07-01","UTC",1,"",false)
        ctrl.readDay("2026-07-01","UTC",1,"topic",true)
        runCurrent()
        assertEquals(0,calls)
        ctrl.readDay("2026-07-01","UTC",1,"topic",false)
        runCurrent()
        assertEquals(1,calls)
        assertTrue(ctrl.state.value.card?.partial==true)
        assertFalse(ctrl.state.value.toString().contains("Marker"))
        ctrl.clear()
        assertNull(ctrl.state.value.card)
    }
}
