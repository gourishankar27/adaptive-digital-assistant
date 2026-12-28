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
