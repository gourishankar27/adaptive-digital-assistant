# Phase 33 — Daily reliability and remaining voice checks

**Planned work · 28 December 2026 · First review unit A.** [Roadmap](ROADMAP.md) · [Evidence](roadmap-evidence.md) · [Original Phase 33](version1_plan/phase-33-always-on-hands-free-voice.md)

## What the owner should experience

A long-time user sends another message or reviewed voice note without clearing history. Opening the phone while the laptop sleeps shows **Server offline** and a retry control. An outage before a login request leaves the saved session usable. A person who deliberately armed local wake can still get its neutral cue. The app reports microphone and server state separately.

33.1 already implements an armed wake cue and tap-to-speak in the private Android build. Its physical exit is open. This document adds reliability work and brings forward the availability part of 33.3. It does **not** declare 33.2 hands-free turns or 33.4 Windows voice complete. The letters below describe reviewable changes, leaving those numbers intact.

## Inputs and boundaries

Read the [standards](STANDARDS.md), [current state](CURRENT-STATE.md), [status](STATUS.md), [voice guide](../docs/PRIVATE-VOICE-CONVERSATIONS.md), [Android rules](../apps/android/AGENTS.md) and the original 33 acceptance cases. Use the actual schema head, API export, encrypted Android journal and session rotation as the baseline. At review the database head is `0022` and the archive format is v8. Use synthetic accounts on disposable PostgreSQL and separate validation application IDs. Installing or changing a host and testing a personal phone require their own later execution scope.

Keep one server worker, the existing request fingerprint, owner lock order, streaming cancellation semantics and access checks. No new inference, automatic transcript submission, remote microphone, wake-word training or queue in A–D. A can land alone. B and C share the network error contract. D measures the resulting behavior.

## A. Remove the lifetime limits first

**Implementation contract.** Keep the existing `requests`, `stream_attempts`,
`stream_events`, `events`, `sources`, `source_versions`, `voice_inputs` and
`long_voice_inputs` schema. No added columns, routes, payload fields or prompt
versions. All three authenticated POSTs under `/v1/conversations/{conversation_id}/`
(`stream-requests`, `voice-requests`, `long-voice-requests`) return the existing
202 stream status. The ninth registered attempt on a single request returns 413
`stream_history_limit`. Earlier servers can also report `voice_history_limit` or
`long_voice_history_limit`. Preserve the pending content for review. A failed
database allocation returns 503 `database_not_ready` without partial registration.
The existing GET status and input routes keep their original owner checks.
Host diagnostics expose only snapshot time, encrypted archive bytes, change
since the last verified pair and the payload ceiling. The snapshot is a
verified backup point, not evidence of a completed restore rehearsal.

Tests include the three 1,001 crossings, real TCP restart, ninth attempt,
SQLite pager exhaustion, backup boundary, receipt growth and Android history
error wording. Record timing as a diagnostic. Query shape is the regression
guard because machine load makes a fixed millisecond threshold unreliable.

| Change surface | Planned change | Invariant to prove |
|---|---|---|
| [streaming.py](../src/ada/streaming.py#L61), [stream_models.py](../src/ada/stream_models.py), [service.py](../src/ada/service.py#L340) | Remove `MAX_OWNER_ATTEMPTS = 1000`, the owner-wide count query and its rejection branch. Retain the per-request check and transactional registration. | One owner can create new request IDs indefinitely while resources are available. Attempt 9 on a single ID still hits the existing eight-attempt guard. |
| [voice.py](../src/ada/voice.py#L28), [long_voice.py](../src/ada/long_voice.py#L176) | Remove `MAX_VOICE_INPUTS` and the separate literal `count >= 1000` with their owner counts. Keep duplicate binding, validation, authorization, epoch checks where supported and locking. | Reviewed short and long inputs 1,001 work independently. Neither path can evade transcript limits or relabel evidence. |
| [stream_api.py](../src/ada/stream_api.py), [voice_api.py](../src/ada/voice_api.py), Android `data/AdaApi.kt` and `ui/ChatViewModel.kt` | Keep current routes, status lookup, ID conflicts and compatibility with older servers. Explain request retry exhaustion separately from legacy voice limits. | No suggestion to erase history. Distinct UI for interrupted, running, rejected and completed turns. An old server remains understandable. |

**Retention.** A completed or running duplicate already returns current status. Each registered attempt, including a failed one, counts only toward its own request limit. A cursor can expire after 24 hours from completion or fall behind the last 256 events during a stream. Neither rule makes the attempt disposable. Removing the checks needs no data purge, schema change or reset. Preserve the final reply, request, evidence, attempt, cancellation receipt and current replay behavior. Never edit released migrations.

**Storage is a separate problem.** Report aggregate growth and last successful restore point in existing host diagnostics. Exercise backups approaching the current 256 MiB payload boundary before extended use. If a backup cannot be created, display the failure and retain the last good copy. Track bytes and usable disk space, not message totals. Reject a new allocation cleanly on actual space exhaustion and roll back the reservation. Never silently evict transcripts or disable reading. If storage needs it, propose a separate bounded cleanup of already-expired terminal event payloads after proving status, cursor behavior, replay, backup and deletion invariants. It is independent of removing the checks.

**Future regression suite.** Replace the rejection expectations in [test_streaming.py](../tests/test_streaming.py#L414) and [test_voice.py](../tests/test_voice.py#L218). Preserve the unrelated assertions in those tests. Extend [stream HTTP](../tests/test_stream_http.py), [long voice](../tests/test_long_voice.py) and [long voice recovery](../tests/test_long_voice_recovery.py). Seed valid relational fixtures just below each threshold, then use real request handlers and a deterministic local test provider for 999, 1,000, 1,001 and later. Test mixed voice and text on one owner and an independent second owner. Include the following cases.

- A retry after failure registers once. Concurrent duplicate submissions, stale content with a reused ID and a restarted process never generate a second completed reply. Replay request 1 after request 1,001 and compare bytes and evidence links.
- At the cursor boundary verify normal resumption, then the existing expired-cursor response and final status retrieval. Test superseded attempts, cancellation while writing, a real disk-write failure fixture and transaction rollback.
- Confirm no owner-wide history scan in normal registration. Compare registration latency on small and large fixtures. Keep transport size, per-request attempts, timeouts, concurrency, rate protection and authorization intact.

**A exits** when all three crossings and legacy replay pass on an isolated database and HTTP client. This is the smallest useful implementation ticket. It can proceed independently of any model or phone benchmark.

## B. Survive an offline launch without reusing a login secret

**Client contract.** No change to tables, prompts or public API messages.
`GET /health/ready` remains credential-free. Only the local HTTP client can
classify a refresh as unsent, using probe failure or a proven failure before
request headers. A remote error code cannot assert non-delivery. Send one
`POST /v1/auth/refresh` with the current refresh token. A 401 revokes access.
After dispatch, an inconclusive result or failed `GET /v1/me` requires sign-in.
Never retry from the encrypted pending marker. Reset it only by comparing
the same stored credential. A new version of the Android encrypted session
may retain a scoped unsent typed draft. Match owner, server, epoch, scope
and conversation after authentication before display. Never auto-submit.

Verify with `PasswordRefreshCoordinatorTest` (real HTTP probe vs lost reply),
`SecureSessionStoreTest` (encrypted draft, rotation and epoch), `ChatViewModelTest`
(offline Retry and stale reconnect), and `tests/test_password_sessions.py`
(server rotation, revocation and expiry).

Today [PasswordRefreshCoordinator.kt](../apps/android/app/src/main/java/dev/ada/assistant/data/PasswordRefreshCoordinator.kt#L46) writes an uncertain-outcome marker before rotating. Reusing a spent credential can revoke the family in [passwords.py](../src/ada/passwords.py#L210). Preserve the single rotation shared by UI and service, owner, origin, epoch and session checks, and compare-and-replace on encrypted storage.

1. Return a valid matching cached grant when the existing checks permit. Where rotation is needed and connectivity is uncertain, reuse the bounded, credential-free readiness probe in [ServerProfiles.kt](../apps/android/app/src/main/java/dev/ada/assistant/data/ServerProfiles.kt#L95) against the pinned origin. Skip rotation while offline. An OK probe is neither authentication nor proof the next call arrived.
2. Inside the rotation lock re-read the same credential and persist the pending marker **before** sending the one-shot request. Extend the transport result in [AdaApi.kt](../apps/android/app/src/main/java/dev/ada/assistant/data/AdaApi.kt#L326) to distinguish proven pre-dispatch failure, uncertain delivery, server rejection and verified success. No automatic retry or redirect of a refresh secret.
3. Clear only this operation's marker on proof no refresh was dispatched and the stored identity and generation still match. An ambiguous timeout, process death, lost response, failed save or failed post-rotation identity check remains blocked. Ask for sign-in when necessary. Never infer non-delivery from a generic network exception. A TLS or identity mismatch blocks the connection.
4. Verify the replacement through the existing current-user call. Persist it atomically before making it available. A late response cannot restore a logged-out account. Preserve a recoverable encrypted draft separately from authorization. Distinguish **Offline**, **Server starting**, **Sign in again** and **Connection cannot be verified** in `ChatViewModel.kt` and `ChatApp.kt`. Offer bounded backoff, network-change recovery and manual Retry. No persistent rapid polling.

**Test and exit.** Extend `PasswordRefreshCoordinatorTest`, `SecureSessionStoreTest`, `ChatViewModelTest` and [password session tests](../tests/test_password_sessions.py). Cover offline cold launch and restart, outage between probe and send, lost response after server rotation, concurrent UI and wake, idle/absolute expiry, logout, account switch, stale epoch, bad certificate and storage failure. A sleeping laptop before dispatch must recover without a password for an otherwise valid session. Ambiguous delivery must never reuse a token. This checkpoint changes client behavior only. If transport cannot prove non-dispatch, keep the pending state.

## C. Separate local wake permission from private server access

**Client contract.** No database or server API changes. A second, default-off
switch permits local cues on the validation app. Store only a device preference.
Keep the active lease, identity, session family, scope, epoch, conversation and
suspension in process memory. Only a fresh signed-in foreground arm may start a
listener. Read `/health/ready`, `/v1/me` and `/v1/conversations/{conversation_id}`
through the existing client. Use 33 B rotation only when needed. On 401, 403,
404, certificate failure, uncertain rotation or mismatch, revoke that lease.
Offline cues may survive access expiry but no server grant survives an outage.
Use fresh checks on reconnect. Preserve the 30-second online revocation check
because the existing remote sign-out test has a 40-second deadline. Back off
offline checks separately. Stop clears the always-listen switch.

Tests — `WakeSessionMaintainerTest`, `WakeAuthorityTest`, `WakeArmPolicyTest`,
`WakeRetryPolicyTest`, `VoiceControllerTest`, `VoiceAudioCoordinatorTest` and
the existing `SharedWakeSessionHttpTest` on a validation emulator.

The [maintainer](../apps/android/app/src/main/java/dev/ada/assistant/audio/WakeSessionMaintainer.kt#L8), [service](../apps/android/app/src/main/java/dev/ada/assistant/audio/HelloAdaService.kt#L94) and [authority](../apps/android/app/src/main/java/dev/ada/assistant/audio/WakeAuthority.kt#L12) currently couple listening to a renewable grant. A null verification can stop listening. Changing the poll interval alone leaves grant expiry and the service's CPU lease unresolved.

| State | Microphone and cue | Private operations |
|---|---|---|
| Off, signed out, revoked, wrong owner or permission removed | Stop, release hardware and clear grants. A reboot can post the existing re-arm notice. | Deny and cancel stale work. |
| Explicitly armed, verified | Existing visible foreground listener. Pause for recording, playback, calls and audio conflicts. | Existing authenticated tap flow. A wake alone sends nothing. |
| Previously armed, network unavailable | Continue only local keyword detection under a separate visible, revocable device permission. Show **Listening locally · Server offline**. Lock permits a generic vibration or cue only. | Suspend server access immediately. No private greeting, upload, refresh loop, transcript queue or cached reply disclosure. |
| Back online | Retry with bounded backoff and jitter, preferably on connectivity change or real use. Recheck session, owner, epoch, conversation, scope and current arm generation. | Restore only on fresh verification. Rejection revokes. A stale callback cannot restart a stopped mic. |

Leave local wake optional. Remote sign-out cannot be learned while offline. Local Stop, sign-out, permission loss and a local account change take effect immediately. Make this offline behavior explicit when arming. The present foreground notification and mic indicator stay visible. Bound and measure any CPU wake lock independently of network success. Use Android's [foreground service rules](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start) and [Doze behavior](https://developer.android.com/training/monitoring-device-state/doze-standby). Never promise that a killed process can silently restart microphone capture.

**33.3 availability.** Reuse the Phase 26 supervisor, restore and AC power procedures. Future documentation should distinguish a signed-in Windows session on AC, locked desktop, lid policy, sleep, network loss, database startup and provider failure. Include reversible setup, how to restore previous power settings, failure indicators and the offline banner. No automatic power or security changes.

**Tests.** Add maintainer tests for network loss versus revocation, session expiry while offline, stale callbacks, re-arm races and reconnect without duplicate submission. Extend `WakeAuthorityTest`, `WakeRetryPolicyTest`, `WakeArmPolicyTest`, `VoiceAudioCoordinatorTest` and `VoiceControllerTest`. Retain finite retries for real microphone faults. Simulate a call, lost audio route, listener pause and app lifecycle changes while offline. Repeat across core and private voice variants.

## D. Device acceptance and handoff

- Close the outstanding validation-ID UI checks from [STATUS](STATUS.md), including `VoiceUiHttpTest` and the voice controls. Verify tap start and stop, long press, app swipe, switch conversation, sign-out, reboot notice and user re-arm, headset disconnect, call recovery and playback pause. A locked screen never shows private words.
- Compare matched eight-hour runs on the target Android phone with wake off and on, screen mostly off, same connection and normal power policy. Include an hour with the laptop unreachable while armed, longer than the normal access token window. Check before, during and after on Wi-Fi and mobile data. A genuine session expiry still requires authentication. Record extra battery percentage points per hour, temperature, wake lock time, retries, false activations and service deaths. Proposed initial gate is at most **one extra percentage point per hour**, no silent disarm, no leak and no double send. Repeat a marginal result. Record any user-selected battery exception separately.
- Establish the wake baseline now. Use five settings with 20 held-out calls each, balanced between pauses and immediate commands. Include quiet near-field, distance, competing speech, pocket and outdoors. Separately measure at least 24 hours of ordinary non-keyword exposure, counting accidental activations without saving ambient speech. Report counts, exposure and confidence intervals. Tuning and a private training set belong to Phase 38. A small sample cannot prove all-day reliability.
- On a disposable server seeded beyond all three former limits, send and reopen text and both reviewed voice types from the real phone. Restart server and app, recheck an early answer and observe the offline banner without losing the draft. Stop the foreground listener from its notification.

**Close A, B, C and D separately.** D gates 33.2 activation. A failed battery or hardware trial leaves manual input available and does not block the text coaching pilot. Defer 33.2 to Phase 38 for explicit speech provenance and private display. Defer 33.4 until that contract exists. No change here authorizes automatic private playback. If a new client proves unreliable, disable offline listening and keep tap-to-speak. Retain the removal of lifetime caps when reverting unrelated changes.

### D validation contract

No data, prompt or API change. All seven emulator scripts now require
an explicit serial, a booted virtual device and a separate validation
package. Verify its metadata and binary manifest before installation.
The static and fixture-based install guard checks are in
`tests/test_android_validation_guards.py`. Exercise `VoiceUiHttpTest`,
`AmbientUiHttpTest`, `DesignGapsUiTest`, `VoicePermissionDialogTest` and
`SharedWakeSessionHttpTest` with the required validation bundles, followed by
the independent physical checklist. An unavailable emulator does not justify
using a connected physical device. Keep unverified features off.
