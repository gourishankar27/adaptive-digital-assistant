package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import org.junit.Assert.*
import org.junit.Test

private fun closedLifeApi(): AdaApi = java.lang.reflect.Proxy.newProxyInstance(
    AdaApi::class.java.classLoader, arrayOf(AdaApi::class.java),
) { _, method, _ -> error("Unexpected test call: ${method.name}") } as AdaApi

private class RecapApi(val area: UUID, val saved: UUID) : AdaApi by closedLifeApi() {
    var answer: ApiResult<Recap> = ApiResult.Failure(ApiFailure.Conflict, "life_changed")
    var opens = 0
    override suspend fun lifeAccess(c: ConnectionCredential, id: UUID, b: SourceConsent?) =
        ApiResult.Success(SourceAccess(LIFE, "life", area, 0, 1, 1, true, "review"))
    override suspend fun reportList(c: ConnectionCredential, id: UUID) = ApiResult.Success(RecapKeys(listOf(saved)))
    var draft: Recap? = null
    var written: ApiResult<WrittenRecap> = ApiResult.Failure(ApiFailure.Busy(null), "recap_unavailable")
    val writes = mutableListOf<RecapWrite>()
    override suspend fun recap(c: ConnectionCredential, id: UUID, b: RecapSelection) = ApiResult.Success(draft!!)
    override suspend fun writeRecap(c: ConnectionCredential, id: UUID, b: RecapWrite): ApiResult<WrittenRecap> { writes += b; return written }
    override suspend fun reportOpen(c: ConnectionCredential, id: UUID, record: UUID): ApiResult<Recap> { opens++; return answer }
}

@OptIn(ExperimentalCoroutinesApi::class)
class LifeRecapTest {
    private fun TestScope.opened(api: RecapApi): LifeController {
        val life = LifeController(api, this) { fail("Session must stay signed in") }
        life.bind(ConnectionCredential.parse("https://recap.example/", "synthetic", false)!!, true)
        life.open(api.area); runCurrent()
        life.saved(); runCurrent()
        assertEquals(listOf(api.saved), life.state.value.keys)
        return life
    }

    @Test fun aRecapWhoseRecordsChangedIsNamedAndKeepsAccessForANewDraft() = runTest {
        val api = RecapApi(UUID.randomUUID(), UUID.randomUUID())
        val life = opened(api)
        life.saved(api.saved); runCurrent()
        val state = life.state.value
        assertEquals(api.saved, state.outdated)
        assertNull("An outdated recap must not show old text", state.report)
        assertTrue(state.access!!.enabled)
        assertFalse(state.busy)
        assertEquals(1, api.opens)
    }

    @Test fun otherRefusalsAreNotCalledOutdated() = runTest {
        val api = RecapApi(UUID.randomUUID(), UUID.randomUUID())
        val life = opened(api)
        api.answer = ApiResult.Failure(ApiFailure.Conflict, "source_permission_changed")
        life.saved(api.saved); runCurrent()
        assertNull(life.state.value.outdated)
        assertNull(life.state.value.report)
        assertNotNull(life.state.value.notice)
    }

    private val fact = LifeFact("notes", UUID.randomUUID(), 1, 1, "2026-12-21", "owner", "Garden", "Planted 3 pots")
    private val draft = Recap("a".repeat(64), "list", listOf(fact), emptyList())
    private fun drafted(api: RecapApi, scope: TestScope): LifeController {
        api.draft = draft
        val life = scope.opened(api)
        life.draftReport(RecapSelection("2026-12-21", "2026-12-27", "America/Phoenix", listOf("notes"), "week"))
        scope.runCurrent()
        assertEquals(draft, life.state.value.report)
        return life
    }

    @Test fun aRecapIsWrittenOnlyAfterATapAndNamesOpenRecords() = runTest {
        val api = RecapApi(UUID.randomUUID(), UUID.randomUUID())
        val life = drafted(api, this)
        life.writeReport(false); runCurrent()
        assertTrue("A server without the feature is never asked", api.writes.isEmpty())
        life.writing = true
        api.written = ApiResult.Success(WrittenRecap(draft.snapshot, listOf(RecapStatement("You planted 3 pots.", listOf(fact))), 1, 1, 0, 1))
        life.writeReport(false); runCurrent()
        assertEquals("You planted 3 pots.", life.state.value.written!!.statements.single().text)
        assertEquals(draft.snapshot, api.writes.single().snapshot)
        assertFalse("Private topics stay out by default", api.writes.single().include_sensitive)
        life.writeReport(true); runCurrent()
        assertTrue(api.writes.last().include_sensitive)
    }

    @Test fun aFailedOrPrivateRecapKeepsTheListOfRecords() = runTest {
        val api = RecapApi(UUID.randomUUID(), UUID.randomUUID())
        val life = drafted(api, this)
        life.writing = true
        for (reply in listOf(
            ApiResult.Failure(ApiFailure.Busy(null), "recap_unavailable"), ApiResult.Failure(ApiFailure.Validation, "recap_unclear"),
            ApiResult.Failure(ApiFailure.Conflict, "recap_empty"),
        )) {
            api.written = reply
            life.writeReport(false); runCurrent()
            assertEquals(reply.code, draft, life.state.value.report)
            assertNull(life.state.value.written)
            assertNotNull(life.state.value.notice)
            assertFalse(life.state.value.busy)
        }
    }

    @Test fun aSentenceAboutARecordThatIsNotOpenIsRefused() = runTest {
        val api = RecapApi(UUID.randomUUID(), UUID.randomUUID())
        val life = drafted(api, this)
        life.writing = true
        val other = fact.copy(record_id = UUID.randomUUID())
        api.written = ApiResult.Success(WrittenRecap(draft.snapshot, listOf(RecapStatement("You flew home.", listOf(other))), 1, 1, 0))
        life.writeReport(false); runCurrent()
        assertNull(life.state.value.written)
    }
}
