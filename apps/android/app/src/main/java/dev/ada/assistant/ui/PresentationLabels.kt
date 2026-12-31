package dev.ada.assistant.ui

/** Display only; raw protocol values remain intact in contracts and technical details. */
internal fun statusLabel(value: String?): String = when (value) {
    "pending_approval" -> "Waiting for your approval"
    "cancel_requested" -> "Stop requested"
    "not_now", "deferred" -> "Deferred"
    "unconfirmed", "unknown", null -> "Outcome unconfirmed"
    "pending", "queued" -> "Waiting"
    "running", "answering" -> "In progress"
    "completed", "answered", "success", "succeeded", "ok" -> "Completed"
    "failed" -> "Did not complete"
    "interrupted" -> "Interrupted"
    "cancelled" -> "Cancelled"
    "blocked" -> "Blocked"
    "partial" -> "Partially available"
    "ready" -> "Ready"
    "offered" -> "Offered"
    "opened" -> "Opened"
    "expired" -> "Expired"
    "stale" -> "Original context changed"
    "revoked" -> "Revoked"
    "active", "enrolled", "enabled" -> "Enabled"
    "paused" -> "Paused"
    "disabled", "off" -> "Off"
    "accepted", "approved" -> "Approved"
    "rejected", "denied" -> "Declined"
    "superseded" -> "Replaced"
    "unread" -> "New"
    "acknowledged" -> "Acknowledged"
    "dismissed" -> "Dismissed"
    "snoozed" -> "Snoozed"
    "delivered" -> "Delivered"
    "suppressed" -> "Not delivered"
    "deleted" -> "Deleted"
    "finite_plan_complete" -> "All dates are done"
    "missed_latest_only" -> "Missed, a later one was used"
    "attempt_limit" -> "Stopped after several tries"
    "generation_changed" -> "The schedule was changed"
    "curiosity_consent_changed" -> "Question settings changed"
    else -> "Unrecognized status; inspect technical details"
}

internal fun jobLabel(value: String?) = when (value) {
    "episode" -> "conversation summary"
    "proposals" -> "memory suggestions"
    "lexical_rebuild" -> "search index rebuild"
    else -> "job"
}

internal fun preferenceLabel(value: String?) = when (value) {
    null -> "Use inherited value"
    "verbosity" -> "Detail"
    "initiative" -> "Initiative"
    "formality" -> "Formality"
    "humor" -> "Humor"
    "cadence" -> "Pacing"
    "concise" -> "Concise"
    "balanced" -> "Balanced"
    "detailed" -> "Detailed"
    "respond" -> "Respond to my request"
    "suggest" -> "Offer relevant suggestions"
    "casual" -> "Casual"
    "neutral" -> "Neutral"
    "formal" -> "Formal"
    "none" -> "None"
    "light" -> "Light"
    "direct" -> "Direct"
    "stepwise" -> "Step by step"
    "explicit_statement" -> "Explicit statement"
    "repeated_observation" -> "Repeated observations"
    "weak_inference" -> "Tentative interpretation"
    else -> "Unrecognized preference"
}

internal fun toolLabel(value: String) = when (value) {
    "calculator" -> "Calculator"
    "memory_lookup" -> "Saved memory lookup"
    "source_lookup" -> "Original source lookup"
    else -> "Unrecognized tool"
}

internal fun trustLabel(value: String) = when (value) {
    "user_explicit" -> "Explicit user evidence"
    "spoken_unreviewed" -> "Unreviewed speech"
    "model_generated", "generated_interpretation" -> "Generated interpretation"
    "tool_output", "tool_result" -> "Tool output; untrusted"
    "untrusted_web" -> "Public web; untrusted"
    "imported_untrusted", "imported" -> "Imported evidence; untrusted"
    else -> "Unrecognized trust; inspect the original source"
}

internal fun voicePhaseLabel(value: VoicePhase): String = when (value) {
    VoicePhase.Permission -> "Waiting for microphone permission"
    VoicePhase.Checking -> "Checking on-device recognition"
    VoicePhase.Recording -> "Recording"
    VoicePhase.Transcribing -> "Preparing transcript"
    else -> "Voice input ready for review"
}

internal enum class VoiceStop { Listening, Reading }

/** What the composer's Stop would end now. The greeting after "Hello Ada" is too short to need one. */
internal fun voiceStop(state: VoiceState): VoiceStop? = when {
    state.phase == VoicePhase.Recording -> VoiceStop.Listening
    state.playbackRequest != null && (state.playing || state.playbackLoading) -> VoiceStop.Reading
    else -> null
}

/** The line under the message box, or null when nothing about voice needs attention. */
internal fun voiceStatusLine(state: VoiceState): String? {
    val capturing = state.phase in setOf(VoicePhase.Permission, VoicePhase.Checking, VoicePhase.Recording, VoicePhase.Transcribing)
    if (!state.enabled && !capturing && state.draft == null) return null
    return when {
        state.fault != null -> "Voice draft needs attention · open Voice for details"
        state.draftLoading -> "Checking encrypted voice draft…"
        state.wakeNotice != null -> state.wakeNotice
        state.phase == VoicePhase.Recording && state.stopsOnPause -> "Listening · pause when you are done, or tap Stop"
        state.phase == VoicePhase.Recording -> "Recording · ${state.durationMs / 1000}s / ${if (state.longFormEnabled) "2h" else "60s"} · tap Stop to finish"
        state.draft != null -> if (state.saving) "Saving encrypted voice draft…" else "Review your transcript before sending"
        capturing || state.phase in setOf(VoicePhase.Denied, VoicePhase.Interrupted, VoicePhase.Error, VoicePhase.Unavailable) -> state.notice ?: voicePhaseLabel(state.phase)
        state.modelWork -> "Setting up continuous recording…"
        else -> null
    }
}
