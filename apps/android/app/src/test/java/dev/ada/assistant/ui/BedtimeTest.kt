package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.test.*
import kotlinx.coroutines.ExperimentalCoroutinesApi
import org.junit.Assert.*
import org.junit.Test

private fun unexpectedBedtime():AdaApi = java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader,arrayOf(AdaApi::class.java)){_,_,_->error("Unexpected call")} as AdaApi
@OptIn(ExperimentalCoroutinesApi::class)
class BedtimeTest {
    @Test fun noStartOnOpenOrAfterStopAndNoForeignResult()=runTest{
        val id=UUID.randomUUID()
        val seen=mutableListOf<BedtimeInput>()
        var foreign=true
        val server=object:AdaApi by unexpectedBedtime(){
            override suspend fun bedtime(c:ConnectionCredential,id:UUID,body:BedtimeInput):ApiResult<BedtimeReply>{
                seen.add(body)
                return ApiResult.Success(BedtimeReply(if(foreign)UUID.randomUUID() else id,body.day,"Here.",null,emptyList(),null,"Good night."))
            }
        }
        val c=ConnectionCredential.parse("https://bedtime.example/","fixture",false)!!
        c.dataEpoch=0
        val ctrl=BedtimeController(server,this){fail()}
        ctrl.bind(c,true)
        ctrl.open(id);runCurrent()
        assertTrue(seen.isEmpty())
        ctrl.start("Fixture report","reflect",null,false,false);runCurrent()
        assertNull(ctrl.state.value.reply)
        foreign=false
        ctrl.open(id)
        ctrl.start("Fixture report","listen",null,false,true);runCurrent()
        assertFalse(seen.last().wind_down)
        assertEquals(id,ctrl.state.value.reply?.scope_id)
        assertFalse(ctrl.state.value.toString().contains("Fixture report"))
        ctrl.clear()
        assertNull(ctrl.state.value.reply)
        ctrl.start("retry","reflect",null,false,false);runCurrent()
        assertEquals(2,seen.size)
    }
}
