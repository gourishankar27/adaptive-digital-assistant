package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.test.*
import kotlinx.coroutines.ExperimentalCoroutinesApi
import org.junit.Assert.*
import org.junit.Test

private val fixtureArea = UUID.randomUUID()
private fun noRecords():AdaApi = java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader,arrayOf(AdaApi::class.java)) { _,_,_ -> error("Unexpected call") } as AdaApi
private class PrivateFake : AdaApi by noRecords() {
    var writes=0
    var allowed=false
    var wrong=false
    override suspend fun sourceAccess(c:ConnectionCredential,id:UUID,source:String,body:SourceConsent?):ApiResult<SourceAccess> {
        if (body!=null) allowed=body.enabled
        return ApiResult.Success(SourceAccess(PRIVATE_HISTORY,source,if(wrong) UUID.randomUUID() else id,0,0,if(allowed) 1 else 0,allowed,"review",last_operation=body?.operation_id))
    }
    override suspend fun privateSearch(c:ConnectionCredential,id:UUID,body:HistoryQuery)=ApiResult.Success(HistoryPage(emptyList()))
    override suspend fun privateSave(c:ConnectionCredential,id:UUID,body:NoteChange):ApiResult<HistoryObservation> {
        writes++
        return ApiResult.Success(HistoryObservation(body.record_id,body.source,body.observed_at,body.title,body.text,true,1))
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
class PrivateHistoryTest {
    @Test fun grantAndExactReviewRequiredAndBackgroundDropsState()=runTest {
        val api=PrivateFake()
        val history=PrivateHistoryController(api,this) { fail() }
        history.bind(ConnectionCredential.parse("https://notes.example/","synthetic",false)!!,true)
        api.wrong=true
        history.open(fixtureArea,"objects");runCurrent()
        assertNull(history.state.value.access)
        api.wrong=false
        history.open(fixtureArea,"objects");runCurrent()
        history.preview("Synthetic key","Middle drawer");runCurrent()
        assertNull(history.state.value.change)
        history.consent(true,null);runCurrent()
        history.preview("Synthetic key","Middle drawer")
        val before=history.state.value.change!!
        assertFalse(before.toString().contains("drawer"))
        history.preview("Synthetic key","Top drawer")
        history.save(before);runCurrent()
        assertEquals(0,api.writes)
        history.save(history.state.value.change!!);runCurrent()
        assertEquals(1,api.writes)
        history.clear()
        assertNull(history.state.value.access)
        assertNull(history.state.value.page)
        history.save(before);runCurrent()
        assertEquals(1,api.writes)
    }
}