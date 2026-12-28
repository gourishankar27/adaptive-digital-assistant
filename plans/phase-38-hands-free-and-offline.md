# Phase 38 — Reliable wake, hands-free turns and offline essentials

**Planned · Features 1, 5, 6, 32 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and gates

Call ADA on an unlocked, authenticated device. Hear a cue, speak and cancel at any time. A private result opens only on an appropriate screen. When the laptop is unreachable the phone can run a timer or hold an explicitly selected draft. It must say what was saved locally and what has actually reached ADA.

Require Phase 33 D before 33.2 activation, Phase 36 before retaining training data and Phase 37 only for using laptop speech. Keep the [original 33 decisions](version1_plan/phase-33-always-on-hands-free-voice.md) with the following trust and playback corrections. Manual review and tap-to-speak remain available.

## A. Tune before training

1. Use the live phone microphone path, [keyword spotter](https://k2-fsa.github.io/sherpa/onnx/kws/index.html), [pack preparation](../scripts/prepare_private_voice.py#L115) and [Android detector](../apps/android/app/src/speechNative/java/dev/ada/assistant/audio/LocalSpeechFactory.kt#L40). Compare the existing phrase against supported pronunciation tokenizations, trailing blank settings, thresholds and a brief pause versus an immediate command. Change one variable at a time.
2. Record custom positive examples only during explicit enrollment. Split by day, room and recording session. Capture difficult negatives and near-phrases by consent, with no background audio archive. If tuning fails, train a small private detector locally and compare it on untouched sessions. A verifier after detection may reduce false alarms and cannot recover a missed phrase. Keep the preferred phrase unless the owner chooses another.
3. Repeat the five-condition test with 20 live held-out attempts in each and at least 24 hours of negative exposure. Report total and per-setting counts with 95% uncertainty intervals and false wakes per hour. Proposed pilot target is at least 90/100 overall and at most one accidental wake in a day. Investigate clusters or any setting below 16/20, collect more samples before claiming per-room reliability and repeat the battery trial. Delete private packs and clips on request.

## B. Complete 33.2 with honest provenance

The existing `review=approve` contract cannot be extended safely by adding a label solely to a JSON response. Add a separately advertised hands-free protocol. Bind input mode, exact transcript, source and engine to the request fingerprint. An unreviewed turn is recorded as `spoken_unreviewed` from first reservation through event, source version, trace, client display and replay. Reject body text that differs from the recognized text. For the first release require a complete short turn within the existing 4,000-character context boundary. Offer the reviewed composer for longer material.

Add an additive migration for the [source trust check](../src/ada/models.py#L204) and any affected constraints. Modify the [reservation](../src/ada/service.py#L449) and [event creation](../src/ada/evidence.py#L53) before registration can incorrectly create explicit evidence. Review validators, retained snapshots, retrieval, review UI, [long-input readback](../src/ada/long_voice.py#L251), exports, OpenAPI, recovery and Android journals. No upgrade of old rows. An intentional later endorsement creates a new owner-reviewed source referencing the original. Exclude unreviewed material from claims, goal changes, episodes, preference learning, tool authority, provider writes and confirmations. Keep ephemeral Google requests on the no-save path.

After wake, show listening, sending, speaking and cancel states. A locked device allows a generic cue only. If the OS cannot present a foreground session, use a tap-to-open notification. Avoid requiring an overlay. On an unlocked device allow an owner-requested bounded private lookup only with valid login, active scope and a protected screen. Never let background audio expand a grant. Route uncertain or sensitive replies to the screen, suppress auto-play and hide content on lock, recents, paired displays and notifications. A new permission or effect requires actual owner review. A voice match is unnecessary for text access.

## C. Separate local utilities from sending

- Use the documented [Android timer request](https://developer.android.com/guide/components/intents-common) and show the chosen duration and destination. Confirm creation in the receiving UI where it changes another app. For an ADA-only countdown use local elapsed time and test [alarm restrictions](https://developer.android.com/develop/background-work/services/alarms/schedule). If no reliable handler is available, explain the limitation. Never claim a timer was set without a trustworthy result.
- Permit deliberate, encrypted offline drafts with creation time, expiration, owner, device, scope, epoch and request ID. Proposed expiration is 24 hours. No raw audio, action approvals, Google details or background command execution. Offer Edit, Send and Delete. After reconnect revalidate the account and purpose, show the draft and require Send. If acknowledged remotely already, retrieve status by ID. Drop expired items visibly and clear on sign-out.

## D. Complete 33.4 on Windows

Begin with a signed-in Windows owner window. Reuse phone conversation IDs, scoped work views, ordinary chat, reply recovery, journal, status and approval previews through negotiated server capabilities. Display the same confirmed preferences. Test a conversation started on the phone and continued on Windows, including a pending reply and a stale approval. Keep the admin dashboard separate.

Add a tray client with local arming, push-to-talk, visible listening state, current mode when supported, Stop and Quit. Pause on session lock. Use protected Windows credential storage and the same ADA HTTPS API as Android. Test a single-device response lease when both hear a wake. Avoid answering twice. No direct model or database connection. Startup at sign-in is an explicit choice.

## Verification and exit

Test speech trust end to end with synthetic testimony that would otherwise create a fact, a replayed recording and conflicting scopes. Exercise a call, silent wake, one-word request, TV, ambiguous command, cancel, lock mid-turn, expired authorization, failed server, changed device, reboot, stale queue and duplicate reply. Verify unreviewed speech cannot be cited as an owner assertion. Test the migration and restore on old and new rows.

On phone and Windows, complete a general hands-free turn, receive a private result silently on screen, set an offline timer and reconnect a single reviewed draft. Confirm wake reliability and battery gates above. Roll back each adapter separately to tap, typed chat or local playback. Keep voice ID and private spoken disclosure deferred to Phase 45.
