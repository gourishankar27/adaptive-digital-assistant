# Phase 41 — Visible modes, proactive contact and promises

**Planned · Features 19, 20, 21, 32, 34, 35 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and prerequisites

Both phone and Windows always show **Home**, **Work**, **Public** or **Auto**, the effective mode, how it was chosen and whether speech is allowed. The owner can change mode with one accessible control and pause outreach separately. ADA may start a casual conversation in a private space. Elsewhere she can deliver a quiet card or hold it. The owner can start a conversation anywhere.

Reuse [curiosity](../docs/CONVERSATIONAL-CURIOSITY.md), [scheduling and inbox](../docs/DURABLE-SCHEDULING-AND-REMINDERS.md), [reviewed reflection](../docs/IDLE-REFLECTION-AND-DREAM-REVIEW.md), Phase 35 feedback, verified device sessions and the Phase 38 Windows surface or an authenticated owner settings view. The admin dashboard cannot become a personal chat client by assumption.

## A. Manual authority first

Persist an owner-wide explicit choice and revision until changed or returned to Auto. Propagate to both clients with authenticated, compare-and-replace updates. Show local pending state while disconnected. An offline move toward quiet is effective on that device immediately. A permissive change waits for confirmation. While devices disagree or a presence lease is stale, hold speech. Reconcile conflicting changes visibly. Never infer a manual override away.

| Situation | Unsolicited delivery | Response to an owner request |
|---|---|---|
| Home, fresh private-space evidence and safe audio route | Brief neutral opener. Ask permission before a sensitive topic. | General answers may be spoken. Private details require the separate disclosure check. |
| Work, including labs and shared offices | Quiet work-related notification only. Hold personal topics. | Help on request. Keep private details off a shared speaker. |
| Public or travel | Never initiate aloud. Generic quiet notice only for explicitly useful, allowed subjects. | Allow owner-directed voice input and private screen output. |
| Auto with insufficient or conflicting evidence | No spontaneous voice. Hold low-value suggestions. Use only a permitted quiet reminder. | Normal on-demand access. |
| Guests, active call, locked device, quiet hours, focus, stale presence or unsafe route | Apply the most restrictive delivery rule. Suppress or queue. | Recheck before playback. Use protected text if uncertain. |

Manual Home wins as a mode. It cannot prove solitude, override a guest, turn a lab into a private space or bypass an explicit mute. The owner may deliberately mark a space private. In the absence of credible privacy evidence, stay silent. If other voices are detected during already-authorized audio processing, veto private speech. Do not silently add a room-listening permission. After Phase 45, private speech still needs an authenticated owner, a fresh speaker check, explicit permission to disclose and a safe setting. Recheck after route or device changes.

## B. Decide whether, when and where

Use the same delivery policy for goals, commitments, bedtime suggestions, social reminders, quizzes, music, locations and recaps. A candidate contains a topic, safe summary reference, reason, relevance window, sensitivity, priority, expiry and deduplication key. Evaluate consent, evidence freshness, current activity, mode, privacy, topic pause and whether another device already delivered it. Only the server may select the destination. Claim a short delivery lease on one device. Recheck immediately before playing. An ambiguous acknowledgement suppresses repeat speech.

There is **no daily limit**. Require a changed circumstance or requested time before repeating a topic. “Not today” lasts to the next local day. A direct stop stays in force. Ignore means unknown. Prevent repeated delivery after process restart. As a proposed malfunction detector, pause before a fifth unsolicited delivery in ten minutes across devices, or immediately on a rapid duplicate loop. Record one local diagnostic and one silent status in the app, without a new attention alert. Provide Resume and a cause summary. Do not release a backlog on resume. User-created alarms, active replies and direct requests remain separate.

## C. Deliver quietly before adding sound

Start with the durable inbox. Add opt-in [Android notifications and private visibility](https://developer.android.com/develop/ui/compose/notifications/create-notification) with [permission handling](https://developer.android.com/develop/ui/compose/notifications/notification-permission). Use generic text even in the notification payload, including on paired watches. Load detail only after authenticated unlock. Test ordinary foreground delivery and [background work](https://developer.android.com/develop/background-work/background-tasks/persistent) under Doze. Background access may be delayed. Never use microphone permission as a transport mechanism. No third-party push by default. If later authorized, assess a [content-free wake signal](https://firebase.google.com/docs/cloud-messaging/customize-messages/setting-message-priority) separately, including metadata exposure. Expired meeting notices disappear.

An unsolicited opener should ask whether now is a good time. Only listen through an already authorized active microphone or a user gesture. A silent room is never consent. A user-initiated bedtime routine from 39 needs no automatic delivery.

## D. Promise capture and exit

Detect a possible commitment only in the owner's explicit words, respecting scope and style. Offer an editable task or goal card with person, action and time if present. Create nothing on dismissal, quoted speech or ambiguous intent. Use the work preview, then a separate reminder confirmation if wanted. Follow up through the same policy. Remove stale proposals when their source is deleted.

Test DST, midnight deferral, guests, disconnected clients, simultaneous acceptances, stale notifications, a network retry storm, expired reminders and stopped permissions. On phone and laptop toggle modes, reboot, change headset during speech and trigger an artificial duplicate burst. Verify exactly one eligible message, silence in Public and Work, normal user-initiated access, and successful non-burst delivery beyond five messages in a day. Roll back to inbox-only while preserving manual settings.

## Phase 41 implementation contract

Use the shared authenticated /v1/scopes/{scope_id}/outreach prefix, ada-outreach-v1, the existing 0024 history_keys, history_records and history_erasures and one server worker. No migration. The owner lock precedes scope and record checks. Never store audio, microphone state history, device location, calendar results or private text in an outreach receipt. 401 invalid_token, 404 scope_not_found or outreach_missing, 409 outreach_disabled, outreach_changed or outreach_conflict, 410 history_erased or outreach_expired, 422 validation or outreach_invalid, 429 outreach_capacity and 503 history_unavailable. Disabled deployments keep the preferences for rollback. Restore requires a fresh opt-in.

### A · choice and safety

GET and PUT /mode return scope_id, selected (auto, home, work, public), effective, reason, epoch, revision, enabled, paused, speech, notices, zone, quiet_start, quiet_end in local minutes, cause, speech_allowed and expires_at in UTC milliseconds. PUT requires operation_id, expected_epoch, expected_revision and all editable preferences. Protect owner-wide settings and replay with mode_control and mode_receipt. Settings have one home scope for encryption and can be viewed from any owned scope. A manual mode survives restart. Permissions do not follow from Home.

POST /presence accepts expected_epoch, expected_revision, foreground, unlocked, safe_route, private_space, guests, shared, call and focus, with a maximum 15 second in-memory lease for this login or device. Require a fresh intentional private declaration. A conflicting, expired or lost lease holds speech. Android and Windows controls show pending or conflict and remain silent until the owner reconciles. Test stale, guest, revoked, foreign and unavailable access in test_modes.py, ModeTest and desktop checks.

### B · accountable delivery

Use outreach_item and outreach_guard for encrypted, expiring, deduplicated inbox state and owner-wide topic controls. Only trusted server adapters propose items. Include topic, opaque reference, reason, start, expiry, sensitivity, priority and a key bound to a real change. GET /inbox returns active entries with id, topic, reason, priority, expires_at and state, and current topic holds. POST /topic requires operation_id, expected_epoch, expected_revision, topic and action today, stop or resume. POST /claim and /deliver accept expected_epoch, expected_revision and channel (notice or speech), plus operation_id and, for delivery, item_id and lease_id. Return state, optional item_id, lease_id and expires_at. Consume before output, never retry lost acknowledgement. Freeze on a rapid producer loop or before delivery five within ten minutes, with a single silent diagnostic. Resuming holds old candidates. Verify midnight, DST, duplicate, missed, concurrent and restart behavior in test_outreach.py.

### C · channels

The capability separately reports Android notice availability. Start with inbox only, require deployment switch, owner choice and local permission. Never include detail or even topic in a system notification. The foreground speech path plays only a fixed neutral question through a verified offline route with continuous vetoes. JobScheduler may be delayed and never starts the microphone. Verify generic payloads, permission, expiry, route and cancellation in DeliveryTest. Recheck interactive and Doze behavior on the validation installation.

### D · promises

Use a foreground suggestion from the current owner's explicit input only. A transient editable offer has source, action, optional person and time, and target task or goal. Check its active source again before the standard work preview and confirmation. Use the existing separate work reminder preview and confirmation. No automatic work, reminder or evidence creation on dismissal. Verify quotes, scope, deletion, duplicate confirmation and user-triggered follow-up in PromiseTest and server tests.

### D · exact promise lookup

Add authenticated GET /v1/scopes/{scope_id}/outreach/promises/{source_id}. With outreach enabled, return a transient card only for a completed explicit owner chat event up to one day old. Use scope_id, event_id, request_id, item_id (stable per source), action, person, when_text, prompt and pin (source_version_id, version, content_hash, span_start, span_end). Return 404 outreach_missing for ineligible, stale, removed, foreign, already captured or non-explicit input. A topic hold suppresses automatic offers through the promise_offer boolean on the mode panel. A review action never makes a task. Submit the editable card only with the existing WorkWrite contract, expected_revision zero, the same exact pin and a confirmed preview hash. Do not set origin_request_id, which the existing work service reserves for assistant replies. Test in test_promises.py, test_desktop_voice.py and PromiseTest. No new persistent proposal table or model access.
