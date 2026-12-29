package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.test.*
import kotlinx.coroutines.ExperimentalCoroutinesApi
import org.junit.Assert.*
import org.junit.Test

private fun noSensorCalls():AdaApi = java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader,arrayOf(AdaApi::class.java)) { _,_,_ -> error("Unexpected call") } as AdaApi
private const val sourcePackage="org.example.health"
private class SensorServer: AdaApi by noSensorCalls(){
    val posts=mutableListOf<SensorBatch>()
    var foreign=false
    var auto=false
    override suspend fun sensorAccess(c:ConnectionCredential,id:UUID,source:String,body:SensorChoice?)=
        ApiResult.Success(SensorAccess(OBSERVATIONS,source,if(foreign)UUID.randomUUID() else id,0,0,1,true,"",sourcePackage,auto,posts.size,null,null))
    override suspend fun sensorTimeline(c:ConnectionCredential,id:UUID,source:String,body:SensorQuery)=
        ApiResult.Success(SensorTimeline(id,source,emptyList(),0,7,0,0,0,0,true))
    override suspend fun sensorSync(c:ConnectionCredential,id:UUID,source:String,body:SensorBatch): ApiResult<SensorReceipt>{
        posts.add(body)
        return ApiResult.Success(SensorReceipt(id,body.operation_id,body.items.size,0,0,0,posts.size))
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
class ObservationsTest {
    private val record=SensorReading("synthetic",901,start=1,end=900,offset=60,end_offset=60)
    private val page=SensorPage(1,1000,listOf(record,record.copy(external_id="second")),"private-cursor","sleep",sourcePackage)
    @Test fun noCrossOriginReplayOrUncheckedImports()=runTest {
        val id=UUID.randomUUID()
        val server=SensorServer()
        val controller=ObservationController(server,this){fail()}
        controller.bind(ConnectionCredential.parse("https://observations.example/","fixture",false)!!,true)
        server.foreign=true
        controller.open(id,"sleep");runCurrent()
        assertNull(controller.state.value.access)
        server.foreign=false
        controller.open(id,"sleep");runCurrent()
        val a=controller.state.value.access!!
        controller.stage(a,page.copy(origin="another.example")){true};runCurrent()
        assertNull(controller.state.value.page)
        controller.stage(a,page){false};runCurrent()
        assertNull(controller.state.value.page)
        controller.stage(a,page){true};runCurrent()
        controller.review(record,true)
        controller.commit(false){true};runCurrent()
        assertTrue(server.posts.isEmpty())
        controller.review(page.rows.last(),true)
        controller.commit(false){false};runCurrent()
        assertTrue(server.posts.isEmpty())
        controller.stage(a,page){true}
        page.rows.forEach{controller.review(it,true)}
        controller.commit(false){true};controller.commit(false){true};runCurrent()
        assertEquals(1,server.posts.size)
        assertEquals(listOf("synthetic","second"),server.posts.single().reviewed_ids)
        controller.clear();controller.stage(a,page){true};runCurrent()
        assertNull(controller.state.value.access)
        assertFalse(page.toString().contains("private-cursor"))
    }
    @Test fun omittedReadingNeverLeavesPhoneOrAdvancesWithoutReview()=runTest {
        val id=UUID.randomUUID()
        val api=SensorServer()
        val ctrl=ObservationController(api,this){fail()}
        ctrl.bind(ConnectionCredential.parse("https://observations.example/","fixture",false)!!,true)
        ctrl.open(id,"sleep");runCurrent()
        ctrl.stage(ctrl.state.value.access!!,page){true}
        ctrl.skip(record);ctrl.commit(false){true};runCurrent()
        assertTrue(api.posts.isEmpty())
        ctrl.review(page.rows.last(),true);ctrl.commit(false){true};runCurrent()
        assertEquals(listOf("second"),api.posts.single().items.map{it.external_id})
        assertEquals(page.cursor,api.posts.single().next_cursor)
    }
    @Test fun autoNeverDeletesAndDeviceCursorMustBind()=runTest {
        val id=UUID.randomUUID()
        val server=SensorServer();server.auto=true
        val controller=ObservationController(server,this){fail()}
        controller.bind(ConnectionCredential.parse("https://observations.example/","fixture",false)!!,true)
        controller.open(id,"sleep");runCurrent()
        controller.stage(controller.state.value.access!!,page){true};runCurrent()
        assertEquals("automatic",server.posts.single().mode)
        controller.stage(controller.state.value.access!!,page.copy(rows=listOf(SensorReading("removed",995,true)))){true}
        runCurrent()
        assertEquals(1,server.posts.size)
        assertEquals(HealthCursor(0,1000,42,"token:x"),HealthCursor.parse(HealthCursor(0,1000,42,"token:x").encode()))
        assertNull(HealthCursor.parse("r:bad"))
        assertNull(HealthCursor.parse(null))
    }
}