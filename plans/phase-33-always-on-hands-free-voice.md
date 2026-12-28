# Phase 33 — always-on Hello Ada and hands-free voice

Status: **33.1 implemented locally (2026-12-14); 33.2–33.4 planned.** See STATUS/WORKLOG for
the checks actually run. Planning these checkpoints does not authorize building them.

## Goal

The owner wants ADA listening for "Hello Ada" all day on the S24 FE and the laptop, so that
a wake on an unlocked device takes a request, sends it and speaks the reply without tapping.
A locked phone still only buzzes and shows a notification until it is unlocked.

## Prerequisites

- Phase 32 Hello Ada service, process-wide audio coordinator, shared session renewal and
  long reviewed voice (`ada-long-reviewed-voice-v1`, schema 0022). PersonalVoice build with
  the pinned sherpa-onnx runtime and verified local speech files.
- Phase 26 logon supervisor and AC-awake scripts (for 33.3).

## Decisions (owner, 2026-12-09 and 2026-12-14)

- Unlocked wake → full hands-free turn. Locked wake → buzz + notification only.
- Hands-free turns send when speech ends, with no review step. Manual recordings still land
  in the composer for edit and Send.
- The hold-to-talk gesture is removed. One tap starts/stops; long-press opens Voice controls.
- Hands-free turns are recorded honestly as **spoken, not reviewed** (33.2), not as an
  explicit endorsement.
- Hands-free talk goes into the conversation the owner last had open.
- Laptop: always-up server setup **and** a desktop Hello Ada tray app.
- Keep the one-tap mic. Ask for "Display over other apps" in 33.2 with a heads-up
  notification fallback.

## 33.1 — wake stays armed; tap-to-speak (implemented)

Interfaces and behavior:
- `VoiceAudioCoordinator`: capture/playback own audio exclusively; the wake is a separate
  registration (`registerWake`/`unregisterWake`/`wakeMayListen`). An owner pauses the wake
  before opening audio; the last owner's release resumes it. The wake never pre-empts.
- `HelloAdaService`: "armed" (service + in-memory `WakeAuthority` grant) is separate from
  "mic open". Paused → mic closed, waits; resumes after a short settle delay. Route change,
  silenced client, mic mute or read error → retry with 1/2/4/8 s backoff; the fifth
  consecutive failure stops with a visible notification (`WakeRetryPolicy`; 30 s of clean
  listening resets the count). Permission removal stops it. Swipe-away no longer revokes
  (`stopWithTask="false"`). A re-arm with a new lease replaces the old one in place.
- `WakePreference`: one non-secret boolean "Always listen for Hello Ada".
- `BootReceiver` (`BOOT_COMPLETED`, `MY_PACKAGE_REPLACED`): posts "Tap to turn Hello Ada back on";
  it never starts the microphone (Android 14+ forbids it, and arming needs an owner check).
- Auto re-arm (`WakeArmPolicy`): with the switch on, while ADA is resumed with a verified
  conversation open, models installed, permissions granted, no live grant and no pending
  request/capture/model work, arm once per resume/conversation/model-work completion through
  the existing `armHelloAda` owner check. A conversation switch still revokes the old grant.
- Voice controls: one switch replaces Arm/Stop; battery "Unrestricted" hint when the app is
  battery-optimized.
- `MicButton`: single `combinedClickable`; tap = start/stop, long-press = controls. A tap that
  cannot start opens controls with the specific reason (`VoiceController.recordingBlocked`).

Unchanged: no audio leaves the phone; the wake cue is nonprivate; no turn is sent by a wake;
encrypted drafts, pending journal, request IDs, session renewal and lineage are unchanged.

Failures covered: playback/capture during listening, handoff between owners, registration while
busy, stale releases/unregisters, repeated mic faults, permission removal, stale stop after re-arm.

Tests: `VoiceAudioCoordinatorTest`, `WakeRetryPolicyTest`, `WakeArmPolicyTest`, tap/blocked-reason
cases in `VoiceControllerTest`/`ChatViewModelTest`, instrumented tap/long-press in
`VoiceUiHttpTest` and the controls-opening UI tests.

Exit criteria (device, owner-run): S24 FE armed 8 h with measured battery drain; recording and
playback pause then resume the wake; headphones and a call mid-listen recover; swipe-away keeps
it armed; reboot notification re-arms; conversation switch re-arms; tap/long-press behave.
**The battery measurement gates 33.2.**

## 33.2 — hands-free turn (planned)

Server (`src/ada/long_voice.py`, additive, no migration):
- `LongVoiceFields.review: Literal["approve", "hands_free"]`. For `hands_free`, require
  `reviewed_text == transcript.original_text`, context covering the whole text and ≤ 4000
  characters. Store `review_mode` in the existing JSON `payload` and the binding hash; old rows
  read as `approve`.
- `LongVoiceOutput.reviewed_origin: Literal["user_reviewed", "spoken_unreviewed"]`.
- Capability `hands_free_voice = "ada-hands-free-voice-v1"`; regenerate OpenAPI; pytest incl.
  PostgreSQL fixtures (idempotency, epoch change, mismatched text, replay of old rows).

Android:
- On wake, check `KeyguardManager.isKeyguardLocked`; locked → today's cue only.
- Unlocked → wake event (SharedFlow). If ADA is not on screen, bring it forward when "Display
  over other apps" is granted, else a high-importance "Hello Ada heard · tap to talk" notification.
  `MainActivity` handles the hands-free intent and reports visibility.
- `VoiceController.startHandsFree()`: continuous local engine; stop ~1.8 s after the last new
  partial text or ~8 s with no words; drop results under 2 words; send through `submitLongVoice`
  with `review="hands_free"`; speak the completed reply even with Conversation mode off.
- Start chime; Listening / Sending / Speaking strip with Cancel; lineage label
  "Spoken hands-free · not reviewed". Leaving the screen, a call or Cancel ends the turn.
- Docs: `PRIVATE-VOICE-CONVERSATIONS.md`, `ARCHITECTURE.md`, `apps/android/AGENTS.md` voice rule.

Failures: false wake (chime, Cancel, short-transcript drop), locked device, server offline,
401 mid-turn, epoch change, mic taken by a call, reply never completes.

## 33.3 — laptop always-up setup and server-offline banner (planned)

- Doc-only guide in `docs/ALWAYS-ON-OPERATIONS.md`: Docker Desktop and Ollama at sign-in;
  `scripts/install-host-operations.ps1 -Config <file> -Mode Plan`, then `-Mode Install`;
  `scripts/host-power.ps1 -Snapshot <file> -Action Snapshot`, then `-Action ApplyAcAwake`
  (optional `-IncludeLid`), `-Action Restore` to undo. Works only while signed in and on AC.
- Android "Server offline" banner from connection/health failures, so a sleeping laptop is not
  mistaken for a voice fault.

## 33.4 — desktop Hello Ada tray app (planned; depends on 33.2)

- `apps/desktop-voice/`, Python 3.12, its own lockfile and tests.
- Pinned sherpa-onnx 1.13.8 with the same verified wake/ASR/Kokoro models
  (`scripts/prepare_private_voice.py`) so transcripts pass the long-voice validators.
- HTTPS password sign-in; refresh material only in Windows Credential Manager (`keyring`);
  access in memory. Never connects to Ollama or PostgreSQL.
- Same flow as the phone via `review="hands_free"`; pauses while the Windows session is locked.
- Starts at logon through Task Scheduler; tray: Pause listening, Open dashboard, Quit.

## Not in scope

Pre-sign-in Windows service, "stop" barge-in during playback, a single standard Android build
with voice, documentation archiving. Recorded as later candidates only.
