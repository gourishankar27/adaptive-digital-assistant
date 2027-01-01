# Private voice conversations — Phase32

Current private release:1.0.0/code28. Use the [build/install helper and current setup](HOW-TO-USE-ADA.md#7-build-and-connect-the-android-app); native speech remains evaluation-only.

Source milestone dated 2026-10-24, America/Phoenix. Implementation and native
acceptance are distinct. Consult the dated [status](../plans/STATUS.md) and
[work log](../plans/WORKLOG.md) for actual results and open gates. This checkout
does not migrate the installed database or upgrade the normal phone app.

## Available build paths

The ordinary Android build retains platform on-device ASR and installed offline
TTS. Their released one-minute protocol remains supported. Additional speech is
an explicitly prepared **local evaluation build**, not a production default or
approved redistribution. No cloud speech service, voice cloning or text LLM is
used. Android clients continue to contact only authenticated ADA HTTP APIs.

The optional build contains sherpa-onnx1.13.8, English20M streaming int8 Zipformer,
English3.3M keyword spotting and Kokoro Englishv0.19. The last offers Bella,
Nicole, Sarah and Sky as separately selectable feminine English voices. Bella
was preferred in the owner's public S24 FE listening comparison; the owner
confirmed prompt Stop. This does not measure conversational accuracy or battery.
These are candidate voices, not claims of human identity or clinical expertise.
Since 2026-12-31 ADA speaks as Brooklyn when [her files](../ops/speech-runtime/README.md#brooklyn-adas-voice)
are on the phone. The four older voices are then no longer offered.

Since 2027-01-01 ADA speaks with [Breeze on the laptop](../ops/speech-runtime/README.md#breeze-on-the-phone)
when the laptop offers it. Brooklyn takes over when the laptop cannot be reached in time.

The bundle is about399MiB of data, plus the pinned native runtime/APK. Model
installation copies APK assets into app-private no-backup storage; it sends no
network request and starts no microphone. Every file and the complete catalogue
are pinned by size/SHA-256. There is no arbitrary URL/import/archive loader in
the app. Removal waits for native handles to close; an active handle fails
removal visibly instead of deleting a model under inference.

## Why recording may still stop in your current app

The normal installed ADA app was preserved during development. An ordinary
Android Studio/Gradle build also excludes the optional native runtime/models;
a new version number alone does not enable continuous recording. Android's
platform recognizer can end on silence, and its legacy route still has a60s
limit. Increasing silence extras or restarting that recognizer cannot guarantee
one uninterrupted recording.

Open a conversation and tap **Voice** in the header to check the recording mode.

- **Android short recording**: pauses can finish recognition. If the label says
  continuous recording is not included, use the explicitly prepared native build
  described below; copying source or rebuilding the ordinary variant is insufficient.
- **Bundled files available/not installed**: install the verified local speech
  files in Voice controls. This action copies packaged data; it does not download
  a cloud speech service or start a microphone.
- **Continuous recording unavailable on this server**: the server must run the
  reviewed0022 source/migration and advertise `ada-long-reviewed-voice-v1`.
  Follow the normal backup/migration procedure deliberately; this task has not
  migrated your installed database or restarted/deployed your server.
- **Continuous recording off**: explicitly enable **Long-form local recording**.
  The label should then say **Continuous local recording** before a new recording.

The bundled streaming recognizer now receives 1,280 ms of zero samples once,
before the microphone opens. This supplies context for the beginning of a
recording without extending the draft timer or adding a recorded segment.
The public test clip retained its first words after this change. A real phone
test still lost a short first phrase even though the rest survived a long
pause. Review the opening before sending. The optional
[laptop dictation worker](LAPTOP-SPEECH.md#optional-reviewed-dictation)
is a separate path. Continuous recording never sends audio to it automatically.

The selected continuous mode survives same-owner renewal; logout/account switching
clears that choice. If capability/model availability is lost, choose **Android short
recording** explicitly rather than silently changing engines. Check the mode again
after reconnecting or restarting the app. The latest host-only fix preserves the
native recording and original hold lease
through a successful same-owner/epoch/scope sign-in renewal. It hides other private
views, fences old reads, blocks submission during renewal and keeps Stop usable.
A failed/expired/revoked/changed session still stops capture; an unknown refresh is
never retried. Permission/privacy loss, OS/process termination, audio contention,
backgrounding and actual resource limits can also interrupt recording. Completed
checkpoints survive ordinary audio/process interruptions when secure storage
succeeds; logout/invalid-authentication cleanup retains its existing privacy policy.
The post-fix physical microphone/renewal checks are pending at the owner's request.

## Using a prepared evaluation app

1. Sign into the selected ADA server and open a conversation. A server advertising
   `ada-long-reviewed-voice-v1` is required for long-form capture.
2. Open **Voice** in the chat header. Choose
   **Install bundled local speech files**. Allow room for staging and installed
   data. A verification/storage error leaves text and platform speech usable.
3. Check the chosen voice and use **Preview voice** before enabling reply
   playback. Other installed offline voices remain choices; missing models never
   cause a hidden engine/language switch.
4. Check **Long-form local recording**. It is selected automatically after successful installation on a compatible server. Initial language is en-US. Its visible
   limits are two hours, 32,768 Unicode characters and 512 internal segments.
   Limits stop visibly and preserve completed checkpoints; there is no unlimited
   hardware/OS guarantee. Ordinary silence is not a turn boundary.
5. Choose **Just listen**, **Gentle questions** or **Practical suggestions** for
   the next long-form turn. This is a fixed expression overlay, included in the
   saved request context/budget, not a psychological classifier. It does not
   change ownership, consent, tool permissions or factual memory. A long voice
   turn does not also request a separate automatic curiosity question.
6. Tap the chat mic to start and tap it again to finish; long-press it for Voice
   controls (Record/Stop are there too). If recording cannot start, Voice controls
   open with the reason. Words appear in the same editable composer. Recognition
   endpoints commit internal segments while the microphone stays open. Nothing
   sends on silence, Stop, wake detection, reconnection or restoration.
7. Inspect and edit the wording. For a story over4,000 characters, open Voice
   controls and select an exact **reply context** range. Positions are Unicode
   code points, zero-based, with an exclusive end. Preview the chosen excerpt.
   The whole reviewed story is retained on Send; only that explicit excerpt
   enters model context. It is not replaced by an invented summary or submitted
   as multiple turns. The server's UTF-8 prompt budget can require fewer than
   4,000 characters. A rejected excerpt leaves the encrypted review editable.
8. Press **Send** to endorse the reviewed story and selected excerpt. Exact
   payload/request identity is encrypted before HTTP. Completed reply Sources
   display the full generated originals and reviewed narrative separately.
   Only the selected endorsed event excerpt is ordinary conversational evidence;
   the retained narrative is not automatically indexed as factual memory.
9. Optionally enable **Conversation mode** to read newly completed voice replies.
   Playback uses the saved completed reply's safe plain text; provisional streams,
   private traces and ASR originals are never read aloud. Existing12,000-character
   safe-playback bounds remain visible; full text/source cards stay on screen.
   Stop playback is independent from Stop server generation. Starting capture,
   leaving/locking ADA, focus loss or route interruption stops playback.

## Hello Ada and lock-screen privacy

Turn on **Always listen for Hello Ada** in Voice controls (shown once local speech
files are installed). It asks for microphone and notification permission. Arming
requires a visible, signed-in app with a verified conversation. If no chat is open,
the app can verify the first listed conversation. It runs a microphone foreground
service with a visible Stop notification. It uses a small local keyword model,
not continuous story transcription. It stores no pre-wake audio or transcripts.

The owner selected **persistent listening with shared session renewal**. There
is no fixed fifteen-minute timeout in the signed-in path. Arming verifies the
current owner, epoch and conversation. While online, the service rechecks owned
authentication and conversation metadata every thirty seconds. Password renewal uses the same
process-wide coordinator and encrypted credential store as the UI. It never
reads chat journals, fetches private conversation content or submits a turn.
The local mic grant contains identity/scope/epoch/session-family and expiry,
not a token or password.

One coordinator serializes refresh, saves an encrypted pending marker **before**
HTTP, verifies the rotated owner/epoch, and atomically replaces the exact stored
refresh secret before returning access. Simultaneous callers coalesce. An unknown
outcome or process death with a pending marker requires sign-in; it never replays
a consumed secret. Access stays in memory and passwords are never persisted.
The visible UI owns renewal so the service cannot invalidate its active requests.
Successful verified renewal during continuous capture preserves its local mic and
hold/Stop controls while other private views are hidden; failed verification or
the old access-expiry deadline stops it. On resume, the UI joins any background rotation and restores verified private
views. No private message POST is automatically retried. An expired or revoked
session, a failed trust check, a changed account, family, epoch or scope, or a
storage failure stops the listener and posts a notice. Losing the server does not stop
the ordinary build at once: it keeps the last verified grant until that grant's own
expiry (15 minutes by default) and retries, then stops with a notice. Nothing is extended
without a new server check.
The validation build has the optional behavior below.
The separate public test fixture still has a bounded synthetic grant and no
account/refresh access; that fixture does not establish renewal correctness.

### Offline cue trial in private speech validation builds

Before arming, select **Keep local wake cues while the server is offline**.
The switch defaults off. The foreground service can keep detecting the keyword
after losing connectivity or reaching the access-token deadline. It reports
**Listening locally · Server offline** and gives only a generic vibration and
microphone notice. No retained audio, private playback or request queue is
involved. Remote revocation cannot be detected until the device reconnects.

The server grant is suspended during an outage. The app checks again with
jittered delays from 30 seconds up to ten minutes. A change of network
can advance the next attempt. The foreground listener requires the original
device permission, owner, session family, epoch, conversation, scope and arm
generation before accepting a new verification. A late response cannot
re-arm after Stop. The microphone CPU lease expires after ten minutes
and is renewed after eight while the listener remains eligible. This bounds
each acquisition. Total battery impact still needs measurement.

Turn off offline cues or press **Stop listening** to end the listener.
Stop also turns off automatic re-arm. This trial is restricted to separate
debug validation app IDs pending physical tests.

While armed, a detected phrase always vibrates. On an unlocked phone with the screen
on it also opens ADA, once the owner has allowed **Display over other apps** for ADA
in Android settings (Voice controls has a button for it). ADA draws no overlay. Samsung
calls the permission **Appear on top**. Android can block it for an app installed outside a
store until you choose [**Allow restricted settings**](https://support.google.com/android/answer/12623953)
in the phone's app settings for ADA. Android
otherwise blocks an app from opening itself in the background, and then the wake shows
a pop-up to tap instead. On a locked phone, or with the screen off, it only vibrates.
The microphone notification records the time and result of the last detection, which
separates a missed phrase from a blocked launch. Opening ADA does not unlock Android,
read private history, endorse text or speak a private reply. An already visible, idle chat
can explicitly opt into [starting a reviewed local draft](INTERFACE-PREVIEW.md#hello-ada).
This applies only to the current listener session and resets on leaving the chat or locking.
A background wake cannot start this draft. Wake detection cannot authenticate a speaker.

ADA's own recording and playback **pause** the wake through one process-wide audio
coordinator and it resumes when they finish (Phase 33.1); the wake never pre-empts
them. A microphone route change (for example headphones), mic mute, a read error or
silence that no other recording explains closes the wake microphone and retries after
1, 2, 4 and 8 seconds; five failures in a row stop it with a notification, and 30
seconds of clean listening resets the count.

When another app records, Android gives that app the audio. ADA then closes the wake
microphone, waits for as long as the recording lasts and listens again one second after
it ends. Samsung Voice Recorder is different: it refuses to start while any app has the
microphone open. With Android's **Usage data access**, ADA checks about twice a second
whether Voice Recorder is on screen and closes the wake microphone while it is. The
permission is optional and broad, because it can show an app which apps you open. ADA
compares the name of the app on screen with Voice Recorder in memory, and never stores,
logs or sends it. Without the access, stop Hello Ada before recording there.

Android reserves its low-power wake word hardware for preinstalled apps, so Hello Ada has
to keep the ordinary microphone open and the green microphone indicator stays on. Swiping ADA away from recents no longer stops it.
Ringing, call and communication modes pause capture separately from the five
fault retries. Logout and permission removal still stop the listener.
A conversation switch revokes the old grant. With the switch on, ADA
re-arms for the newly opened conversation after a fresh owner check. Opening ADA is
enough: with no chat open it arms against the first listed conversation.

After a reboot or app update a receiver posts **Tap to turn Hello Ada back on**; it
never starts the microphone itself (Android 14+ forbids microphone services from
boot, and the grant needs a fresh owner check). Opening ADA re-arms. Force-stop or
the OS killing the process turns it off until ADA is opened again. If Android restarts
the service after ending the process, a notice says that Hello Ada is off. Measure
normal power settings first and record any deliberate battery exception.
No default-assistant replacement, OEM low-power
claim, power-policy change or external speech provider is added. Background
credential renewal uses the existing authenticated ADA password protocol.

## Recovery, retention and server compatibility

App-owned AudioRecord feeds a bounded two-second PCM queue. Slow decoding fails
visibly instead of dropping frames. PCM is zeroed after consumption and is not
written to an audio file or sent to the server. Completed text segments are
incrementally checkpointed through authenticated, owner-bound Keystore storage.
Permission loss, calls, OS process death and storage exhaustion can interrupt
input. The app preserves successfully committed segments, not fabricated or
unacknowledged words. Explicit Discard removes the recording's checkpoints.

Journal19 retains readers for versions1–18, exact long reviewed input and stable
request IDs, with a1MiB encrypted-record bound. An identity-verified Restore only
reads recovery; explicit Connect/account switching clears old private journals.
Do not use Connect as a recovery shortcut. Key/storage failure never creates a
plaintext fallback or automatically submits a POST.

Server head0022 adds `long_voice_inputs`:77 tables,64 owner-content tables.
New routes are additive:

- POST `/v1/conversations/{conversation_id}/long-voice-requests`
- GET `/v1/requests/{request_id}/long-voice-input`

The transcript includes actual duration, client-reported runtime/model identity
and ordered immutable segment UUIDs, hashes, text and end positions. Separate
reviewed wording, exact context span, explicit approval, data epoch and stable
request ID bind one atomic reservation. Original ASR remains generated
interpretation; its digest is not an audio hash or runtime attestation. Failed
and completed retries retain their original request context and provenance.
Old voice/text DTOs, paths, prompts, snapshots and completed replay remain.

Owner deletion includes the new table in dependency order. Backup-v8 includes
the full narrative and old backup-v1–v7 remain readable. Restore quarantines
credentials and automation as before. No private admin reader is added.
Multi-revision downgrade preflights all lower history guards before SQLite DDL.

Installation, once separately selected, requires the usual reviewed encrypted
backup and `alembic upgrade head` against the intended database. This development
task does not run that command against the installed application database.

## Reproducing the optional native evaluation build on Windows

From the repository root, with the pinned Python/JDK/Android tools installed:

```powershell
# Downloads only the public pinned runtime/model artifacts, never private audio.
.\.venv\Scripts\python.exe scripts/prepare_private_voice.py --download

# Quote each complete Gradle property argument in PowerShell.
Push-Location apps/android
.\gradlew.bat '-PadaSpeechRuntimeDir=G:/Project/AgenticAIProject/Ada_Adaptive_Digital_Assistant/adaptive-digital-assistant/build/private-voice' '-PadaValidationApplicationId=dev.ada.validation.privatevoice' testDebugUnitTest assembleDebug assembleDebugAndroidTest
Pop-Location
```

Use your own absolute repository path for `adaSpeechRuntimeDir`. Preparation is
restricted to repository build/ directories and validates every extracted plain
file against the pinned catalogue. It does not install an APK, enroll an account,
activate models or modify the normal app. Without the property the normal build
uses platform speech. Native release tasks are blocked until redistribution and
device acceptance are closed; see [runtime review](../ops/speech-runtime/README.md).

To prepare the ordinary **debug app ID** with the same optional native bundle
for a later explicitly chosen private install, build it without the validation-ID
property (this command builds only; it does not install):

```powershell
$adaSpeechBundle = (Resolve-Path 'build/private-voice').Path.Replace('\', '/')
.\apps\android\gradlew.bat -p apps/android "-PadaSpeechRuntimeDir=$adaSpeechBundle" :app:assembleDebug
```

Its output is `apps/android/app/build/outputs/apk/debug/app-debug.apk`. Confirm
`output-metadata.json` identifies the intended application ID before any install.
A build without `adaSpeechRuntimeDir` produces the platform-only variant again,
although both variants use versionCode28. Native Release is intentionally blocked.

For the isolated x86-64 speech tests only, add `-PadaSpeechEmulator=true` with `-PadaValidationApplicationId=dev.ada.validation.privatevoice` and `-Pandroid.injected.device.serial=<emulator-serial>`. The pinned runtime directory is still required. The [API 37 run](../plans/VALIDATION-FOLLOWUP.md#wake-audio-and-shutdown) explains the earlier translation crash and the physical tests still needed.

The final host verification leaves ordinary platform build artifacts; it does not
install either variant on your phone. A supporting server/migration and the
in-app install/long-mode steps above are still required. Device acceptance remains
open; these build instructions are not a successful installation record.

The public review activity runs only in a separate `dev.ada.validation.*` debug
package. Its microphone/wake fixtures are explicit public tests and carry no
private account credentials. They are not substitutes for production authorization
or the real HTTP/Keystore tests. Finish review/Stop releases local audio.

## Acceptance still required

Use the [Phase32 checkpoint matrix](../plans/version1_plan/phase-32-private-voice-conversations.md).
Record initial failures as failures, then the exact corrected reruns. Long decoded
PCM is not a real-time microphone/lifecycle soak. A preferred public sample does
not establish story accuracy, noisy names/dates, thermals, battery drain, calls,
active permission loss, TalkBack or background/locked reliability. Do not enable
the normal phone service or publish a native bundle from compilation alone.

## Optional conversation identity (Phase 34)

Open a conversation and choose **Review ADA’s voice and identity** when the server advertises `identity_prompt_version` as `ada-baseline-v6`. Confirm **Enable for future replies** to use the AI assistant identity with she/her pronouns and the v5 context policy. This is a forward-only change to that conversation. Cancel to leave the saved prompt alone. New conversations still use v4. Existing v3, v4 and v5 prompt bytes, failed request snapshots and completed answers stay intact. A failed request cannot resume after a prompt revision. Start a new request instead.

The signed-in owner can call `POST /v1/conversations/{conversation_id}/identity-upgrade`. The response contains the id, prompt version and revision. Repeating it does not add another audit entry. Absent authentication, other owners, active requests, unknown versions and downgrades fail. Personality, tool approval and source rules are independent. Agent sessions for v6 use the same identity alongside their stricter tool policy.

In the private build, ADA prefers Brooklyn, then Bella, if the owner has made no selection. A selected voice survives a prompt upgrade or player reattachment in the same controller. A missing selection requires a new choice. The preview uses a fixed public AI introduction and never reads a private answer. No durable cross-install preference or automatic playback is added. The foreground offline message indicates local listening only. An announcement does not prove a model has loaded or a speaker has been identified.

Voice quality, headset behavior and identity answers on a physical device remain open. See [owner test 4](../plans/OWNER-TODO.md).

## Everyday wake setting

The ordinary detector now waits for four blank frames at threshold 0.25 (`Tuned`). The earlier `Baseline` waited for eight at 0.5. Both use the same pinned model and keyword. Synthetic speech from 11 Kokoro voices through the same 320-sample feed gave:

| Setting | Clear | Soft with noise | Quieter with noise | Followed by a question | Mistaken wakes, ordinary speech |
| --- | --- | --- | --- | --- | --- |
| Baseline | 42/66 | 32/66 | 18/66 | 7/21 | 0 in 40.5 min |
| Tuned | 66/66 | 59/66 | 41/66 | 31/33 | 0 in 40.5 min |

The question column covers 7 voices for Baseline and 11 for Tuned. The 40.5 minutes are 13.5 minutes of speech at three playback rates. Close phrases do trigger Tuned: "Hello Adam" in 8 of 11 voices and "Hello at a distance" in all 11. These are synthetic American and British voices on a computer. They do not show how the phone hears a real person. The [recording guide](HELLO-ADA-RECORDING.md) covers that measurement. The false-wake and battery gates below remain open.

## Choosing a pronunciation

The regular speech app starts with Everyday. If the words run together when you call ADA, stop **Always listen for Hello Ada**, select **Joined pronunciation** in Voice and turn listening back on. This preserves the Everyday keyword at its own threshold and adds two pronunciation paths. Similar phrases can wake the assistant. Try it at your usual pace, including from the unlocked home screen. The status in Voice distinguishes detection from a blocked app launch.

The regular app uses the `natural` setting in the [local scorer](HELLO-ADA-RECORDING.md). One model processes each live frame through two streams. The second starts with 160 ms of synthetic silence so it checks a different alignment, without delaying the microphone. Only the blended forms can cause a wake from this second stream. Matches within one second count once. The service still limits alerts to one every five seconds. The extra work may cost battery. Turn the option off to use a single stream.

The regular app and the studio preview remember the switch until you change it or remove the speech pack. The preview retains its earlier single-stream `joined` option. Changing the preference does not start the microphone, change permissions, authorize a draft or verify the speaker.

## Validation wake trial (Phase 38 A)

The private validation debug build also offers temporary profiles while listening is stopped. Those trials reset when the process exits. The detector processes 320-sample blocks.

The [synthetic replay](../scripts/score_wake.py) accepts the local verified assets/speech-models path using the [isolated worker environment](LAPTOP-SPEECH.md). It tests identical waveforms against four keyword configurations using the [sherpa keyword spotter](https://k2-fsa.github.io/sherpa/onnx/kws/index.html). The trial uses two synthetic voices at five speeds with and without a half-second pause. There are 20 attempts per simulated condition. Each cell gives detections and a descriptive Wilson 95% interval. Reused synthetic speech makes those intervals unsuitable for generalizing to a person or room.

| Profile | Clear | Soft | Noise | Echo | Far simulation | Overall / 100 | Immediate / paused, each / 50 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline | 8 (22–61%) | 12 (39–78%) | 6 (15–52%) | 10 (30–70%) | 0 (0–16%) | 36 (27–46%) | 16 / 20 |
| Two blanks | 12 (39–78%) | 13 (43–82%) | 6 (15–52%) | 10 (30–70%) | 0 (0–16%) | 41 (32–51%) | 21 / 20 |
| Threshold 0.35 | 12 (39–78%) | 16 (58–92%) | 11 (34–74%) | 16 (58–92%) | 1 (1–24%) | 56 (46–65%) | 25 / 31 |
| Alternate vowel | 0 (0–16%) | 0 (0–16%) | 0 (0–16%) | 0 (0–16%) | 0 (0–16%) | 0 (0–4%) | 0 / 0 |

Zero false wakes for each profile on just 37.79 seconds of negative phrases gives a point estimate of zero per hour and insufficient exposure for any safety conclusion. This CPU test excludes the phone microphone, Android scheduling and the live five-second cue cooldown. No candidate passes. Keep the default unchanged. The phone trial requires independent tuning and held-out sessions, 20 attempts per real setting, at least 90 of 100, no setting below 16 of 20, a minimum of 24 hours of consented negative exposure with at most one false wake per day, cluster review and a battery check.

### Optional personal comparison

Only after a deliberate decision to enroll, use a dedicated, access-restricted, encrypted local directory outside this repository and any sync root. Use separate positive and near-phrase negative clips from fully consenting speakers, captured explicitly, never a background recording. Each must be a single isolated utterance in a unique 0.5–5 second mono 16-bit 16 kHz PCM WAV. Use neutral filenames and pseudonymous room, day and session codes. Use a private enrollment.json object with version 1, consent true and a clips array. Each clip names file, label (wake or negative), split (tune or held), day, room and session. Include three or more examples of each class for tuning and at least one of each in independent holdout days, rooms and sessions. Additional examples are essential for meaningful results.

Use the isolated speech interpreter with [score_wake_owner.py](../scripts/score_wake_owner.py) and arguments `--enroll <absolute-private-folder>`. The worker trains two small spectral templates and a rejection radius on the tuning set. It outputs aggregate holdout counts and exits without exporting a detector. This is an offline comparison of isolated words. It cannot establish always-on reliability, cannot fix a missed detection as a downstream verifier and cannot replace the shipped detector. Remove the private folder and any independently retained copies after testing. No owner training was performed here.

The in-memory synthetic template probe fit four isolated targets and four difficult negatives synthesized at different speeds. The same synthetic voice at four previously unused speeds triggered on 4/4 targets and 0/8 negatives. A second synthetic voice triggered on 0/4 targets and 0/8 negatives. These tiny trials demonstrate sensitivity to a particular speaker. They do not establish identity or live detection accuracy.

## Talking to ADA after Hello Ada

In the regular private app, a wake on an unlocked phone opens the listening chat, says “What do you have in mind?” in the selected voice and then records one turn. The microphone opens only after the greeting has finished, and playback pauses the wake listener, so ADA does not record her own words. A short vibration marks the moment she starts listening. The turn ends after five quiet seconds, with a countdown under the message box. Talking again resets it. Tapping **Stop** ends it at once and keeps the words for a look instead of sending them. A turn longer than a minute also waits for Send. Eight seconds without words ends it and sends nothing. Opening ADA again during the greeting, such as from her notification, starts the greeting over if it is within 12 seconds of the wake. Once she is listening, a turn that is cut off does not start over. A lock, a call, a second display or leaving the chat discards the recording.

- **Sent without a tap:** requests of two words or more, when the server advertises `ada-hands-free-v1`. They use the separate route described below, stay marked as unreviewed speech, and use no saved memory or documents. A later spoken request in the same chat can follow up on them. They are never included in a typed or reviewed request, and neither they nor their answers can become evidence. ADA reads the answer aloud while the phone stays unlocked with ADA in front. **Stop** beside Send ends the recording or the reading. With the [stronger listening model](../ops/speech-runtime/README.md#stronger-listening-model) on the phone, the same place shows a microphone. It starts a reviewed recording that ends after a pause and never sends by itself. ADA reads her answer to such a message aloud too, unless **Answer aloud when I speak** in Voice is off. Typed messages get a silent answer.
- **Waiting for Send:** single words, requests that mention email, calendars, meetings or actions such as send and delete, and everything when the server setting is off. The words appear in the message box as a normal reviewed draft. With connected accounts on for the server, mail and calendar words are never kept as a draft. A calendar question is answered in the chat and aloud instead, see [questions from Chat](GOOGLE-CALENDAR.md#questions-from-chat).

With ADA in front, Hello Ada pauses while the keyboard or another app records, and listens again about a second after it ends. ADA does not start over an unfinished message or a saved voice draft. It needs continuous recording. **Talk to ADA after Hello Ada** in Voice turns it off, and the earlier behavior returns. A locked phone still only vibrates, and nothing waits for the unlock. `ADA_HANDS_FREE_ENABLED` is off by default on the server.

## Validation hands-free chat (Phase 38 B)

This opt-in requires the private speech validation debug build, migration 0024, a server advertising `ada-hands-free-v1` and a current owner device credential or login. The live Phase 33 D and 38 A gates remain outstanding. No change to the default push-to-talk path.

Open the selected chat on a single unlocked display, arm Hello Ada, then enable hands-free for this chat. A foreground wake reserves one owner-wide response lease. Wait for the tone before speaking. A lost lease, call, lock, busy audio, empty input or a missing capability leaves the reviewed mic available. A background cue only leads back to the app. It never replays an utterance on unlock. Stop a capture with Cancel listening and use the existing generation Stop after submission. End a turn with a pause. One-word, ambiguous command-shaped and long turns require separate reviewed input. Google requests are outside this saved protocol. A word filter is a conservative guard for obvious requests, not a semantic classifier or a grant to run tools.

The encrypted recovery journal saves a pending spoken request before submission. On interruption it polls that ID. A missing or failed submission can be discarded. Recovery never posts it as typed text or upgrades its trust. Hands-free answers are not read automatically in this trial. Review as evidence displays the original words, then a separate tap makes an explicit note linked to the unchanged spoken source. Chat, trace and prompt retention still apply to the original exchange. There is no voice authentication in this adapter.
