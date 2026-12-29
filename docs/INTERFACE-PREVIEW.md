# ADA interface preview

This branch keeps the current server, schema, Google account permissions and model routes. Use a separate Android package to compare the interface with an existing installation. The preview is debug signed and intended for local evaluation. Do not redistribute the bundled speech models.

## Find a feature

| Start here | What you can try |
|---|---|
| Chat | New or existing conversations, reviewed dictation, reply playback, sources, previous replies and message options |
| Home shortcuts | Voice, goals, journal and a single image |
| Explore → Daily | Projects, goals, coaching, reminders, journal, camera, modes, focus and offline tools |
| Explore → Voice | Speech and wake settings, personal voice controls and curiosity |
| Explore → Knowledge | Memory review, aliases, documents, study and episodes |
| Explore → Work | Web research, Windows actions, connected accounts, approved tools, discussing selected code, debate and device drafts |
| Explore → Life | Bedtime, health and listening, life search, reflections and private history |
| Memory and Docs | Direct access to the complete review and import screens |
| Settings | Appearance, chat styles, interaction choices, learning, security, session and account controls |

Explore searches names and common terms on the phone. Try “quiz”, “email”, “focus” or “Hello Ada”. The list comes from the signed-in server's advertised capabilities. An available screen can still require consent, a selected scope or a provider account. **Setup needed** explains a missing capability without invoking it. No model or text from a tool can select a destination. Settings links back to the directory.

Modes operate on a selected scope. When the server supports outreach the top control shows the current choice and opens the full mode panel. Some features have narrower implementations than their roadmap names suggest. The listening pilot uses local test material, the desk simulator runs separately and the Android app does not turn on integrations or household monitoring.

## Talk through a pause

1. In an open conversation, tap **Voice** in the header. Alternatively use **Voice** on the home screen and pick a chat. Tapping the microphone with the optional speech pack still uninstalled also opens setup.
2. Choose **Install bundled local speech files** and allow about 400 MiB of additional storage. Wait for **Continuous local recording**. Verification uses bundled data. If the label says **Android short recording**, Android can end capture during a pause.
3. Close the controls, tap the mic, wait for the recording indicator, speak a sentence, pause for 15 seconds and continue. Leave the conversation visible. While continuous recording is active, ADA [keeps the display awake](https://developer.android.com/develop/background-work/background-tasks/awake/screen-on). Locking the device or leaving the conversation interrupts capture. Tap again to finish. Check both parts in the editable draft. **Send** approves the wording. No silence event submits a draft.
4. Continuous recognition uses English on the device. The existing limits are two hours, 32,768 characters and 512 segments. Long messages can require choosing a shorter context excerpt. For Android's short recognizer switch off long-form recording. Keyboard dictation still works in the text field under the keyboard's own privacy settings.
5. When the server advertises ASU, normal generation sends the reviewed text and selected context to ASU. The wake detector and continuous recognizer run on the device.

## Hello Ada

In **Voice**, enable **Always listen for Hello Ada** after installing the files. Allow microphone access and notifications. Check the status says armed. The preview tries a shorter pause after the wake phrase. Turn listening off to compare the original timing. The preview reverts to short timing on process restart. No pronunciation samples have been collected or used to train a model.

- With an idle, verified chat visible, a detection opens Voice. If continuous mode is available you can explicitly select **Start a draft when I say Hello Ada**. Close the dialog. Say just the phrase, wait for the recording indicator, then speak. This option lasts for the current visible chat and listener session. It does not record while locked, auto-send, recover words spoken before recording starts or replace speaker verification.
- With another app visible or the screen locked, use the short-lived **Open ADA** notification. Android controls whether the banner appears. Check the Hello Ada detections channel if needed. The low-priority microphone notice still provides Stop listening. See [Android background activity rules](https://developer.android.com/guide/components/activities/background-starts) and [notification channels](https://developer.android.com/develop/ui/views/notifications/channels).
- The separate validation-only hands-free protocol keeps its existing safeguards. If enabled by the test host in a validation package it owns foreground wake capture. The reviewed draft shortcut is unavailable there.
- Compare phrase alone, phrase followed by speech, ordinary conversation and near misses at different distances. Record aggregate hits, false triggers, time to readiness and battery cost. A synthetic test measures the specific samples, not field accuracy. Keep private audio outside Git.

## Windows

[Windows setup and validation](../apps/desktop-voice/README.md) covers sign-in, the notification area and optional per-user sign-in startup. The desktop shares ADA's authenticated API. It cannot start the backend by itself.

## Build the side-by-side Android preview

With the pinned [private speech evaluation pack](PRIVATE-VOICE-CONVERSATIONS.md) already prepared under the checkout's build folder, run in PowerShell from the root.

```powershell
$pack = (Resolve-Path 'build/private-voice').Path.Replace('\','/')
.\apps\android\gradlew.bat -p apps/android '-PadaValidationApplicationId=dev.ada.validation.studio' "-PadaSpeechRuntimeDir=$pack" :app:assembleDebug
```

The result is `apps/android/app/build/outputs/apk/debug/app-debug.apk`, labeled **ADA Preview**, with package `dev.ada.validation.studio.debug`. It has separate Android storage and needs its own sign-in. It can reach the same server data as other clients signed into that account. Running two wake listeners at the same time can cause microphone contention. Keep only one armed.

Run JVM checks with `testDebugUnitTest` and `lintDebug`. For public screenshot fixtures, build the standard debug and debug Android test packages with `-PadaValidationApplicationId=dev.ada.validation.redesign` and use `scripts/verify_android_redesign.py` with an explicit emulator and disposable PostgreSQL. The additional test stage is `publicDirectoryAndVoice`. The production window keeps screen capture protection.

For the live silence test, use a **fresh x86_64 emulator with host audio input disabled** and disposable PostgreSQL. Use the emulator build in the [private speech guide](PRIVATE-VOICE-CONVERSATIONS.md) with the privatevoice validation package. Run `scripts/verify_private_voice_android.py --device emulator-PORT --suite continuous` with that emulator's serial. The test requires a separate package, installs its bundled speech files and exercises the microphone for at least 15 seconds. It checks the display request, manual stop and empty server conversation. The runner refuses physical devices for this suite.
