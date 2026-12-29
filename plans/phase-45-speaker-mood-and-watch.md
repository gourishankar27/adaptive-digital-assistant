# Phase 45 — Speaker privacy, correctable mood and optional watch signals

**Planned · Features 4, 5, 14, 17, 20, 22 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## What the owner can use

Start with an authenticated screen. Offer private speech only after a separate privacy check in an appropriate setting. Let the owner see and correct how ADA interpreted a voice tone. If supported, compare self-reports with locally derived, low-confidence watch observations. Each capability has its own off switch and can ship without the others.

Phase 36 supplies encrypted storage and tested removal. Phases 37–38 supply intentional speech and audio focus. Phase 41 governs any initiative. Phase 39 supplies Health Connect and a baseline without a dedicated watch app. Never require health access to use voice.

## A. Optional speaker verification

- Enroll explicitly on an authenticated, unlocked device. Record several clean samples across sessions, short phrases and typical routes. Use a small local embedding model compatible with a tested [speaker inference runtime](https://k2-fsa.github.io/sherpa/onnx/speaker-identification/index.html). Select an exact model only after reviewing its card, license, memory, latency and errors. Encrypt the template and version. Delete raw samples unless independently saved. Support reset, deletion and re-enrollment.
- Compare the current utterance to the enrolled owner only. Do not identify bystanders. A match can lower the likelihood of accidental disclosure, never create authentication or elevate access. [NIST identity guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) excludes voice comparison as a biometric authenticator within its scope. Use existing login and an [OS-backed prompt](https://developer.android.com/identity/sign-in/biometric-auth) for stronger re-verification.
- Require a valid current account, active owner request or explicit acceptance of a neutral opener, verified speaker, private setting and safe route. On uncertain identity, noise, replay suspicion, lock, shared audio or headset change, stop and offer the authenticated screen. No private spoken notification. Stop immediately on a privacy change.
- A dedicated lower-risk confirmation must reference one active, exact preview and be consumed once. Keep this path separate from ordinary unreviewed speech. Require a fresh authenticated session, owner match and a challenge tied to the operation. Phase 40 already supports a dedicated spoken yes for one visible, guest-free creation preview on an owned calendar during an authenticated unlocked session. Strengthen this path when verification is enabled. Never require private audio playback to use a screen preview. Sending to others, file changes, deletion, uncertain outcomes and higher-risk actions still require an authenticated tap. A recording can fool a voice check. If demonstration attacks succeed, withhold spoken confirmation and private playback.

## B. Mood in the owner's terms

Start with self-reported energy, tone preference and an optional correction. Compare speaking rate, pauses, pitch and energy to the owner's own recent baseline in a similar microphone context. Use only an active, authorized interaction. Ignore low-quality audio, competing speech, illness-related uncertainty and route changes. Words can outweigh a weak signal. A small classifier is optional and needs a separate model and licensing review. Never automatically score calls, strangers or recordings of other people.

Store a coarse estimate, confidence, provenance, quality flags and corrections with an expiry. A correction overrides future use, invalidates dependent summaries and never changes what the owner actually said. Use estimates to soften wording or offer a choice. Never infer a diagnosis, private life event, incapacity or work performance. Do not make an unsolicited claim about a person's feelings. Disable the estimate if it increases unwanted interruptions or cannot outperform simple self-report-based adaptation.

## C. Watch feasibility and private clips

Test [Samsung Health Sensor SDK data](https://developer.samsung.com/health/sensor/guide/data-specifications.html) and [access requirements](https://developer.samsung.com/health/sensor/faq.html) on the target watch. The documented continuous heart-rate stream includes inter-beat intervals at a reported 1 Hz update rate. That does not guarantee valid intervals on each sample or a direct, live stress score. Verify permissions, watch firmware, sensor quality flags and distribution eligibility. Do not promise the manufacturer's proprietary stress metric.

Begin with short, deliberately started, resting sessions. Reject invalid intervals, gaps, off-wrist data and high motion. Compare within-person trends against optional contemporaneous self-reports. Store only selected window summaries and uncertainty. Label any result as a non-medical estimate. Measure data loss, latency, battery and impact on watch use. The [Wear OS Data Layer](https://developer.android.com/training/wearables/data/overview) can route via cloud. For a strictly local path, test an authenticated paired [Bluetooth channel](https://developer.android.com/develop/connectivity/bluetooth/transfer-data) and queue locally or stop when disconnected. Retain synced Health Connect only if direct transport or sensor access fails.

**Personal recordings.** A dedicated recording UI previews the clip, date, intended trigger and destination before save. Encrypt, hash, back up and allow deletion. Schedule an opaque reminder through Phase 41. Never store a recording from ordinary conversation or synthesize the owner's voice. Playback is an explicit private action. Stop on lock or guest presence. Exclude playback from wake, enrollment, mood and confirmation pipelines.

## Validation and exit

Measure owner false rejects, non-owner false accepts and replay acceptance separately, with held-out days, noise and different microphones. Report denominators and uncertainty. Any test disclosure to the wrong listener blocks private speech. Compare several weeks of self-reports to simple features with a time-separated evaluation. Check that “wrong” changes the next response and linked trend. Test an invalid beat series, revoked watch permission, Bluetooth loss, local-only traffic, clipping, a deleted clip before a scheduled trigger and an older restored backup. Keep successful modules independent. Default fallback is protected text, explicit tone, no physiological claims and synced observations only.

## Implementation contract

Use authenticated /v1/scopes/{scope_id} with the existing scheduler owner lock, epoch, source revision and history erasure sequence. No new migration. Reuse 0024 history_records, history_keys and history_erasures, quarantine on restore. GET and PUT /personal/{source}/access use Access and Consent with version ada-personal-v1 and fixed retention. Each deployment switch and owner grant starts off. Speech payloads use the additional verified /speech/ transport of Phase 37 including the trusted proxy ingress and interactive principal. Keep bodies out of validation messages, logs and traces.

Writes use operation_id, expected_revision, expected_epoch, expected_sequence, explicit review, and where applicable an exact record ID and revision. Error contract is 401 invalid_token, 403 speech_transport, 404 scope_not_found or history_not_found, 409 source_disabled, source_revision_changed, personal_changed or history_operation_reused, 410 history_erased, 413 history_too_large, 422 validation or personal_invalid and 503 history_unavailable. No private information in errors. Use test_personal.py plus Android PersonalTest.

### A

ADA_SPEAKER_CHECK, speaker source. The run permits only named model downloads. No specific speaker weights are named, so test a fixed 16-band local acoustic embedding (bands-v1) without downloading a model. It is a comparison baseline only. Keep the existing protected screen if a replay can match. No positive authentication or private speech on synthetic evidence. When this protection is deployed, fail closed on the optional Phase 40 spoken method if replay resistance has not passed, preserving the exact tap.

GET /personal/speaker returns record_id, revision, samples, sessions, similar (nullable), replay_risk and private_audio. POST /speech/personal/speaker takes action enroll, compare or erase with model, route, sample (16 normalized integers), elapsed_ms, clean, foreground, unlocked, os_checked, private, live and review. Bind writes to the single template revision. Reject exact reused samples, poor captures, competing routes and stale clients. Require three samples in at least two sessions for comparison. Use encrypted speaker_template. No raw speech saved. Android uses an OS device prompt with a separate microphone action and a visible measured duration. Test unauthorized, cross-owner, no transport, simulated replay, erase, OS failure and guest risk. Test the event tap fallback independently.

### B

Separate self-report and estimation controls. Energy reports, optional quality-screened comparisons, expiry and corrections use encrypted energy_entry records. No ambient listening, diagnosis or automatic learning. Require a disabled deployment switch, a distinct tone grant and explicit confirmation per sample. Test same-route baseline, ambiguous data, refusal, corrections, expiry and trend invalidation. Specify exact input and output records before B.

### C

Review short resting windows on invented samples only. Enforce local-only transfer, reject invalid series, off-wrist, withdrawn permission, motion, gaps and link loss. Use synced Health Connect where the direct path cannot be verified. Use encrypted future_clip with integrity check, explicit separate opt-in, time-bound opaque outreach and deletion before playback. No ordinary speech reuse. Document exact limits and contract before C.

### B · exact interface

ADA_ENERGY_CHECKINS enables energy. ADA_VOICE_MOOD also requires trusted speech ingress and independently enables tone for synthetic validation only. Consent is distinct. GET /personal/energy/{source} lists a reviewed time-ordered EnergyPage. POST /personal/energy for owner reports and POST /speech/personal/tone for deliberate voice checks take Reviewed plus action add, correct or erase, optional level (low, steady, high), style (gentle, direct or neutral), and only on new tone submissions a signal (route, rate, pause, pitch, energy, live, clean, alone, well, stable, foreground, unlocked). No audio or words. Return items with record_id, revision, at, expires_at, level, confidence, origin, style and corrected status, totals, missing baseline and a short suggested reply. Exclude estimates from external actions. Reject user claims of certainty. A correction replaces the item with a new sealed version after tombstoning old material. Never overwrite owner words.

Limit to 64 active entries per source and scope. Expire after 28 days, remove expired envelopes on the next authorized visit. Keep signal measurements sealed. Rebuild low-confidence estimates, replies and trends from remaining active same-route windows on read. Clear ambiguous results. Tests in test_energy.py and PersonalTest include poor quality, changing microphones, grant separation, expiry, concurrent corrections, erasure and missing evidence. Keep weeks-long calibration and owner decision separate.

### C · exact interface

ADA_FUTURE_CLIPS and the personal clips grant are separate from speech analysis and require the trusted transport. GET /personal/clips lists ClipInfo (record_id, revision, created_at, due_at, duration_ms, quarantined). POST /speech/personal/clips takes Reviewed, action save, erase or play, foreground, unlocked, alone, os_checked, safe_route, optional due_at, pcm and digest. Enforce dedicated mono 16 kHz signed PCM16 little-endian, exactly two seconds, canonical base64 and SHA-256. A future_clip stores the approved recording and time in the existing history envelope. Limit to 32. Bind the digest and all changes to the operation. Return metadata only unless fresh manual play was explicitly requested. Tests in test_clips.py cover deletion, integrity, no duplicate response, lock/guest/replay checks and restoration.

Project the opaque ID into Phase 41 topic future on the first eligible inbox or delivery poll during the day following the owner-set instant. Recheck the source, avoid replay, never speak the clip or announcement automatically. Disable playback where speaker protection is deployed because of the failed replay demonstration. Independent, explicit owner playback requires a fresh OS check, protected foreground and a private headset. No scheduled capture. Invalidate on route change or loss of privacy. No audio in chat, prompts or logs.

Watch feasibility is a local JVM test boundary with a paired authenticated transport and a 60-second deliberate resting window. Accept one quality-marked batch per second with zero or more intervals. Reject missing or implausible observations, disconnect, motion, off-wrist, missing permission and non-local paths. Only explicitly selected summaries with uncertainty and optional report may enter a session comparison. No direct watch deployment or retained beat series until hardware and local transport are established. Test in RestWindowTest and use Health Connect separately.
