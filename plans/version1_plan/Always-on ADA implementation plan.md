# Always-on ADA: implementation plan

Dec 9, 2026 · @Gourishankar Bansode

## Goal and decisions

ADA should be listening for "Hello Ada" all day on the phone and the laptop. When it hears you on an unlocked device, it should take your request, send it and speak the reply, with no tapping.

**Decided**

- On the phone, a wake while it is unlocked starts a full hands-free turn. On a locked phone, a wake only buzzes and shows a notification until you unlock (decided on 2026-12-09).
- Hands-free turns are sent as soon as you stop talking, without the current review step. Recordings started by hand still land in the message box for you to edit and send.
- The buggy hold-to-talk gesture goes away.

**Open questions for you**

- [ ] Laptop: do you want both parts in section 6, the always-up server and a desktop "Hello Ada" app, or only the server?
- [ ] Which conversation should hands-free talk into? The plan uses the conversation you last had open. The alternative is one dedicated "Voice" conversation.
- [ ] Should a plain one-tap mic button stay as a backup, or should all manual recording be removed? The plan keeps the one-tap button.
- [ ] Is it OK for ADA to ask for Android's "Display over other apps" permission? Without it, ADA can't bring itself to the front when you say "Hello Ada" from another app (section 7).

## How it works today

The phone already has a working "Hello Ada" detector, but it only buzzes, and it turns itself off at the slightest interruption. It exists only in the PersonalVoice build, because it needs the bundled sherpa-onnx speech models.

| Behaviour | Where in the code | Effect |
| --- | --- | --- |
| A wake only vibrates and updates the notification | `HelloAdaService.cue()` | You still unlock, open ADA and record by hand |
| Any recording or reply playback takes the mic and stops the wake service for good | `VoiceAudioCoordinator` and `HelloAdaService.stopListening()` | After one voice turn, Hello Ada is off until you re-arm it |
| Plugging in headphones or any mic route change ends listening | `require(route==id)` in `HelloAdaService.listen()` | Wake stops without telling you why |
| Swiping ADA away from recents revokes the wake | `onTaskRemoved()` and `stopWithTask="true"` in the manifest | Off again |
| Nothing restarts it after a reboot or app update | No boot receiver | Off again |
| Switching conversations revokes the wake | `VoiceController.context()` | Off again |
| Arming is a manual button buried in Voice controls | `VoicePanel.kt` | Easy to forget |

The laptop runs the API, PostgreSQL, Ollama and the admin dashboard. It has no microphone client. The Task Scheduler supervisor and AC-awake power scripts from Phase 26 exist (`scripts/install-host-operations.ps1`, `scripts/host-power.ps1`), but the docs say they were rehearsed, not installed.

## Target flow

&#91;embedded content: hands-free flow · 6 steps, 1 decision\]

If ADA is already on screen, the "Bring ADA forward" step is skipped. Leaving the screen, a phone call or Cancel ends the turn, and the wake resumes.

## Phone work

The work touches about 10 Android files plus tests. The two big changes are a wake that pauses instead of dying, and a new hands-free mode in the voice controller.

**A. Keep the wake armed**

| File | Change |
| --- | --- |
| `audio/VoiceAudioCoordinator.kt` | Recording or playback pauses the wake instead of revoking it. When the mic is free again, the coordinator tells the wake service to resume. |
| `audio/HelloAdaService.kt` | Split "armed" from "mic open". Pause and resume on the coordinator's signals. A mic route change or read error restarts listening after a short delay. It gives up only after 5 failures in a row and says so in the notification. Stop revoking on swipe-away. |
| `AndroidManifest.xml` | `stopWithTask="false"` on the wake service. Add `RECEIVE_BOOT_COMPLETED` and `SYSTEM_ALERT_WINDOW`. |
| New `audio/WakePreference.kt` | Remembers your "Always listen for Hello Ada" switch. It holds no secrets. |
| New `audio/BootReceiver.kt` | After a reboot or app update, posts a "Tap to turn Hello Ada back on" notification if the switch is on (section 7 explains why it can't just restart). |
| `ui/VoicePanel.kt` | Replace the Arm and Stop buttons with one "Always listen for Hello Ada" switch. While it's on, ADA re-arms itself whenever the app is open and the wake is off, including after a conversation switch. |

**B. Hands-free turn**

| File | Change |
| --- | --- |
| `audio/HelloAdaService.kt` | On a wake, check whether the phone is locked. If locked, keep today's buzz and notification. If unlocked, publish a wake event. If ADA isn't on screen, bring it to the front, or show a "Tap to talk" heads-up notification as a fallback. |
| `MainActivity.kt` | Tell the service when ADA is on screen. Handle the "hands-free" launch intent. |
| `ui/VoiceController.kt` | New `startHandsFree()`. It starts recording at once, since mic permission is already granted, and ends on silence: about 1.8 s with no new words, or about 8 s if you said nothing. On a result, it hands the transcript straight to Send instead of the review box. It remembers the turn so the reply gets spoken. |
| `ui/ChatViewModel.kt` | New `handsFreeWake()`. It switches to the Chat screen and the right conversation if needed, then starts the turn. When the reply completes, it speaks it if the turn was hands-free, even when "Conversation mode" is off. |
| `ui/ChatApp.kt` / `VoicePanel.kt` | Listen for wake events while ADA is on screen. Show a "Listening… / Sending… / Speaking…" strip with a Cancel button. |

After the reply has been spoken, the mic is released and the coordinator resumes the wake, so ADA is listening again with no extra code.

**Kept as is:** encrypted voice-draft storage, the pending-message journal, request IDs, session renewal and the "no audio leaves the phone" rule. A hands-free turn goes through the same reviewed-voice route the phone uses today, with your approval given automatically.

## Tap-to-speak

The mic button gets one simple behaviour: tap to start recording, tap again to stop, and long-press to open Voice controls. Today a tap opens a dialog and only a press-and-hold records, which is the opposite of what most people expect.

**What's broken today** (`ui/PushToTalkButton.kt`, `ui/VoicePanel.kt`, `ui/VoiceController.kt`)

1. Two gesture handlers sit on the same button (`combinedClickable` and a custom `pointerInput`). The custom one consumes the touch first, so taps, long-presses and the accessibility actions behave unpredictably.
2. Letting go during the "checking language" step, which can last up to 15 s, throws the recording away.
3. The Android recognizer ends at the first pause even while you're still holding, so a hold can end in a "no match" error.
4. `requestRecording()` quietly returns `false` in about 10 situations, such as an unsent draft, a pending message or a draft from another conversation. The button then just does nothing.

**Replacement**

- Remove the custom pointer handler and keep `combinedClickable`. `onClick` starts or stops recording. `onLongClick` opens Voice controls.
- If recording can't start, open Voice controls with the reason shown instead of doing nothing.
- Remove `requestHeldVoiceRecording()` and `releaseHoldRecording()` along with their tests, and rewrite the affected UI tests (`VoiceUiHttpTest`, `ChatViewModelTest`) for tap-to-start.
- A manual recording still lands in the message box for you to edit and Send. Only wake-started turns send automatically.

## Laptop work

The laptop work has two parts. First, keep the ADA server running so the phone can always reach it. That uses scripts already in the repo, and none of it is new code. Second, an optional new desktop "Hello Ada" app that mirrors the phone's hands-free flow.

**Part 1: server always up (setup only)**

1. Turn on Docker Desktop's "Start when you sign in" option, and make sure Ollama also starts at sign-in.
2. Install the logon supervisor with `scripts/install-host-operations.ps1 -Mode Plan`, then `-Mode Install`. It restarts the API and proxy if they crash.
3. Keep the laptop awake on AC power with `scripts/host-power.ps1 -Action Snapshot`, then `-Action ApplyAcAwake`, optionally with `-IncludeLid`. Your original settings are saved for `-Action Restore`.
4. Add a "Server offline" banner in the phone app, so a sleeping laptop is obvious instead of looking like a voice bug.

Limit: this only works while you're signed in to Windows and the laptop is plugged in. A server that runs before sign-in is a separate, larger project.

**Part 2: desktop Hello Ada app (new)**

- A small Windows tray app in Python, in a new `apps/desktop-voice/`, because the repo is already Python.
- It uses the sherpa-onnx Python package with the same pinned wake-word, speech recognition and Kokoro voice models the phone uses. `scripts/prepare_private_voice.py` already downloads and verifies them.
- Same flow as the phone: wake, listen, end on silence, send, speak the reply, listen again. It pauses while Windows is locked.
- It talks to the ADA API over HTTPS with your normal username and password sign-in, on the same voice route as the phone. It never connects to Ollama or PostgreSQL directly, as the repo rules require. The refresh token is kept in Windows Credential Manager.
- It starts at sign-in through Task Scheduler. The tray menu offers Pause listening, Open dashboard and Quit.

It doesn't need any new server endpoints.

## Android limits that shape the design

Android adds three limits to "always awake". Each one has a workaround below. ADA targets Android 16 (`targetSdk = 36`), so all of these apply.

| Limit | Workaround in this plan |
| --- | --- |
| An app can't bring itself to the front from a background service. A foreground service doesn't count as an exception, but the "Display over other apps" permission does ([Android docs](https://developer.android.com/guide/components/activities/background-starts)). | Ask once for "Display over other apps". If it isn't granted, show a "Hello Ada heard · tap to talk" heads-up notification. If ADA is already on screen, neither is needed. |
| Apps targeting Android 14+ can't start a microphone service from the boot broadcast ([Android docs](https://developer.android.com/about/versions/15/changes/foreground-service-types)). | After a reboot, post a "Tap to turn Hello Ada back on" notification. Opening ADA re-arms it automatically. |
| The wake grant lives only in memory and carries no login secret. That's deliberate and is kept. | The "Always listen" switch is saved, so ADA re-arms with a fresh sign-in check every time the app opens. |
| Samsung battery management can kill long-running services. | Ask you to set ADA's battery use to "Unrestricted" on the S24 FE. A setup hint is shown next to the switch. |
| Android shows the green mic dot and pauses other apps' recording while ADA listens. | Expected. The wake already gives way to calls and other audio, and with this plan it resumes afterwards. |

A locked phone never gets a hands-free turn. The service checks `KeyguardManager.isKeyguardLocked` on every wake, and ADA's screen doesn't show over the lock screen.

## Order of work

&#91;embedded content: order of work · 5 phases, a test gate after each\]

Phases 1 to 3 build on each other. Phase 4 is setup on your laptop and can happen any time. Each phase becomes its own pull request, with its docs and `plans/STATUS.md` notes updated as the repo rules require.

## Testing and risks

The Android builds and tests have to run on your laptop. My cloud workspace can't download the Android SDK because Google's download host is blocked there. I can write the code and unit tests, and then either you run `gradlew testDebugUnitTest` or I drive it through a Remote Control session on your laptop.

**Tests to add or change**

- `VoiceAudioCoordinatorTest` (new): recording pauses the wake, release resumes it, and a wake can never take the mic from a recording.
- `VoiceControllerTest`: a hands-free turn ends on silence, sends automatically, gives up after about 8 s of nothing, and is cancelled by leaving the screen. Old hold-and-release tests are replaced by tap-to-start tests.
- `ChatViewModelTest`: a hands-free reply is spoken even with Conversation mode off. A wake for another conversation switches to it first.
- `WakeAuthorityTest`: unchanged rules still pass.
- On the S24 FE: 8 hours armed, battery drain, 20 deliberate wakes, false wakes during TV or music, a call mid-turn, headphones plugged in mid-listen, swipe-away, and reboot.

**Risks**

| Risk | Mitigation |
| --- | --- |
| A false wake sends something you didn't mean to say | A short chime when listening starts, a Cancel button on the strip, and transcripts under 2 words are ignored. |
| Battery drain from an always-open mic | Measure it in phase 1 before building on it. The wake model is the small GigaSpeech 3.3M keyword model. `ops/speech-runtime/README.md` says its extended memory, heat and battery use has not been measured yet. |
| The repo's documented rule that every voice transcript is reviewed | Hands-free mode is an explicit, opt-in exception. Update `docs/PRIVATE-VOICE-CONVERSATIONS.md`, `docs/ARCHITECTURE.md`, `plans/STATUS.md` and `plans/WORKLOG.md`, as `AGENTS.md` requires. |
| Misheard words reach ADA's memory | Unchanged from today: replies and memory proposals still go through the existing review screens, and the original speech-recognition text is kept with each request. |

## Other improvements, prioritized

1. **Server-offline banner and send queue on the phone.** Most "voice is broken" moments will really be a laptop that's asleep or Docker not started.
2. **Say "stop" to interrupt a spoken reply.** This needs the mic open during playback with echo cancellation, so it comes after the core flow works.
3. **One standard Android build with voice included.** Today the wake word exists only in the PersonalVoice build, and native release builds are blocked by the redistribution review.
4. **Readable voice code.** The very dense one-line Kotlin style hid the double gesture handler. Reformat the voice files as they're touched.
5. **Trim the documentation.** There are 40+ docs and 30+ phase plans, and `plans/STATUS.md` is over 4,000 lines. Archive the finished phases and keep a short current-state page.
6. **Pre-sign-in server.** Run the API as a Windows service so the phone works even before you sign in to the laptop. This is a larger, separate project.
