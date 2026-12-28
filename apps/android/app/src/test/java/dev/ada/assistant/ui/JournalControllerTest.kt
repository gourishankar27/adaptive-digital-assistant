package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test

private val server = ConnectionCredential.parse("https://journal.example/","synthetic-fixture",false)!!
private val area = UUID.randomUUID()
private const val sample = "Synthetic field note"
private fun unused(): AdaApi = java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader,arrayOf(AdaApi::class.java)) { _,m,_ -> error("Unexpected ${m.name}") } as AdaApi
private class Records : AdaApi by unused() {
    var repairs=0
    val recovery=JournalInterrupted(UUID.randomUUID(),"old.md","entries/old.md","edit","Restore",1,"d".repeat(64),false)
    override suspend fun journalPending(c:ConnectionCredential,id:UUID) = ApiResult.Success(listOf(recovery))
    override suspend fun journalRecover(c:ConnectionCredential,id:UUID,body:JournalRepair):ApiResult<JournalReceipt> {
        repairs++
        return ApiResult.Success(JournalReceipt(body.operation_id,"edit",null,"cancelled","old.md"))
    }
    var sends = 0
    var pending: CompletableDeferred<Unit>? = null
    var wrong = false
    var saved: JournalReceipt? = null
    override suspend fun journalAccess(c:ConnectionCredential,id:UUID,body:SourceConsent?) =
        ApiResult.Success(SourceAccess(JOURNAL,"journal",if(wrong) UUID.randomUUID() else id,0,0,1,true,"Local files"))
    override suspend fun journalSearch(c:ConnectionCredential,id:UUID,body:JournalSearch) =
        ApiResult.Success(JournalPage(emptyList(),0,false))
    override suspend fun journalPreview(c:ConnectionCredential,id:UUID,body:JournalChange):ApiResult<JournalPlan> {
        pending?.let { withContext(NonCancellable) { it.await() } }
        return ApiResult.Success(JournalPlan(body.operation_id,"entries/test.md",body.text.orEmpty(),emptyList(),
            false,"local",false,"",1,"a".repeat(64)))
    }
    override suspend fun journalConfirm(c:ConnectionCredential,id:UUID,body:JournalCommit):ApiResult<JournalReceipt> {
        sends++
        val v=body.change
        saved=JournalReceipt(v.operation_id,v.action,v.entry_id,"completed","test.md","b".repeat(64))
        return ApiResult.Failure(ApiFailure.Conflict)
    }
    override suspend fun journalReceipt(c:ConnectionCredential,id:UUID,op:UUID) =
        ApiResult.Success(requireNotNull(saved))
}

@OptIn(ExperimentalCoroutinesApi::class)
class JournalControllerTest {
    @Test fun repairOnlyForVisibleMatchingPreview()=runTest {
        val api=Records()
        val journal=JournalController(api,this) { fail() }
        journal.bind(server,true)
        journal.open(area);runCurrent()
        journal.pending();runCurrent()
        journal.recover(api.recovery.copy(filename="another"));runCurrent()
        assertEquals(0,api.repairs)
        journal.recover(api.recovery);runCurrent()
        assertEquals(1,api.repairs)
        journal.recover(api.recovery);runCurrent()
        assertEquals(1,api.repairs)
    }
    @Test fun exactReviewOnlyAndLostResponseNeverResends() = runTest {
        val api=Records()
        val journal=JournalController(api,this) { fail() }
        journal.open(area);runCurrent()
        assertNull(journal.state.value.access)
        journal.bind(server,true)
        journal.open(area);runCurrent()
        journal.edit(sample)
        journal.preview("create");runCurrent()
        val approval=requireNotNull(journal.state.value.plan)
        assertFalse(journal.state.value.toString().contains(sample))
        assertFalse(approval.toString().contains(sample))
        journal.edit("Revised");journal.confirm(approval);runCurrent()
        assertEquals(0,api.sends)
        journal.preview("create");runCurrent()
        val current=requireNotNull(journal.state.value.plan)
        journal.confirm(current);runCurrent()
        journal.confirm(current);runCurrent()
        assertEquals(1,api.sends)
        journal.check();runCurrent()
        assertEquals(1,api.sends)
        assertNull(journal.state.value.uncertain)
        assertTrue(journal.state.value.text.isEmpty())
    }
    @Test fun neverAcceptCrossScopeOrBackgroundPreview() = runTest {
        val api=Records()
        val journal=JournalController(api,this) { fail() }
        journal.bind(server,true)
        api.wrong=true
        journal.open(area);runCurrent()
        assertNull(journal.state.value.access)
        api.wrong=false
        journal.open(area);runCurrent()
        api.pending=CompletableDeferred()
        journal.edit(sample)
        journal.preview("create");runCurrent()
        journal.clear()
        api.pending!!.complete(Unit);runCurrent()
        assertNull(journal.state.value.plan)
        assertTrue(journal.state.value.text.isEmpty())
        assertEquals(0,api.sends)
    }
}
