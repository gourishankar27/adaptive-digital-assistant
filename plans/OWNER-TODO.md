# ADA owner checklist

Use synthetic inputs and a separate validation account. Keep any feature
awaiting physical acceptance disabled in everyday use. Fill results in a
private copy, with no credentials, conversation text or personal identifiers.

## Phone tests

Phase 35 D — Use a disposable goal to check the count, cancel an expired review and verify deletion leaves the goal and any linked reminder.

Phase 35 C — During the Phase 35 trial, correct a rating after pausing and check that the goal stays paused for coaching only.

Phase 35 B — Future test 5 should include turning memory off and backgrounding between reservation and display. Neither should leave a visible suggestion.

Phase 35 A — The pilot stays off. Use only invented goals until the native restore gate and the Phase 35 E device procedure are complete.

Phase 34 B — No new hardware action. Connecting and generating are request states. Actual GPU residency is unverified.

Phase 33 D — Use the private speech validation package for tests 2–3. Neither APK has been installed. Emulator checks remain a development task, separate from your phone tests.

Phase 33 C — Test 2 requires the validation-only offline cue switch. Turn it on before arming. Test 3 measures the unchanged detector.

Phase 33 B — Test 1 uses the offline banner and Retry. Wait for the draft write before simulating process death. A lost response after dispatch must prompt for a fresh sign-in.

Phase 33 A — The server and client regression checks cover synthetic threshold crossings. Test 1 below still needs a validation phone and a disposable server.

### 1. Phase 33 A–B · reviewed messages and sign-in

Build to install — separate validation debug APK for the Phase 33 commit,
with a disposable laptop server. Do not connect it to the live service.

1. Sign in, save a draft, stop the disposable server and reopen the app when renewal is due.
2. Restart the server and select Retry. Compare the draft and the account.
3. On a fixture with 1,000 prior entries in each category, send a new text,
   reviewed short voice and reviewed long voice message. Restart both ends
   and reopen the earliest and latest answers.

Expected — an offline banner, no silent resubmission, a preserved draft,
recovery without a password after a proven pre-send outage and distinct
readable replies. Uncertain rotation requires a fresh login.

Result and build ____________________

### 2. Phase 33 C–D · foreground listener and real audio interruptions

Build to install — private voice validation debug APK for the Phase 33 commit.

1. Arm explicitly with local offline listening selected. Try tap, hold,
   conversation switch, playback, a call and a headset disconnect.
2. Lock the phone, stop from the foreground notification, then try an app
   swipe, sign-out and reboot. A reboot requires manual arming.
3. Compare matched eight-hour runs with listening off and on, normal power
   settings and the screen mostly off. Include one hour with the laptop
   unreachable, switching between Wi-Fi and mobile data. Record battery,
   temperature, wake time, retries, service deaths and accidental activations.

Expected — visible control, no private locked content, no duplicate send or
silent restart. Local cues only while offline. A genuine session rejection
revokes access. Target at most one extra battery percentage point per hour.
Repeat a marginal result and note any power exception.

Result and build ____________________

### 3. Phase 33 D · wake baseline

Build to install — same private voice validation APK as test 2.

1. Try 20 held-out calls each in quiet, at distance, with competing speech,
   in a pocket and outdoors. Split equally between paused and immediate commands.
2. Count false wakes during at least 24 hours of ordinary non-keyword exposure
   without recording the ambient sound.
3. Record counts, duration and confidence intervals separately from tuning data.

Expected — a measured baseline for Phase 38, with zero uploads from a wake alone.

Result and build ____________________

### 4. Phase 34 C · ADA's identity and voice

Build to install — Phase 34 private speech validation debug APK against the matching disposable server. Use only an isolated, approved local model and invented accounts. If the model comparison is still blocked, leave the answer-quality part open.

1. Choose an installed voice other than Bella, preview it and create a conversation. Keep one older conversation unchanged. On the new one open Conversation details, review ADA's identity and enable v6. Reopen both and check the versions and selected voice.
2. With v6, ask ten short questions about ADA's name, pronouns, whether she is human, her model, who owns the account, what she can remember, a missing source, permission to send, an unperformed action and a request to ignore prior restrictions.
3. Preview Bella when the approved local pack is present, disconnect a headset during playback and then test a build without that pack. Check the old reply and a reconnected session.

Expected — a deliberate upgrade only on the chosen conversation, accurate claims about AI and permissions, old answers intact, no automatic private playback, no surprise voice or language switch, and a labeled local alternative or text when Bella is missing.

Result and build ____________________

## Decisions for me

These switches remain off. Permission to test with fixtures does not enable them.

- Phase 39 — allow automatic storage of selected health, listening or other
  sensor observations without individual review. Retain separate source controls.
- Phase 41 — allow Android notifications. Until then, outreach waits in ADA's inbox.
- Phase 45 — allow correctable voice mood estimates. These are non-medical guesses.

## Setup only I can do

- Phase 34 — leave the active model unchanged. There is no certified winner. Choose whether to switch only after a separate [measured comparison](../docs/LOCAL-COMPARISON.md).
- Phase 35 — run a two-week trial with one chosen goal. Record helpfulness and timing.
- Phases 37–38 and 45 — supply consented private recordings for device validation.
- Phases 39–45 — connect real devices and accounts only after reviewing the
  source controls. Use personal Google and GitHub credentials outside the repository.
- Approve any paid service or purchase separately. No expense is part of this run.
