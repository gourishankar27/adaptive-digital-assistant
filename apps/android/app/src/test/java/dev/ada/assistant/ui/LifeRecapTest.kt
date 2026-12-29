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
}
