package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.util.UUID
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test

class ReminderPlanTest {
    private val now = 1_000_000_000_000L
    private val scopeId = UUID.randomUUID()
    private fun schedule(next: Long?, state: String = "active", snoozed: Long? = null, kind: String = "reminder") = ScheduleDto(
        "ada-scheduling-v1", UUID.randomUUID(), scopeId, 1, state, null, ScheduleDefinitionDto(kind = kind, text = "Synthetic", timezone = "Etc/UTC",
            start_local = "2030-01-01T08:00", expires_at = "2030-01-02T00:00:00Z"), next, snoozed, 0, 0, 1, "device", 1, 1)
    private fun item(at: Long, state: String = "unread", text: String? = "Synthetic", kind: String = "reminder", expires: Long = Long.MAX_VALUE) =
        ScheduleInboxDto("ada-scheduling-v1", UUID.randomUUID(), scopeId, UUID.randomUUID(), UUID.randomUUID(), kind, text,
            state = state, available_at = at, expires_at = expires, created_at = 1)

    @Test fun onlyReadableUnhandledRemindersAreDue() {
        val waiting = item(now - 1); val returned = item(now, "snoozed")
        val look = ReminderPlan.look(emptyList(), listOf(waiting, returned, item(now - 1, "acknowledged"), item(now - 1, "dismissed"),
            item(now - 1, text = null), item(now - 1, kind = "curiosity_question"), item(now - 5, expires = now)), now)
        assertEquals(listOf(waiting, returned), look.due); assertNull(look.next); assertFalse(look.overdue)
    }

    @Test fun theNextAlarmFollowsActiveSchedulesAndSnoozes() {
        assertEquals(now + 50, ReminderPlan.look(listOf(schedule(now + 90), schedule(now + 50), schedule(now + 10, "paused"),
            schedule(now + 5, kind = "curiosity_question"), schedule(null)), emptyList(), now).next)
        assertEquals(now + 70, ReminderPlan.look(listOf(schedule(now + 10, snoozed = now + 70)), emptyList(), now).next)
        assertEquals(now + 20, ReminderPlan.look(listOf(schedule(now + 90)), listOf(item(now + 20, "snoozed", null)), now).next)
        val late = ReminderPlan.look(listOf(schedule(now - 1), schedule(now + 90)), emptyList(), now)
        assertTrue(late.overdue); assertEquals(now + 90, late.next)
    }

    @Test fun onlyFinishedSchedulesLeaveTheUpcomingList() {
        val rows = listOf("active", "paused", "quarantined", "completed", "deleted").map { schedule(null, it) }
        assertEquals(listOf("completed", "deleted"), rows.filter(ReminderPlan::finished).map { it.state })
    }

    @Test fun retriesSlowDownAndStop() {
        assertEquals(now + 60_000, ReminderPlan.retry(now, 0)); assertEquals(now + 3_600_000, ReminderPlan.retry(now, 9))
        assertNull(ReminderPlan.retry(now, ReminderPlan.MOST_TRIES))
    }

    @Test fun aSnoozedReminderCountsAsNewWhenItReturns() {
        val first = item(now)
        assertNotEquals(ReminderPlan.key(first), ReminderPlan.key(first.copy(available_at = now + 1)))
    }

    private class Store(var saved: StoredCredential?) : SessionStore {
        override suspend fun readCredential() = saved
        override suspend fun saveCredential(credential: StoredCredential) { saved = credential }
        override suspend fun clear() { saved = null }
        override suspend fun pending(identity: SessionIdentity): PendingMessage? = null
        override suspend fun savePending(message: PendingMessage) {}
        override suspend fun removePending(identity: SessionIdentity, requestId: UUID) {}
    }
    private fun unused() = java.lang.reflect.Proxy.newProxyInstance(AdaApi::class.java.classLoader, arrayOf(AdaApi::class.java)) { _, method, _ -> error("Unexpected ${method.name}") } as AdaApi
    private inner class Api(val me: MeDto, val whileReading: () -> Unit = {}) : AdaApi by unused() {
        var offline = false; var on = true; var asked = 0
        override suspend fun me(connection: ConnectionCredential): ApiResult<MeDto> { asked++; return if (offline) ApiResult.Failure(ApiFailure.Unreachable) else ApiResult.Success(me) }
        override suspend fun schedulePolicy(connection: ConnectionCredential): ApiResult<SchedulePolicyDto> = ApiResult.Success(SchedulePolicyDto("ada-scheduling-v1", 1, on, true, "foreground_in_app", false))
        override suspend fun scheduleInbox(connection: ConnectionCredential, offset: Int): ApiResult<List<ScheduleInboxDto>> { whileReading(); return ApiResult.Success(listOf(item(now - 1))) }
        override suspend fun scopes(connection: ConnectionCredential, limit: Int, offset: Int): ApiResult<List<ScopeDto>> = ApiResult.Success(listOf(ScopeDto(scopeId, "Synthetic", "personal", 1)))
        override suspend fun schedules(connection: ConnectionCredential, scope: UUID): ApiResult<List<ScheduleDto>> = ApiResult.Success(listOf(schedule(now + 90)))
    }

    @Test fun onlyTheSameSignedInAccountGetsAnAnswer() = runTest {
        val owner = SessionIdentity("https://ada.test/", UUID.randomUUID())
        val me = adaJson.decodeFromString<MeDto>("""{"id":"${owner.owner}","name":"Synthetic","data_epoch":0}""")
        val store = Store(StoredCredential(owner, "synthetic-reminder-credential", 0L)); val binding = ReminderPlan.binding(owner, 0L)
        val api = Api(me); val reader = ReminderReader(api, store, false) { now }
        val found = reader.look(binding) as ReminderAnswer.Found
        assertEquals(1, found.look.due.size); assertEquals(now + 90, found.look.next)
        api.on = false; assertNull((reader.look(binding) as ReminderAnswer.Found).look.next)
        api.offline = true; assertEquals(ReminderAnswer.Unreachable, reader.look(binding))
        val asked = api.asked
        assertEquals(ReminderAnswer.SignedOut, reader.look(ReminderPlan.binding(owner, 1L)))
        store.saved = null; assertEquals(ReminderAnswer.SignedOut, reader.look(binding)); assertEquals(asked, api.asked)
    }

    @Test fun signingOutDuringTheRequestsWins() = runTest {
        val owner = SessionIdentity("https://ada.test/", UUID.randomUUID())
        val store = Store(StoredCredential(owner, "synthetic-reminder-credential", 0L))
        val api = Api(adaJson.decodeFromString<MeDto>("""{"id":"${owner.owner}","name":"Synthetic","data_epoch":0}""")) { store.saved = null }
        assertEquals(ReminderAnswer.SignedOut, ReminderReader(api, store, false) { now }.look(ReminderPlan.binding(owner, 0L)))
    }
}
