package dev.ada.assistant.ui

import dev.ada.assistant.data.*
import java.security.MessageDigest

/** Reminders waiting now, the next one to come, and whether the server still owes one. */
internal data class ReminderLook(val due: List<ScheduleInboxDto>, val next: Long?, val overdue: Boolean) {
    override fun toString() = "ReminderLook(redacted)"
}

internal sealed interface ReminderAnswer {
    data class Found(val look: ReminderLook) : ReminderAnswer
    data object Unreachable : ReminderAnswer
    data object SignedOut : ReminderAnswer
}

internal object ReminderPlan {
    /** The server hands a reminder over about a second after its time. */
    const val SETTLE = 2_000L
    const val MOST_TRIES = 24

    fun look(schedules: List<ScheduleDto>, inbox: List<ScheduleInboxDto>, now: Long): ReminderLook {
        val items = inbox.filter { it.kind == "reminder" }
        val times = schedules.filter { it.state == "active" && it.definition?.kind == "reminder" }
            .mapNotNull { row -> row.next_at?.let { maxOf(it, row.snoozed_until ?: 0) } } +
            items.filter { it.state == "snoozed" && it.available_at > now }.map { it.available_at }
        return ReminderLook(
            due = items.filter { it.text != null && it.state in setOf("unread", "snoozed") && it.available_at <= now && it.expires_at > now },
            next = times.filter { it > now }.minOrNull(), overdue = times.any { it <= now })
    }

    /** Nothing more will come from it, so it does not belong among the upcoming ones. */
    fun finished(row: ScheduleDto) = row.state in setOf("completed", "deleted", "expired")

    /** One reminder may come back after a snooze, so its time is part of what was shown. */
    fun key(item: ScheduleInboxDto) = "${item.id}@${item.available_at}"

    fun retry(now: Long, tries: Int): Long? =
        if (tries >= MOST_TRIES) null else now + longArrayOf(1, 5, 15, 30, 60)[tries.coerceIn(0, 4)] * 60_000

    fun binding(identity: SessionIdentity, epoch: Long): String = MessageDigest.getInstance("SHA-256")
        .digest("${identity.server}\n${identity.owner}\n$epoch".toByteArray()).joinToString("") { "%02x".format(it) }
}

/** Reads only. The server still decides what is due, and a different account never sees these reminders. */
internal class ReminderReader(private val api: AdaApi, private val store: SessionStore, private val debug: Boolean,
    private val now: () -> Long = System::currentTimeMillis) {

    suspend fun look(binding: String): ReminderAnswer {
        val saved = store.readCredential() ?: return ReminderAnswer.SignedOut
        if (ReminderPlan.binding(saved.identity, saved.dataEpoch) != binding) return ReminderAnswer.SignedOut
        if (saved.refreshPending) return ReminderAnswer.Unreachable
        val token = if (saved.passwordSession) {
            val access = PasswordRefreshCoordinator.forStore(store).refresh(api, store, saved, debug, background = true)
            (access as? ApiResult.Success)?.value?.access_token ?: return ReminderAnswer.Unreachable
        } else saved.token
        val connection = ConnectionCredential.parse(saved.identity.server, token, debug) ?: return ReminderAnswer.Unreachable
        connection.dataEpoch = saved.dataEpoch
        val me = value(api.me(connection)) ?: return ReminderAnswer.Unreachable
        if (me.id != saved.identity.owner || me.data_epoch != saved.dataEpoch) return ReminderAnswer.SignedOut
        val policy = value(api.schedulePolicy(connection)) ?: return ReminderAnswer.Unreachable
        val inbox = value(api.scheduleInbox(connection)) ?: return ReminderAnswer.Unreachable
        val schedules = mutableListOf<ScheduleDto>()
        if (policy.enabled && policy.globally_enabled) {
            for (scope in value(api.scopes(connection)) ?: return ReminderAnswer.Unreachable)
                schedules += value(api.schedules(connection, scope.id)) ?: return ReminderAnswer.Unreachable
        }
        // A sign-out while the requests were running wins over their answer.
        val latest = store.readCredential() ?: return ReminderAnswer.SignedOut
        if (ReminderPlan.binding(latest.identity, latest.dataEpoch) != binding) return ReminderAnswer.SignedOut
        return ReminderAnswer.Found(ReminderPlan.look(schedules, inbox, now()))
    }

    private fun <T> value(result: ApiResult<T>): T? = (result as? ApiResult.Success)?.value
}
