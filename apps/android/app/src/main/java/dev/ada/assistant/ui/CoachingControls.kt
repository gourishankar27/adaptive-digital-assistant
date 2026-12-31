package dev.ada.assistant.ui

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import dev.ada.assistant.data.*
import java.time.Instant
import java.time.ZoneId

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun CoachingControls(controller: WorkController, goal: WorkItemDto, policy: CoachDetail, busy: Boolean, plan: CoachPurgePlan?,
    suggest: Boolean = false, steps: CoachSteps? = null, stepNotice: String? = null) {
    key(goal.id, goal.revision, policy.revision, policy.sequence) {
        val stored = policy.settings
        var tactics by remember { mutableStateOf(stored?.tactics ?: listOf("step", "question")) }
        var start by remember { mutableStateOf(stored?.start ?: "09:00") }
        var end by remember { mutableStateOf(stored?.end ?: "20:00") }
        var timezone by remember { mutableStateOf(stored?.timezone ?: ZoneId.systemDefault().id) }
        var direct by remember { mutableStateOf(stored?.direct_consent == true) }
        var avoid by remember { mutableStateOf(stored?.avoid?.joinToString(", ").orEmpty()) }
        var review by remember { mutableStateOf<String?>(null) }
        val choice = CoachSettings(tactics, timezone, start, end,
            avoid.split(',').map { it.trim() }.filter { it.isNotEmpty() },
            if (direct) "direct" else "supportive", direct)
        val labels = mapOf("step" to "Small step", "question" to "Question", "timing" to "Timing",
            "rehearse" to "Rehearsal", "encourage" to "Encouragement")
        val actions = mapOf("enroll" to "Enable coaching", "update" to "Review and enable updated terms",
            "pause" to "Pause coaching", "not_today" to "Not today", "stop" to "Stop asking about this",
            "resume" to "Resume coaching")
        AdaSettingsHeading("Coaching")
        AdaStatusPill("${policy.state} · ${policy.reason.replace('_',' ')}", if (policy.state == "active") AdaTone.Success else AdaTone.Quiet)
        AdaHint("Only in this goal’s scope. Coaching never edits your target, deadline or reminders.")
        policy.hold_until?.let { Text("Held until ${Instant.ofEpochMilli(it)}") }
        policy.last_tactic?.let { Text("Last approach · ${labels[it]}") }
        policy.feedback?.let { Text("Last feedback · ${it.replace('_',' ')}") }
        policy.counts.toSortedMap().forEach { (label, count) ->
            Text("${label.replace('_',' ').replace('.', ' ')} · $count")
        }
        if (suggest && policy.state == "active" && stored?.tactics?.contains("step") == true) {
            AdaHint("ADA's model reads only this goal's text and suggests a few small first steps. Nothing is saved.")
            AdaOutlinedButton({ controller.suggestSteps() }, enabled = !busy,
                modifier = Modifier.fillMaxWidth().testTag("coach-steps")) { Text("Suggest small first steps") }
            stepNotice?.let { AdaNotice(it) }
            steps?.takeIf { it.matches(policy) }?.steps?.forEachIndexed { i, step ->
                SafeChatText(step.text, links = false)
                AdaHint("About ${step.minutes} minutes")
                AdaTextButton({ controller.draftStep(goal, step) }, enabled = !busy,
                    modifier = Modifier.testTag("coach-step-$i")) { Text("Make this a task") }
            }
        }
        val feedbackId = policy.feedback_id
        val offerId = policy.feedback_offer_id
        if (feedbackId != null && offerId != null && policy.last_tactic != null) {
            var correcting by remember(feedbackId) { mutableStateOf(false) }
            AdaTextButton({ correcting = !correcting }) { Text("Correct latest feedback") }
            if (correcting) coachRatings.forEach { (key, title) ->
                AdaTextButton({
                    val reference = GoalOffer(offerId, policy.item_id, policy.scope_id, policy.revision,
                        policy.work_revision, policy.sequence, policy.last_tactic, "")
                    controller.feedback(reference, policy.epoch, key, feedbackId)
                }, enabled = !busy) { Text(title) }
            }
        }
        if (policy.revision > 0) {
            if (plan != null && plan.item_id == goal.id && plan.operation.matches(policy)) {
                Text("Delete ${plan.affected} coaching records for this goal, including consent, suggestions, feedback and corrections? The goal, reminders and original chat will stay. Older backups retain encrypted bytes until retired.")
                AdaTextButton({ controller.cancelCoachPurge() }) { Text("Cancel deletion") }
                AdaButton({ controller.confirmCoachPurge(plan) }, enabled = !busy) { Text("Delete coaching records") }
            } else AdaTextButton({ controller.previewCoachPurge() }, enabled = !busy) { Text("Review deletion of coaching history") }
        }
        if (policy.revision > 0 && policy.reason != "restored_review") {
            FlowRow {
                val controls = if (policy.state == "active") listOf("pause", "not_today", "stop")
                    else if (policy.reason in setOf("goal_changed","goal_inactive")) listOf("stop")
                    else listOf("resume","stop")
                controls.forEach { action ->
                    AdaTextButton({ review = action }, enabled = !busy) { Text(actions.getValue(action)) }
                }
            }
        }
        if (goal.fields.status == "planned" && goal.provenance == "owner_created" &&
            goal.fields.origin_request_id == null && goal.fields.pins.isEmpty()) {
            AdaSettingsHeading("Choose how ADA may help")
            labels.forEach { (id,label) ->
                AdaToggle(id in tactics, label, { on -> tactics = if (on) (tactics + id).distinct() else tactics - id })
            }
            AdaToggle(direct, "Allow a more direct tone instead of supportive wording", { direct = it })
            AdaField(start, { start = it }, label = { Text("From (HH:mm)") }, singleLine = true)
            AdaField(end, { end = it }, label = { Text("Until (HH:mm)") }, singleLine = true)
            AdaField(timezone, { timezone = it }, label = { Text("IANA time zone") }, singleLine = true)
            AdaField(avoid, { avoid = it }, label = { Text("Topics to avoid, separated by commas") })
            if (!choice.valid()) AdaNotice("Check the tactics, topics, time zone and same-day hours.")
            AdaButton({ review = if (policy.revision == 0) "enroll" else "update" },
                enabled = choice.valid() && !busy, modifier = Modifier.fillMaxWidth().testTag("coach-review")) {
                Text("Review coaching agreement")
            }
        } else AdaHint("The pilot is for a planned, non-sensitive goal you entered yourself.")
        review?.let { action ->
            val agreement = action == "enroll" || action == "update"
            AlertDialog(onDismissRequest = { review = null },
                title = { Text(actions.getValue(action)) },
                text = { Column {
                    Text("Goal revision ${goal.revision} · coaching revision ${policy.revision}")
                    SafeChatText(goal.fields.description, links = false)
                    if (agreement) {
                        Text("Only in the selected scope, ${choice.start}–${choice.end} ${choice.timezone}.")
                        Text("Tone · ${choice.tone}. Approaches · ${choice.tactics.joinToString { labels.getValue(it) }}.")
                        Text("Avoid · ${choice.avoid.joinToString().ifEmpty { "None" }}")
                        Text("Confirm this goal is non-sensitive and allow encrypted coaching records.")
                    } else Text("This changes coaching only. It keeps prior feedback.")
                } },
                confirmButton = { AdaTextButton({
                    review = null
                    controller.changeCoaching(goal, action, choice.takeIf { agreement })
                }, enabled = !busy) { Text("Confirm") } },
                dismissButton = { AdaTextButton({ review = null }) { Text("Cancel") } })
        }
    }
}
