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
