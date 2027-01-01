# Explicit Android voice input and reply playback

2026-10-24 follow-up: [Phase32 private voice conversations](PRIVATE-VOICE-CONVERSATIONS.md)
adds optional pinned native capture/voices/wake evaluation, long reviewed lineage
and shared session renewal. Ordinary builds retain platform speech. Its actual
checks and open wake/license/resource gates are recorded in STATUS/WORKLOG;
earlier descriptions below retain their original milestone boundaries.

If recording still ends on pauses, inspect **Recording mode** in Voice controls.
Ordinary builds use Android short recognition; continuous capture requires the
prepared native evaluation build, installed files, supporting server and enabled
Long-form local recording. See [troubleshooting](PRIVATE-VOICE-CONVERSATIONS.md#why-recording-may-still-stop-in-your-current-app).
The normal installed app has not been upgraded by this development work.

Phase 17 adds optional push-to-talk and reply playback. Text chat, source access,
ownership, prompts, factual memory and tool approvals keep their existing rules.
The default recognition language is **English (en-US)**. The S24 FE/Android 16
is the intended phone; its installed en-US engine and basic quiet/offline audio
were observed in the physical audit below. Hardening and remaining target checks
are tracked in Phase 17-A. No background listening, wake word, voice cloning,
emotion inference or external transcription service is configured.

## Engine choice and support

Input uses **Android on-device SpeechRecognizer only**, through
`createOnDeviceSpeechRecognizer` on API 31+. There is no generic system recognizer
or network fallback. API 26–30 continue to support text and eligible offline TTS;
voice input explains that Android 12+ is required. Hardware and installed engine
availability are checked. On API 33+, `checkRecognitionSupport` must report the
selected tag among installed on-device languages before recording begins. On
API 31–32, language support is established by the on-device recognition result
or its sanitized language error. ADA never triggers a model download. Install an
appropriate language through the device's speech settings if it is missing.

This choice avoids uploading audio or adding an ASR server, model dependency,
GPU admission queue or external provider account. It depends on the phone's
installed recognition service; accuracy, resource use and battery consumption
are not established by the API availability check. There is no application-level
guarantee that every Android device has an offline engine or English pack.

Primary sources used for the implementation decision:

- [SpeechRecognizer](https://developer.android.com/reference/android/speech/SpeechRecognizer): on-device factory/availability from API 31, support checks from API 33, main-thread use and destroy lifecycle.
- [RecognitionSupport](https://developer.android.com/reference/android/speech/RecognitionSupport): installed on-device language list.
- [RecognizerIntent](https://developer.android.com/reference/android/speech/RecognizerIntent): selected language and recognition options.
- [TextToSpeech](https://developer.android.com/reference/android/speech/tts/TextToSpeech) and [Voice](https://developer.android.com/reference/android/speech/tts/Voice): voice installation/network requirements and bounded utterances.
- [AudioManager noisy-output broadcast](https://developer.android.com/reference/android/media/AudioManager#ACTION_AUDIO_BECOMING_NOISY): stop before audio becomes audible on a different output.
- [Audio focus](https://developer.android.com/media/optimize/audio-focus): foreground restrictions and interruption behavior.

## Record, review and send

Phase 33.1 replaces the earlier tap-for-controls/hold-to-record gesture (app26):
**tap the microphone to start recording and tap it again to stop; long-press opens
Voice controls**, where **Record voice** is also available. One gesture handler
serves touch, keyboard and TalkBack alike. While permission, language checking or
the final transcript is in progress, a tap is ignored. If recording cannot start
(an unsent or other-conversation voice draft, a pending reply, no conversation),
Voice controls open with the reason instead of doing nothing. Recognition language
accepts a tag such as `en-US`; installed support is checked. Microphone permission
is requested only at an explicit recording action, never at startup/connection.
Denial leaves text available; permanent denial offers Android settings.

Partial results, when provided by the installed on-device engine, appear in the
ordinary message field. They are bounded, provisional, memory-only and cannot
send. The final result becomes an encrypted voice draft in that same editor.
Existing typed text is prepended without changing the original ASR record;
discard preserves the typed draft. An over-limit combined draft must be shortened.
Android short recording may finalize on silence before you tap Stop.

Recording displays duration and supports **Stop recording**/**Discard recording**
in controls; tapping the recording microphone also stops it. Discard abandons the
active capture; late callbacks from a discarded attempt cannot affect a later one.
Capture stops at 60 seconds; setup and final recognition each have a 15-second
deadline. Leaving the conversation, pausing the activity, changing identity,
losing audio focus or changing an audio device cancels capture. Late callbacks
cannot repopulate an old conversation/account. Nothing records in the background.

Final words retain their separate **generated transcript** identity, with the
original displayed on demand. Edit in the normal message field; **Send** is the
explicit approval of exactly those words. It saves the approved voice draft,
then the exact pending payload before HTTP, without a plain-text-route fallback.
The advanced controls still offer **Reviewed wording**, an approval checkbox and
**Send reviewed voice**. Editing invalidates earlier approval. Invalid/rejected
input returns to an unapproved editable voice draft. Typed text included by this
recording is cleared only after its exact pending input is saved; discarding or
storage failure preserves the typed draft.

Physical gesture handling explicitly distinguishes Up from cancellation while
retaining native keyboard/accessibility actions; see
[Android gesture guidance](https://developer.android.com/develop/ui/compose/touch-input/pointer-input/understand-gestures).

The Keystore-backed, no-backup journal v10 binds draft, original text, edited text
and approval to normalized server, verified owner, conversation and scope. A
single atomic write consumes the approved draft and reserves the exact pending
voice payload/UUID before HTTP POST. Versions 1–9 remain readable. Draft recovery
requires verified identity and does not send; pending recovery only reads the
original server request. Explicit retry uses that exact ID, original transcript,
wording/options and frozen server context. Duplicate taps cannot allocate another
turn. Storage failure blocks sending. A draft whose save is interrupted is hidden
until the saved state is checked on resume, rather than claimed successfully discarded.
A saved draft in another conversation blocks new capture and offers Open saved
voice draft or explicit local discard; draft recovery finishes before recording
can start.

## Provenance, privacy and retention

The app does not retain audio files or buffers, provide an audio URI, or upload
audio. Android's selected on-device service handles microphone buffers; ADA
cancels/destroys the recognizer at completion/discard/interruption. ADA cannot
attest the service's internal buffer erasure or its implementation. There is no
app audio retention option or server audio hash. Recognition confidence is not
treated as truth or approval.

Server metadata is explicitly **client reported**: engine kind `android_on_device`,
Android platform release/API level, selected language and client-measured duration.
It does not attest the service's binary version, identify an audio recording, or
prove what was spoken. Original ASR text has origin `asr_generated` and trust
`generated_interpretation`; it is stored separately from evidence candidates and
model context. Only the explicitly approved wording becomes the ordinary
`user_explicit` event/source version, with `user_reviewed` lineage linking it to
the original transcript. Approval establishes an endorsement, not factual truth.
No claim or proposal is created automatically by recording or reviewing.

Migration **0014** adds immutable owner/request/conversation/scope-bound
`voice_inputs`, with exact transcript ID and content hashes and a foreign-key link
to the endorsed event/source version. Migrations 0001–0013 and old snapshots remain
unchanged. A populated voice history cannot be downgraded; lower history guards
also run before any voice-table DDL. Intended application installation is pending;
the configured database was read as **0005** during this phase and was not changed.

Reviewed short and long inputs have **no lifetime count limit**. Short input
remains bounded at 4,000 Unicode code points and 1–60,000 milliseconds.
Long input retains its own segment, duration and review requirements.
Both share the eight-attempt guard for one request ID. A legacy
`voice_history_limit` or `long_voice_history_limit` response means the server
requires an update. Preserve the separate review draft. Clearing history is
unnecessary. Submitted transcripts remain part of private request lineage.

**Discard voice draft** deletes the local encrypted review draft. Logout or an
account change clears local private state. These actions do not delete a
submitted request or its server lineage. Keep retained transcript text under the
same private database/backup controls as chat evidence. Nothing private is logged.

## Compatible HTTP contract

All routes require the authenticated owner. Foreign private resources remain 404
even for a granted administrator. Client owner/scope/trust/audio fields are not
accepted as authorization or provenance overrides.

| Route | Behavior |
|---|---|
| `POST /v1/conversations/{conversation_id}/voice-requests` | 202 `StreamStatusOutput`; normal chat fields plus required `review: "approve"` and typed `transcript`. |
| `GET /v1/requests/{request_id}/voice-input` | Owned `VoiceLineageOutput` with original and reviewed text/hashes, trust/origin, endorsed source version and explicit absent audio. |
| `GET /v1/conversations/{conversation_id}/voice-inputs` | Owned lineage list, default 25, maximum 50, offset bounded at 100,000. |

The transcript carries `transcript_id`, `engine_id`, `engine_version`, `language`,
`duration_ms` and `original_text`. Unknown fields, unapproved input, external
engine identifiers and audio payloads are rejected before reservation. Voice
fingerprints bind both the old content/options fingerprint and the exact original
metadata. Changed approval wording, metadata or transcript ID conflicts, including
completed replay. A transcript ID cannot be submitted under another request ID.
The unreviewed original record is never used as chat input; only the explicitly
approved wording is submitted, including when the user approves it unchanged. Existing GET/stream/cancel routes and
the Phase 16 retry/capacity/publication rules are reused.

Capabilities add optional `voice_input: "ada-reviewed-voice-v1"` when streaming is
supported, otherwise `"unsupported"`, and `voice_audio_uploads: false`. Older
clients/server payloads keep their defaults. No existing route, required field,
legacy request enum, plain-text fingerprint, citation mapping or prompt changes.

## Optional reply playback

**Read reply** loads an owned completed canonical response afresh; provisional
stream text, original ASR records, raw source cards, tool/debug payloads and hidden reasoning are not
playback input. Code fences, reasoning blocks, links/URLs and citation labels are
removed from the plain spoken rendering. Up to 12,000 characters are split into
bounded utterances without splitting supplementary Unicode. The full reply and
source cards remain available visually and through accessibility.

Only installed TTS voices reporting no network requirement are offered. Select
voice and speed (0.75×, 1×, 1.25×, 1.5×). Playback requests transient foreground
audio focus. Since 2027-01-01 a notification sound no longer stops playback or recording. A full or
transient focus loss, audio-device connection changes or noisy-output broadcasts,
leaving chat or backgrounding
stop it without automatic resume. **Stop playback** affects only local playback;
**Stop generation** remains the explicit owned Phase 16 server operation. Starting
recording stops playback. Missing TTS voices leave text chat fully usable.

## Verification boundary

Backend tests use actual HTTP responses on migrated SQLite and PostgreSQL, with
synthetic input. Android unit tests cover review/journal failure paths and audio
controller transitions. Emulator HTTP/Keystore/UI/restart tests inject explicitly
synthetic capture/playback adapters; they do not establish recognition quality,
real offline audio processing, focus behavior of an installed speech engine,
speaker/headset behavior, latency, CPU/RAM or battery use on the phone.

Run `apps/android/scripts/verify-voice-emulator.ps1` on a disposable emulator;
`-UiOnly` selects the focused voice UI tests. It uses a loopback fixture server and
ephemeral app-private credentials. Staged draft and pending-request tests use
actual adb force-stop, then production cold recovery with no automatic submission.
Exact checks, earlier failures, skips and final outcomes are preserved in
[STATUS](../plans/STATUS.md) and [WORKLOG](../plans/WORKLOG.md).

Remaining target checks: S24 FE/Android 16 engine and installed en-US pack;
permission denial/permanent denial/revocation through Android dialogs; microphone
samples in quiet/noisy conditions and corrections; offline/airplane-mode ASR and
TTS; hardware focus/call/headset/Bluetooth/route interruptions; real speaker
voices/speeds; background/process interruption; API 26/31/33 compatibility;
TalkBack/keyboard/font zoom; release HTTPS; repeated-use resource/battery and
retention/installation review. Record actual measurements and misrecognitions.
Stop at Phase 17; no later phase or deployment is included.

## Physical audit update — 2026-10-13 UTC

The S24 FE/Android16 now reports installed on-device en-US and eligible offline
TTS voices. Two controlled quiet samples, including airplane mode with Wi-Fi/data
off, matched all eight expected words. Native speaker rates and explicit/background
stopping, reviewed HTTP lineage, recovery and font150% checks are recorded in
[STATUS](../plans/STATUS.md). This small sample is not representative accuracy.

Actual first-grant and denial dialogs exposed a recording-intent lifecycle defect.
A separate foreground focus holder received OS focus, but the isolated native
playback interruption callback was absent. Background playback stopping passed
separately; audible/call focus behavior and root cause remain unresolved.
[Phase 17-A](../plans/version1_plan/phase-17-a-s24-fe-validation-and-hardening.md) records planned
hardening and all remaining gates. The behavior described earlier is the intended
implemented contract; these target failures prevent a readiness claim. No product
fix, application migration or deployment was performed by this audit.

### Optional laptop path, Phase 37

[Reviewed laptop dictation and public sentence playback](LAPTOP-SPEECH.md) have distinct opt-ins. The speech API accepts temporary audio only through its private ingress, then discards it. Existing Android-only transcript and long-input contracts are unchanged. A laptop interpretation is separate from a chat message until the owner approves text into the composer and sends it.

## Offline essentials (Phase 38 C)

Use Add or message options → Offline question or timer in a verified chat. Save one typed question on this device, even after a network interruption. The separate draft editor excludes action requests, obvious Google content and approvals. It never saves sound or invokes tools. Avoid pasting private third-party data here. A cold app start must verify the same account before exposing protected drafts. A general timer is also accessible from the offline sign-in banner.

The v22 encrypted journal stores the normalized server, owner, device identifier, scope, conversation, epoch, question, creation and expiry times and request ID. It never extends the 24-hour window on edit. Changing words gives the draft a new ID. Sign-out or an identity or epoch change drops the draft. An expired draft is removed on the next foreground check. The ADA timer uses elapsed time and lasts only while the view is retained. No background delivery, exact alarm, notification or wake lock is added. The [Android clock request](https://developer.android.com/guide/components/intents-common#create-a-timer) requests visible UI and sends only the selected duration after a separate approval. Some handlers may start it immediately. Verify in that app. ADA cannot certify the result.

Review the saved question in its chat, then Send. ADA checks account, epoch, scope and request status. An existing reply is recovered. Only a verified missing ID can lead to an initial submission. Encrypted promotion to pending is atomic. After that point ordinary pending-request recovery applies, including checking the same ID after a timeout. An unsent editor buffer is still separate from a selected draft.
