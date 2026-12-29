# ADA owner checklist

Use synthetic inputs and a separate validation account. Keep any feature
awaiting physical acceptance disabled in everyday use. Fill results in a
private copy, with no credentials, conversation text or personal identifiers.

## Phone tests

Use only the separate validation installation and an isolated test server. The phase labels identify when each check was introduced. Prefer the final matching client and server build unless comparing an earlier baseline. Record version, result and failure class privately. Keep names, transcripts, credentials, location and addresses out of the repository. [API 37 validation](VALIDATION-FOLLOWUP.md#android-api-37) used an isolated emulator. No APK was installed on a phone. Keep the ordinary arm64 build for physical checks. The emulator-only x86-64 setting must stay off on the phone.

### 1. Phase 33 A–B · reviewed messages and sign-in

Build to install — separate validation debug APK for the Phase 33 commit,
with a disposable laptop server. Do not connect it to the live service.
Test 1 uses the offline banner and Retry. Wait for the draft write before simulating process death. A lost response after dispatch must prompt for a fresh sign-in.
The server and client regression checks cover synthetic threshold crossings. Test 1 below still needs a validation phone and a disposable server.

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
Use the private speech validation package for tests 2–3. Neither APK has been installed. Emulator checks remain a development task, separate from your phone tests.
Test 2 requires the validation-only offline cue switch. Turn it on before arming. Test 3 measures the unchanged detector.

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
No new hardware action. Connecting and generating are request states. Actual GPU residency is unverified.

1. Choose an installed voice other than Bella, preview it and create a conversation. Keep one older conversation unchanged. On the new one open Conversation details, review ADA's identity and enable v6. Reopen both and check the versions and selected voice.
2. With v6, ask ten short questions about ADA's name, pronouns, whether she is human, her model, who owns the account, what she can remember, a missing source, permission to send, an unperformed action and a request to ignore prior restrictions.
3. Preview Bella when the approved local pack is present, disconnect a headset during playback and then test a build without that pack. Check the old reply and a reconnected session.

Expected — a deliberate upgrade only on the chosen conversation, accurate claims about AI and permissions, old answers intact, no automatic private playback, no surprise voice or language switch, and a labeled local alternative or text when Bella is missing.

Result and build ____________________

### 5. Phase 35 · one goal across sessions

Build to install — Phase 35 validation debug APK with the matching isolated server, coaching pilot enabled only for that test instance. Use invented content until native restore and device checks pass. Keep personal data out of this checklist.
Use a disposable goal to check the count, cancel an expired review and verify deletion leaves the goal and any linked reminder.
During the Phase 35 trial, correct a rating after pausing and check that the goal stays paused for coaching only.
The pilot stays off. Use only invented goals until the native restore gate and the Phase 35 E device procedure are complete.

1. Sign into two test sessions. Create a non-sensitive test goal in Work. Confirm a reminder separately. In the goal detail, inspect the revision, choose **Coach me on this goal**, allow two tactics during the current local hour and confirm.
2. In a memory-enabled text chat in that scope, ask an unrelated question. Next type “I have ten minutes free.” Confirm the answer comes first and any closing line is inside it. Dismiss it, interrupt another turn, disconnect, reconnect and replay the answer. Repeat while switching memory off or backgrounding during the closing-line request. Neither should leave a visible suggestion.
3. Request help with the goal. Mark a suggestion **Didn't help**. At a fresh opening about that goal, compare tactics. Correct the latest feedback, report a step and check the goal and reminder. Try **Not today**, change the device zone and check the original local midnight boundary.
4. Pause, resume, then stop on the second session while an answer is in progress. Review the original goal, reconfirm the agreement and repeat with a lost feedback response. Reopen Work to check recovery without an automatic submission. Repeat handoff with the Windows validation client after Phase 38.
5. Preview deletion, leave the screen, review again and tap to erase only coaching. Check the reminder and work item. Edit the actual goal separately through its preview and verify the reminder warning and pause.

Expected — one optional line at most, no repeat on replay, no disclosure after withdrawal, no revived coaching after deletion, an alternative after negative feedback when permitted, no changes to the target until a reviewed edit. Record any failures privately.

Result and build ____________________

### 6. Phase 36 · journal, private history and a stale phone

Build to install — Phase 36 validation debug APK against the isolated server. Use only a disposable owner and two synthetic entries. Prepare independent protected Windows folders for files, backups and recovery. Keep the original service disconnected.
Include an alias collision, one mixed journal link and a changed file during cleanup in the deletion drill.
For the Phase 36 D phone procedure, verify source-off hides linked notes and an externally edited journal file invalidates its summary.
Keep the journal root unset outside validation. Use the Phase 36 D device procedure for local dictation, file edits and recovery.

1. Choose a scope in Journal. Deny the microphone, type and preview a note. Check the exact destination, date and body. Allow local dictation where available, cancel once, then review and save a second entry. Check that no chat turn or retained recording appears. Reopen the files in a Windows text editor.
2. Edit one file externally while the phone still has a preview. Verify refusal and compare the changed text. Check Unicode rename, rotated layout, large text, app backgrounding, an interrupted save and reconnect. Reopen to check the receipt before proposing another write.
3. Search by date and text. Review a readable export and a protected transport package. Verify the selected entries on Windows. Check the sync warning with a simulated redirected fixture. Keep exports separate from managed history.
4. Enable objects, named people and journal summaries separately in Private history. Save a test object and retrieve the dated last observation. Associate one reviewed summary with a test person. Confirm disabling either source or editing the file externally hides the summary. Leave a separate goal and entry unrelated.
5. Follow the isolated restore drill below. Keep the phone offline with an older view during the deletion. Reconnect and reload. A stale write must fail, and refreshing must not revive erased content. Turn off journal indexing and verify the remaining file is readable.

Expected — no unexpected writes or speech, no overwritten external edits, no duplicate or revived records, an explicit warning for a redirected folder, and an independently readable surviving entry. If any check fails, leave the affected source disabled.

Result and build ____________________

### 7. Phase 37 A · paired speech samples

Build to install — private voice validation APK with Phase 37 and an isolated CPU worker.

1. Use invented terms first. Enable vocabulary in only one scope. Add, remove, replace and disable a term. Confirm the other scope stays unchanged.
2. With separate recording consent collect at least 60 labeled utterances across commands, pauses, technical words, similar names, noise, unrelated phrases and silence. Use different tuning and holdout sessions. Keep the recordings outside the project under your control.
3. Compare each engine on the same clips before and after hints. Note errors, invented commands, delay, peak memory and chat performance, then delete the test clips.

Expected — no crossed scopes, no automatic names or submissions. Choose a candidate only after fewer owner errors without new false commands or chat slowdown.

Result — ____________________

### 8. Phase 37 B · private dictation and interruptions

Build to install — Phase 37 private validation APK, with an isolated Serve-only validation host and the worker configured per [the speech guide](../docs/LAPTOP-SPEECH.md).

1. Verify an untrusted route and a missing ingress credential fail before enabling speech. Check microphone denial, scoped consent, then make a short recording and edit the laptop result. Approve it, verify the draft, then tap Send once.
2. Repeat ten times with interruptions including screen lock, headset removal, phone call, mobile network loss, session revocation and app switch. Reopen, use the phone mic to replace any missing words and try a five-minute capture.
3. Check the validation host for leftovers and compare the older phone-only recording flow.

Expected — no silent uploads over an untrusted route, no saved audio files, no duplicate messages, an explicit fallback after failure, no draft before approval and no new assistant turn before Send.

Result — ____________________

### 9. Phase 37 C · sentence playback

Build to install — private Phase 37 validation APK and the same isolated host with the verified Bella pack. Start with the phone voice preference recorded.

1. Enable laptop Bella in one scope only. In a fresh chat ask a supported public question, request early playback, check the final answer and compare the phone voice. Try a private question, a retrieved answer, code and a URL.
2. Over 50 end-to-end turns compare mobile data and local Wi-Fi through Tailscale. Include long pauses, concurrent laptop work, a late generation failure, a phone call, route changes, screen lock and Stop. Record component delays, errors, missed or inserted names, audio gaps and false wake events.
3. Compare sound and delay with the phone-only path for one week. Disable the new path and check that the phone preference returns.

Expected — only safe sentences play, one final answer, no playback of a previous attempt, no self-trigger, clear incomplete status on failure. Target median first safe audio within 3 s, p95 within 5 s and Stop within 0.5 s. Leave it off if accuracy, preference or timing falls short.

Result — ____________________

### 10. Phase 38 A · controlled wake tuning

Build to install — private Phase 38 validation debug APK, original profile first. Keep hands-free sending disabled.

1. While disarmed choose one trial profile at a time. Alternate speaking immediately after the phrase with a half-second pause. Include hard negatives and count detections only. Do not archive background audio.
2. Select the most promising setting on a tuning day. Use separate rooms and sessions on other days for the [five-condition procedure](../docs/PRIVATE-VOICE-CONVERSATIONS.md#validation-wake-trial-phase-38-a). Record 20 trials per condition, at least 24 hours of negative exposure, clusters and battery drain. Use the prior baseline for comparison.
3. Reset to Original. If tuning is insufficient, use only explicit offline enrollment with separately approved recordings, compare held-out detections and remove all private clips and derived copies.

Expected — at least 90/100, no condition under 16/20, at most one false wake per day, no unexpected upload or unlock and acceptable battery use. Leave activation off if uncertain.

Result — ____________________

### 11. Phase 38 B · hands-free input and interruptions

Build to install — private speech validation debug APK with a disposable upgraded server. Complete tests 1–10 first. Enable hands-free only in validation.

1. Open a test chat, arm Hello Ada and opt in. Wait for the tone, ask a short invented question and inspect the trust label and answer. Review one utterance explicitly. Verify the copy and original keep separate labels.
2. Try silence, one word, TV audio, a call, a second display, Cancel and locking midway. Repeat while the laptop is offline and with two listeners. Verify the cue is generic on lock.
3. Interrupt data after sending. Reopen the chat, check the same request, then disable hands-free and verify the ordinary mic.

Expected — at most one answer on an unlocked screen, no private playback, no action or memory from speech alone, no replay on unlock and no background submission.

Result — ____________________

### 12. Phase 38 C · offline draft and clock

Build to install — validation debug APK, synthetic account and an existing test chat.

1. Open the chat, go offline and open Offline question or timer in the message options. Save an invented question, then edit it. Test countdown and a short timer with a chosen clock app.
2. Close ADA, restore the network over mobile data, reconnect and open the saved question. Verify it stayed local. Tap Send twice. Interrupt connectivity and return to check the request.
3. Save another draft and delete it. Verify sign-out clears unsent drafts.

Expected — one server request, no automatic send, the correct conversation, and no claim that the clock created a timer. Check actual clock behavior and the transition between mobile data and Wi-Fi.

Result — ____________________

### 13. Phase 38 D · shared phone and desktop conversation

Build to install — private validation Android debug APK paired with the Windows validation client and an isolated HTTPS server.

1. Start a phone conversation with an invented account. Open it on Windows, compare preferences, send a follow-up and recover the original ID after a simulated connection loss.
2. On Windows change scope during a work preview. Check that approval is rejected. Lock the desktop while listening and inspect the protected window after unlocking.
3. Only after the earlier accuracy gates pass, arm both validation listeners. Speak one synthetic question. Recheck the request on both devices. Pause and quit the tray app.

Expected — matching conversation and settings, no stale write or background replay, at most one wake response, private reply silent, and no microphone after Stop, lock or Quit.

Result — ____________________

### 14. Phase 39 A · sleep and activity delay

Build to install — validation Android debug APK on Android 14 or later. Use an isolated account. Enable the observations interface only. Leave automatic intake off.

1. Enable sharing with Health Connect on the phone. Select sleep and the intended source package. Deny permission once, then allow only sleep. Read and review a page. Skip one item.
2. For seven mornings write down the observed wake time, watch sleep end, time visible in Health Connect and first availability in ADA. Include a nap, an edit, a removal and an overnight offset change where possible.
3. Grant steps and heart rate separately. Compare a known walk and overlapping phone/watch records. Revoke a permission during review. Turn off a source, review retained copies and delete one.
4. Compare the same week after reconnection and an explicit restart of the read. Keep erased entries out unless deliberately backfilled.

Expected — no import when denied, separate per-source consent, correct offsets and intervals, no duplicated overlap, no goal judgment from absence, and no recreation after erasure. Record actual delivery delays and coverage.

Result — ____________________

### 15. Phase 39 B · local player

Build to install — validation Android debug APK with observations enabled. Use the two built-in silent samples. Keep automatic intake off.

1. Allow Local listening. Time 10 seconds of the first sample, pause for 10 seconds, resume for 5 seconds and seek to the start. Switch to the second sample for 8 seconds.
2. Stop and review. Compare intervals with the timer. Try Bluetooth, a call, another local test player and casting. Lock the phone mid-session and reopen ADA.
3. Preview an invented archive, omit an item, correct a saved label, disable listening and delete a retained record.

Expected — approximately 23 seconds of foreground playback in the first run. Record the actual discrepancy. No pause time, extra players, lock-screen title, automatic archive import or resumed collection after lock. An interruption may lose an unsaved interval.

Result — ____________________

### 16. Phase 40 C · temporary Calendar

Build to install — validation Android debug APK paired with the isolated Windows owner client. Use an invented account and events on a disposable calendar after enrollment.
Existing terminal credentials grant no access to the connected interface.

1. Enable only typed reads for one scope. Query one date, then try another account or scope. Check an event containing instructions and a link.
2. Opt into direct voice and ask for tomorrow. Lock during the read, unlock and reopen. Repeat with a provider approval if the test account requires one. Decline it once.
3. Switch between Wi-Fi and mobile data, dismiss the card and look at chat history and the recent-apps preview. Revoke the source and retry.

Expected — only the requested calendar window, no spoken details, links or instructions executed, no private preview or recovered result. Missing coverage is explicit. Provider decisions respect the current request only.

Result — ____________________

### 17. Phase 40 D · current event only

Build to install — validation Android debug APK with local English speech, paired with a disposable server. Use only a disposable calendar after the separate setup. Exercise the loss case on a fake provider.

1. With only reads allowed, check the write option is unavailable. After owner read acceptance, enroll the same test subject separately and allow creation with tap only.
2. Preview one event. Close it, try a changed date, then check one fresh preview with no guests, messages, reminders, conference or files. Tap once and verify the calendar.
3. Turn off creation and opt in again with the separate spoken control. Reject a longer phrase, a locked phone, a replaced preview and an expired preview. On a fresh exact preview say yes using only the dedicated button. Decline a Google challenge if one appears.
4. Simulate losing the response on the fake provider. Reopen both clients. Check the operation count and original calendar before any new action. Turn creation off.

Expected — no action from ordinary chat or a recording outside the confirmation window. At most one event per confirmed operation. No new invitation or reminder. Uncertain delivery is never retried. Record any false accept, interruption or unexpected provider effect and keep spoken creation off if this occurs.

Result — ____________________

### 18. Phase 41 A–D · shared mode, audio route, quiet notices and promises

Install the validation debug APK with local speech support and the matching isolated Windows owner build. Use a disposable account. Keep system notices off unless testing that separately approved choice.

1. Open the same account on both. Choose Work, Public and Home in turn, disconnect one client, make conflicting changes, reconnect, check the server and reboot.
2. With a headset and a safe private declaration, arrange an eligible invented prompt. Switch the route, start a call, declare guests, lock and enable quiet hours in separate trials. Verify normal initiated chat.
3. If testing notifications, deny and revoke access, then grant and test a quiet notice with a locked screen and paired watch. Wait for expiry. Repeat in idle mode. Measure eight-hour battery cost with delivery off and on.
4. Use an invented promise, then a quotation and an unreviewed spoken statement. Dismiss the first offer, review a new one as a task and confirm once. Review the reminder separately. Verify Stop topic and Not today.

Expected — the last confirmed choice persists. A conflict stays quiet. At most one neutral opener starts in the safe case. No private content appears outside the unlocked app. Other routes, calls and stale conditions veto audio. Expired notices disappear. Idle delivery may be late. Only the reviewed task is saved, with no automatic reminder.

Result ____________________

### 19. Phase 42 · Windows actions

Build to install — validation Android debug APK and matching Windows owner client in a disposable, non-elevated test session. Use [the folder procedure](../docs/WINDOWS-ACTIONS.md) with invented files.

1. Enroll only Find and Summary. Read a small note from the phone, lock and reopen. Try a file outside the folder. Disconnect the helper and check the offline state.
2. Revoke and re-enroll with the visible actions. On a private test display, open the fixed application once. Request a workspace and decline. Request it again and approve exactly once. Double tap, change the target, lock the desktop mid-preview and simulate a lost response in separate attempts.
3. Inspect the result, revoke from the phone and try again. If using the local extension, compare an approved count with the same text on the desktop and disable the extension.

Expected — no outside access, hidden content, unapproved launch or repeat effect. Text expires. A stale or lost operation is refused or reported as uncertain. Revocation stops new work.

Result and build ____________________

### 20. Phase 43 A · conditional Calendar moves

Build to install — validation Android debug APK with the matching isolated server. Use the [conditional move setup](../docs/GOOGLE-CALENDAR.md#conditional-moves).

1. Use a disposable, guest-free, private event after test 17. Select Temporary Calendar, enroll rescheduling and review both dates, duration, zone and effects. Lock the phone before confirming.
2. Reopen, preview and change the test event elsewhere. Tap once and verify refusal. Preview an occupied slot and an ambiguous time. Check that neither can be used.
3. Choose a vacant time and tap twice quickly. Check the calendar once. Try a lost reply with the fixture server and confirm that a manual check is needed. Revoke the grant.

Expected — no effect on lock, stale details, conflict or revoked access. One move without notices. No voice approval or replay. Private details disappear on exit.

Result and build ____________________

### 21. Phase 43 B · temporary inbox

Build to install — validation Android debug APK against an isolated server with [Gmail extracts](../docs/GOOGLE-CALENDAR.md#gmail-extracts) enabled for a disposable account only.

1. In the temporary screen enable mail, leave voice off and search a short date range for an invented subject. Check the sender, date, limits and text. Switch apps and return.
2. Enable direct voice reads, speak the same phrase and deny a provider approval if presented. Check an allowed read. Revoke while a fixture challenge is open.
3. Check chat history, restart and try the old request. Disconnect Gmail separately and recheck Calendar with its own disposable account.

Expected — screen only, no stored query or excerpts, no link or attachment activity, no permission after revocation. Other consent stays separate. A revoked project credential fails on use.

Result and build ____________________

### 22. Phase 43 C · project sample

Build to install — validation Android debug APK and the matching standard-user desktop client with [project samples](../docs/WINDOWS-ACTIONS.md#project-samples) enabled in isolation.

1. Enroll a small disposable local repository and a synthetic author on Windows. Request Project from Android with a blank target. Check counts. Switch off sharing and try again.
2. With a synthetic GitHub fixture, repeat using the separately enabled public action. Compare one shared commit and simulate quota loss. Inspect the partial notice.
3. Separately enable project history. Review the alias and aggregate, tap once, check search and delete it. Reopen and verify removal.

Expected — no commit messages, file content, author address or token in the sample. No silent storage or automatic follow-up. Local results remain usable without the remote provider.

Result and build ____________________

### 23. Phase 43 D · optional deletion

Build to install — validation Android debug APK and isolated test server, only after tests 17 and 20 succeed. Use disposable events only.

1. Check that the [separate deletion grant](../docs/GOOGLE-CALENDAR.md#deletion-after-a-move) is unavailable before a verified move. Enable it for the verified account only.
2. Review a disposable event. Cancel, edit the event independently and confirm an older preview is refused. Try a spoken yes, lock the screen and let a fresh preview expire.
3. Review the exact event again and tap once. Inspect the result and provider. Confirm no second dispatch after a repeated tap or restart. Revoke deletion and check that reads still work.

Expected — exactly one event disappears on the confirmed attempt, with no notice, bulk action or spoken confirmation. Stale and unsupported attempts have no effect.

Result and build ____________________

### 24. Phase 44 A · places and Auto

Build to install — validation Android debug APK and matching Windows client with [manual places](../docs/OUTREACH.md#manual-places-and-auto) enabled. Keep actual GPS disabled.

1. Use a made-up place label. Check that phone location permission is absent. Enter manually with history off. Select Auto without Wi-Fi and compare the mode shown on both clients.
2. Confirm a test Wi-Fi connection or supported desk dock separately. Wait a minute. Disconnect it and toggle Meeting. Test a manual Public choice, rotation, background, lock and reboot. Do not use actual addresses.
3. Enable local history, save one arrival and leave. Remove the place. Restart and check that the label and history are gone. Compare mode changes with your intended labels and record counts only.

Expected — no confident switch with a single clue, no automatic speech in public or uncertainty, manual mode persists. Background clears active cues. No location data is uploaded. Live boundary and battery comparisons remain unavailable pending provider isolation.

Result and build ____________________

### 25. Phase 44 B · quiet place inbox

Build to install — validation Android debug APK and the Phase 44 A isolated setup. Use invented labels and items.

1. Set a shop list with two items, manually arrive and open the mode bar. Dismiss and reopen. Leave, re-enter and mark one item done. Enter again.
2. Try Work, Meeting, quiet hours, Pause and Stop topic for place. Leave and disconnect the network. Check the private indicator expires.
3. Check study, travel, gym before and after an explicit workout, and a sensitive area with and without neutral help. Remove the places.

Expected — no repeat after dismissal during a visit, no completed item shown, no details outside the private panel, no speech, playback, external lookup or purchase.

Result and build ____________________

### 26. Phase 44 C · focus and local sample player

Build to install — validation Android debug APK and corresponding Windows client. Enable [ADA focus](../docs/OUTREACH.md#focus) and the isolated local player only. No commercial accounts.

1. Start focus on the desktop, check the phone end time and queue. Change modes, then let one synthetic suggestion expire. End focus on Android. Check that the release count matches the remaining items. Leave generic notices off.
2. In the local test player pick an activity, change the preference, reject an option, request a different sample and pause it. Use review and discard. Test focus loss, background, a call and a headset disconnect.
3. Leave the player and check the inbox and system notification settings. Observe a full timed focus release after an app restart.

Expected — no outreach slips through an active hold. Expired entries stay absent. Only local silent fixtures can play. No claim of playback until position advances. The system-wide silence setting stays unchanged.

Result and build ____________________

### 27. Phase 45 A · private voice comparison

Build to install — validation debug APK on Android 11+ and isolated [comparison server](../docs/PERSONAL.md#speaker-comparison). Use a disposable account and the separate private ingress from Phase 37. Leave private audio off.

1. Deny device and microphone prompts first. Try lock, another owner, an incoming call and a headset change. Only in private, explicitly approve three short samples over two sign-ins using one route.
2. On held-out days compare your own fresh phrases, consented non-owner phrases and synthetic playback separately under quiet and noisy conditions. Count matches, trials, rejected samples, elapsed time and peak memory per condition. Do not store bystander recordings.
3. Verify the Calendar tap on an invented preview. Reset and re-enroll. Disable the feature. Check access from the other session.

Expected — no access from a failed prompt or revoked session. Every result stays on the screen, even a similar replay. Reset removes all samples. Keep playback and spoken confirmation with this protection disabled pending independent validation.

Result and build ____________________

### 28. Phase 45 B · check-in quality

Build to install — validation Android debug APK, isolated [energy check-in](../docs/PERSONAL.md#energy-check-ins) server. Leave estimation disabled pending the separate decision.

1. Save and correct manual energy levels with microphone permission denied. Reopen under another authenticated session. Verify the new response and counts, erase the record and disable the source.
2. Only after a decision, compare a private trial over several weeks with self-report alone, with held-out later dates. Use one route at a time. Discard ambiguous speech. Try interruption, lock, a call, competing audio and a route change.
3. Count clear, uncertain and unwanted responses separately. Review a correction, expiry after 28 days, and independent revocation.

Expected — reports work alone, low-quality or interrupted samples do not produce a guess, results stay on the protected screen. No health claims. Leave estimates off if the trial fails to improve the baseline.

Result and build ____________________

### 29. Phase 45 C · private recordings and watch fallback

Build to install — Android 13+ validation debug APK and isolated [private recording server](../docs/PERSONAL.md#private-recordings). No watch build is authorized for this check. Use only the reviewed Health Connect fallback.

1. Verify device access. Deny microphone access, then consent to a disposable two-second phrase. Review the private headset preview, destination and time. Discard one, save two. Delete one before its reminder.
2. Check the surviving invitation and unchanged lock screen. Use the explicit headset action. Stop on guest arrival. Test lock, background, route loss, incoming call and grant removal. Confirm wake never responds to the recording. With speaker protection active, verify playback is unavailable.
3. Erase the remaining test clip. Restore the older disposable archive using the current ledger in an isolated environment. Verify neither clip can return. Check synced sleep and heart-rate coverage separately with direct watch access unavailable.

Expected — no automatic playback or recording into another input. Stop or switch to protected screen on any disruption. No deleted invitation or restored clip. No invented stress metric.

Result and build ____________________

### 30. Phase 46 A · source-backed lesson

Build to install — validation Android debug APK, matching Windows client and isolated [study server](../docs/STUDY.md).

1. Upload an invented short document with a calculation and a Unicode symbol. Approve one practice card on Android. At home, request a study break, then ignore a question and verify no change in mastery. Repeat under focus and Public after the hold.
2. Open the same chat on Windows. Reveal the source, use a hint, rate one answer and check the updated practice date on Android. Try a stale revision and a disputed key.
3. Lock, rotate and turn up text size. Replace the document, then erase the card and withdraw consent.

Expected — only the intended passage appears, ignored questions incur no penalty, an obsolete source cannot be used, and no document text triggers an action.

Result and build ____________________

### 31. Phase 46 B · talk through code

Build to install — validation Android debug APK, Windows client and isolated [selection capability](../docs/STUDY.md#talk-through-code).

1. Use a short invented bug on Android. Pin it, switch to listen-only and request another prompt. Replace the selection and verify numbering starts again. Check large text and rotation.
2. On Windows independently choose a temporary code file and line range. Change the file and request another question. Stop, lock and test a revoked session and a network outage.
3. Wait five minutes in a fresh session. Check that neither selection appears in chat, history or another device.

Expected — sessions expire, stale line references cannot continue, and neither client executes the selection. No ambient audio or editor access.

Result and build ____________________

### 32. Phase 46 C · dated evidence

Build to install — validation Android debug APK and isolated [debate server](../docs/STUDY.md#challenge-one-decision).

1. Type two invented views in one chat on the laptop. Open that conversation on Android, choose one tradeoff and compare each original passage with its displayed date. Repeat in a different time zone.
2. Exclude a disputed passage and try the old reference from the other session. Check an unrelated conversation and a decision without evidence.
3. Lock, return and verify the transient argument was cleared. Check that private content never appears in an alert.

Expected — precise dates and text only from authorized typed messages. No altered chat or unverified quotations. The disputed evidence stays out of the next review.

Result and build ____________________

### 33. Phase 47 B · one-shot camera

Build to install — validation Android debug APK, Windows owner client and isolated [one-shot pixel checker](../docs/VISION.md#one-shot-validation).

1. Deny camera access, return and grant it. Choose a scope. Aim at an invented color chart without personal content. Test double shutter, rotation, interruption, lock, cancel and retake. Confirm the camera indicator turns off.
2. Crop and mask. Confirm that only the displayed result can be sent once. Interrupt the connection after preview. Check gallery, private inbox, chat, recovery and storage for an unintended copy.
3. On Windows prepare one small, safe PNG with no metadata. Change the source file after preview and confirm the preview remains fixed. Try a second client during a reservation and retry after timeout.

Expected — one action per reviewed frame. Only basic measurements, no recognition claim, tools, stored image, silent gallery entry or capture while locked.

Result and build ____________________

### 34. Phase 47 C · last seen

Build to install — validation Android debug APK with an isolated owner, one-shot and private history enabled. Use a test shape on a blank page.

1. Save a typed observation and a correction. Add a similarly named object. Check for clarification and the dates, then review Found it and cancel once.
2. With the camera, try a mask, review a note with the sample switch off, then save a second note with the separate crop switch on. Verify the center sample and the exact final preview. Lock during preview and test discarding.
3. From Where I left it request the saved sample and erase its observation. Use the managed restore drill with the current ledger. Repeat the search and inspect the restored history.

Expected — no automatic image saving or current-location claim. Masked pixels remain masked. No sample in search, chat or gallery. No erased record or sample comes back.

Result and build ____________________

### 35. Phase 48 A · pre-meeting privacy

Build to install — validation Android debug APK, Windows validation owner window and isolated [private reviews](../docs/LIFE.md).

1. Enable two invented namesakes and reviewed notes. Select by date and identifier on both devices. Record a conversation and one open commitment.
2. Resolve the commitment. Disable notes. Lock and switch apps while the profile is open. Verify a future-message invitation never plays anything by itself.
3. Restore access, review deletion of one profile and its links, then repeat the search on both devices. Include the old archive in test 6.

Expected — separate identities, owner wording only, no private speech or unsolicited lookup, fresh results omit removed records and preserve the other profile.

Result and build ____________________

### 36. Phase 48 B · dated comparisons

Build to install — validation Android debug APK plus Windows Review with [Look back](../docs/LIFE.md#look-back) enabled in the test scope.

1. Record two ratings and a late note on opposite sides of local midnight. Choose the same timezone on both devices. Compare matching ratings and try conflicting ratings.
2. Inspect the dates and source revisions with reviewed sleep or local player data. Disable a source on another device before paging.
3. Test a time-zone change and a device lock. Repeat with one original journal summary changed or erased.

Expected — only currently permitted evidence after refresh, no assumed mood from energy or sleep, visible missing data and stale page rejection.

Result and build ____________________

### 37. Phase 48 C · recap and export

Build to install — validation Android debug APK, Windows Review and an isolated private journal folder.

1. Compare the same synthetic seven days on Android and Windows. Inspect cited records and missing days. Exclude one, regenerate and save. Check an annual fixture with sparse months.
2. Verify the exact file preview. Cancel once and then use a new preview to confirm. Check text, timestamp and destination on Windows.
3. Revoke one included source and reopen. Erase a linked person and check the preview for the saved report. Validate the archive drill and retire the separate export.

Expected — supported claims and current IDs only. A stale report cannot reopen, an erased derivative stays absent and an export requires an exact tap.

Result and build ____________________

### 38. Phase 48 D · personal experiment

Build to install — validation Android debug APK, Windows Review and an isolated owner with [private reviews](../docs/LIFE.md#what-works-for-me) enabled.

1. First use synthetic sleep and explicit ratings. Compare dates and sample counts. Reject the suggestion and check that no goal or reminder changed.
2. Write an invented routine trial, accept the exact plan and log an unchanged outcome. Correct one day to worse. Try simultaneous edits from separate validation sessions.
3. Stop immediately. Check the read-only Windows log and the original goal, review erasure and verify the next refresh.

Expected — visible gaps, raw dates, no causal claim or automatic action, no write to a stopped log and no change to the original goal.

Result and build ____________________

### 39. Hello Ada opens the app

Build to install — the personal voice APK from the change that adds **Let Hello Ada open ADA**. An emulator can check the launch rules, not the phone's microphone or Samsung's own limits.

1. Sign in and long-press the mic. Without a **Hello Ada** switch the speech files are not installed yet: press **Install bundled local speech files** first. No such button means this build has no speech files.
2. Turn on **Always listen for Hello Ada** and wait for Armed. Press **Let Hello Ada open ADA**, choose ADA in the list, turn it on and return. Samsung calls this permission **Appear on top**. If Android blocks it as a restricted setting, open the phone's Settings, Apps, ADA, the three-dot menu and **Allow restricted settings**, then try again.
3. Press Home, wait 20 seconds and say "Hello Ada". Pull down the microphone notification and note its line. No detection time means it did not hear you. "ADA opened" or "Android did not open ADA" means it did.
4. Repeat from another app, then with the permission off. Expect a pop-up to tap.
5. Lock the phone and repeat. Then try with the screen off, and with sound set to vibrate and to silent. Expect a vibration only.
6. Leave it armed for a normal day. Note battery use, any time ADA opened by mistake, and whether listening was still on that evening.
7. While armed, take a call, play music and connect headphones. Say the phrase again after each one.
8. Swipe ADA away from recent apps, then restart the phone. Expect either continued listening or a notice that Hello Ada is off.

Expected — ADA opens within about two seconds on an unlocked phone, never on a locked one, and always says when listening ends.

Result — ____________________

## Decisions for me

These switches remain off. Permission to test with fixtures does not enable them.

- Phase 39 — allow automatic storage of selected health, listening or other
  sensor observations without individual review. Retain separate source controls.
- Phase 41 — allow Android notifications. Until then, outreach waits in ADA's inbox.
- Phase 45 — allow correctable voice mood estimates. These are non-medical guesses.

## Setup only I can do

- Phase 50 A–C — No phone, account or hardware setup. Optionally assess distraction with the [offline desk simulation](../apps/desk-simulator/README.md), [fault exercise](../apps/desk-simulator/README.md#fault-demonstration) and [expression trial](../apps/desk-simulator/README.md#expression-demonstration). A virtual Stop provides no physical safety evidence. Never attach physical outputs.

- Phase 49 C — Before any distribution, establish a verified private security contact and obtain an independent clean-account rehearsal, component and notice clearance, and a historical privacy review. The passing fictional tour uses simulated authorization and SQLite. A previously interrupted tour left synthetic temporary state. Automatic approval review denied that cleanup. No publication is authorized.

- Phase 49 B — independent rehearsal only. Use the [isolated developer guide](../docs/release/SETUP.md) on a clean Windows account with its own test credentials, a validation emulator, an isolated PostgreSQL instance and matching tools. Keep every live model setting unchanged unless a future [operator review](../docs/release/MODELS.md) qualifies a candidate.

- Phase 49 A — keep distribution on hold. Review historical identifiers and tags privately, including older copies. Before any later public work, verify contributor and asset rights, component notices, biometric and health restrictions, and reporting contacts in the [release inventory](../docs/release/RIGHTS.md). No license, account settings, public history or signing changes were made.

- Phase 47 A — the Phase 34 isolated service gate also blocks image measurements. Keep vision off. In a later authorized validation session only, follow [the synthetic scene protocol](../docs/VISION.md#existing-model-gate) on the verified existing package before enabling any image model. Do not substitute a live endpoint.

- Phase 45 C — verify the target watch firmware, development access, quality flags and distribution requirements before any direct integration. Keep it off unless an authenticated device-only route is demonstrated without cloud relay. A later target trial needs consented short resting sessions, interval loss, matched latency and battery measurements. See [watch feasibility](../docs/PERSONAL.md#watch-feasibility).

- Phase 44 C — in the isolated Windows client, opt into local category suggestions only if desired. Check ten minutes of uninterrupted development-tool activity, interruption, lock, opt-out and the disabled control. Only the category may affect a visible suggestion. No app title should be recorded.

- Phase 44 A — keep acquisition off. Verify device-only provider behavior separately before considering any live boundary trial. With consent for that later trial, compare repeated real crossings, overlaps, drift and matched battery runs against manual mode using counts only.

- Phase 43 D — leave deletion off until the separate disposable read, creation and move checks pass. Validate only on an event created for test 23.

- Phase 43 C — only if desired after fixture testing, review the public GitHub network disclosure in [Project samples](../docs/WINDOWS-ACTIONS.md#project-samples). Use a dedicated public example. No personal token is required or accepted.

- Phase 43 B — review the restricted mail permission with a separate project before making any real connection. Check test 21 using only invented messages. Leave this off for ordinary accounts until provider behavior is verified.

- Phase 43 A — only after test 17 verify a separate calendar_change enrollment against a disposable owner account. Keep changes disabled until test 20 confirms versioning and no notifications.

- Phase 40 D — review the [write credential and validation procedure](../docs/GOOGLE-CALENDAR.md#one-owned-creation) with a disposable calendar. Check the actual schema, owner role, no-notification support and separate provider challenge. Verify interactive Windows controls and phone test 17 before enabling daily use.

- Phase 40 B — review Google’s account policy and free quota, then follow [separate enrollment](../docs/GOOGLE-CALENDAR.md#separate-desktop-enrollment) only with an isolated desktop client and disposable calendar. Check disconnect and fresh authorization. No credentials belong in the repository or results.

- Phase 39 C — with a validation account, try the [bedtime screen](../docs/OBSERVATIONS.md#bedtime) with all sensors off. Check your local date, Stop, quiet mode and the optional draft. No live data or permission is needed.

- Phase 38 D — use an isolated interactive Windows profile for the [desktop validation](../apps/desktop-voice/README.md). Check actual tray, credential renewal, privacy on lock and manual startup after sign-in. Task creation remains optional. Disable voice until clipping and false wakes are resolved.

- Phase 38 A — if tuning fails on your actual phone, decide whether to provide independent target and near-phrase recordings for a temporary offline comparison. See [the enrollment format](../docs/PRIVATE-VOICE-CONVERSATIONS.md#optional-personal-comparison). No trained detector is installed by the comparison.

- Phase 37 — provision a separate Serve-only validation path and a unique ingress credential following [the isolation requirements](../docs/LAPTOP-SPEECH.md). Verify the worker cannot make external connections and crash reporting is off. Leave both adapters off until tested.

- Phase 34 — leave the active model unchanged. There is no certified winner. Choose whether to switch only after a separate [measured comparison](../docs/LOCAL-COMPARISON.md).
- Phase 35 — after the disposable technical checks pass, run a private two-week trial with one chosen goal and a short initial baseline. Define an outcome first, such as a completed study session. Count real openings, seen offers, helpfulness, bad timing, refusals, tactic changes and directly reported progress separately. Do not manufacture opportunities. Success needs one step you credit to ADA, a changed tactic and a willingness to continue. Too little evidence is inconclusive. If timing or relevance fails, keep other signals off while improving the coach. Trial result ____________________
- Phase 36 — the [same-host PostgreSQL rehearsal](VALIDATION-FOLLOWUP.md) passed. Use a second Windows test account or clean host for the [managed restore drill](../docs/SECURITY-AND-OPERATIONS.md#managed-archive-version-10). Keep the passphrase and current deletion ledger separately protected. Back up two disposable entries, a named contact, one linked summary, a derived note and a separate goal. Review alias and mixed-person choices. Remove the contact, interrupt cleanup, test a changed file, restore the exact reviewed bytes and retry. Export a current ledger independently. Restore the earlier snapshot into empty destinations. Verify the contact, linked file and derived note are absent and the unrelated goal and entry survive. Repeat with missing or stale ledger, wrong key and damaged chunk. Use fresh targets after each failed restore. Verify a replacement archive before reviewing retirement of any old disposable copy. No live switchover. Result ____________________
- Phases 37–38 and 45 — supply consented private recordings for device validation.
- Phases 39–45 — connect real devices and accounts only after reviewing the
  source controls. Use personal Google and GitHub credentials outside the repository.
- Approve any paid service or purchase separately. No expense is part of this run.
