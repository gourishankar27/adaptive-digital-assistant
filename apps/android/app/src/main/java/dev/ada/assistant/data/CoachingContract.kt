@file:kotlinx.serialization.UseSerializers(UuidSerializer::class)
package dev.ada.assistant.data

import java.util.UUID
import kotlinx.serialization.Serializable

const val COACH_PROTOCOL = "goal_coaching_v1"
val coachTactics = listOf("step", "question", "timing", "rehearse", "encourage")

@Serializable data class CoachSettings(
    val tactics: List<String>, val timezone: String, val start: String, val end: String,
    val avoid: List<String> = emptyList(), val tone: String = "supportive", val direct_consent: Boolean = false,
) {
    fun valid(): Boolean {
        val clock = Regex("([01][0-9]|2[0-3]):[0-5][0-9]")
        return tactics.isNotEmpty() && tactics.distinct() == tactics && coachTactics.containsAll(tactics) &&
            timezone.length in 1..80 && runCatching { java.time.ZoneId.of(timezone) }.isSuccess &&
            start.matches(clock) && end.matches(clock) && start < end && avoid.size <= 12 &&
            avoid.all { it.isNotBlank() && it.length <= 80 && voiceTextValid(it) } &&
            tone == if (direct_consent) "direct" else "supportive"
    }
    override fun toString() = "CoachSettings(redacted)"
}

@Serializable data class CoachDetail(
    val version: String, val item_id: UUID, val scope_id: UUID, val epoch: Long, val sequence: Long,
    val work_revision: Int, val revision: Int, val state: String, val reason: String,
    val settings: CoachSettings? = null, val hold_until: Long? = null, val last_operation: UUID? = null,
    val last_tactic: String? = null, val feedback: String? = null, val feedback_id: UUID? = null,
    val counts: Map<String, Int> = emptyMap(), val feedback_offer_id: UUID? = null,
) {
    fun matches(item: UUID, scope: UUID, expectedEpoch: Long?) =
        version == COACH_PROTOCOL && item_id == item && scope_id == scope && epoch >= 0 &&
        (expectedEpoch == null || epoch == expectedEpoch) && sequence >= 0 && work_revision > 0 &&
        revision >= 0 && state in setOf("off", "paused", "held", "active") && settings?.valid() != false
    override fun toString() = "CoachDetail(redacted)"
}

@Serializable data class CoachChange(
    val operation_id: UUID, val scope_id: UUID, val expected_epoch: Long, val expected_sequence: Long,
    val expected_revision: Int, val expected_work_revision: Int, val action: String, val settings: CoachSettings?,
    val non_sensitive: Boolean, val review: String = "confirm",
) {
    fun valid() = review == "confirm" && expected_epoch >= 0 && expected_sequence >= 0 &&
        expected_revision >= 0 && expected_work_revision > 0 &&
        when (action) {
            "enroll","update" -> settings?.valid() == true && non_sensitive
            "pause","not_today","stop","resume" -> settings == null
            else -> false
        }
    override fun toString() = "CoachChange(redacted)"
}

@Serializable data class CoachTurn(
    val operation_id: UUID, val conversation_id: UUID, val expected_epoch: Long, val stage: String,
    val offer_id: UUID? = null, val interrupted: Boolean = false, val approval_pending: Boolean = false,
    val quiz_active: Boolean = false,
) { override fun toString() = "CoachTurn(redacted)" }

@Serializable data class GoalOffer(
    val id: UUID, val item_id: UUID, val scope_id: UUID, val revision: Int, val work_revision: Int,
    val sequence: Long, val tactic: String, val line: String,
) { override fun toString() = "GoalOffer(redacted)" }

@Serializable data class CoachCompanion(
    val version: String, val request_id: UUID, val suppress_curiosity: Boolean,
    val reservation_id: UUID? = null, val offer: GoalOffer? = null,
) { override fun toString() = "CoachCompanion(redacted)" }

const val COACH_STEPS = "ada-coach-steps-v1"

@Serializable data class CoachStepsAsk(
    val scope_id: UUID, val expected_epoch: Long, val expected_sequence: Long,
    val expected_revision: Int, val expected_work_revision: Int
) { override fun toString() = "CoachStepsAsk(redacted)" }

@Serializable data class CoachStep(val text: String, val minutes: Int) {
    fun valid() = text.isNotBlank() && text.length <= 160 && text.none { it.isISOControl() } && minutes in 2..30
    override fun toString() = "CoachStep(redacted)"
}

@Serializable data class CoachSteps(val item_id: UUID, val revision: Int, val work_revision: Int, val steps: List<CoachStep>) {
    fun matches(policy: CoachDetail) = item_id == policy.item_id && revision == policy.revision &&
        work_revision == policy.work_revision && steps.size in 1..3 && steps.all { it.valid() }
    override fun toString() = "CoachSteps(redacted)"
}

val coachRatings = mapOf("helped" to "Helped", "unhelpful" to "Didn't help",
    "bad_timing" to "Bad timing", "wrong" to "That's wrong", "progress" to "I took a step", "dismiss" to "Dismiss")

@Serializable data class CoachFeedback(
    val operation_id: UUID, val scope_id: UUID, val expected_epoch: Long, val expected_sequence: Long,
    val expected_revision: Int, val expected_work_revision: Int, val offer_id: UUID,
    val feedback: String, val corrects: UUID? = null, val progress: Boolean = false,
) {
    fun valid() = expected_epoch >= 0 && expected_sequence >= 0 && expected_revision > 0 &&
        expected_work_revision > 0 && feedback in coachRatings && operation_id != corrects
    override fun toString() = "CoachFeedback(redacted)"
}

@Serializable data class CoachBound(
    val operation_id: UUID, val scope_id: UUID, val expected_epoch: Long, val expected_sequence: Long,
    val expected_revision: Int, val expected_work_revision: Int,
) {
    fun matches(policy: CoachDetail) = scope_id == policy.scope_id && expected_epoch == policy.epoch &&
        expected_sequence == policy.sequence && expected_revision == policy.revision &&
        expected_work_revision == policy.work_revision
    override fun toString() = "CoachBound(redacted)"
}

@Serializable data class CoachPurgePlan(
    val version: String, val item_id: UUID, val operation: CoachBound,
    val affected: Int, val issued_at: Long, val preview_hash: String,
) {
    fun valid() = version == COACH_PROTOCOL && affected > 0 && issued_at > 0 &&
        operation.expected_revision > 0 && operation.expected_work_revision > 0 &&
        operation.expected_epoch >= 0 && operation.expected_sequence >= 0 &&
        preview_hash.matches(Regex("[a-f0-9]{64}"))
    override fun toString() = "CoachPurgePlan(redacted)"
}

@Serializable data class CoachPurge(val preview: CoachPurgePlan, val review: String = "confirm") {
    override fun toString() = "CoachPurge(redacted)"
}
