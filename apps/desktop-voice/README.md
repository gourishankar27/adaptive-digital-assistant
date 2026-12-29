# Optional Windows voice and tools client

Use [ADA for Windows](../windows/README.md) for the main desktop interface. This Python client covers additional speech and tool tests. Start this client separately when needed. Each has its own session and tray icon.

This preview needs the private ADA HTTPS origin, a password account and an interactive Windows x64 desktop. Use a synthetic account for tests. It cannot connect to a model server or database. It never opens the admin dashboard. No microphone or automatic sign-in on startup. The phone and desktop share the server conversation, work and journal identifiers.

## Daily use in the preview

Double-click [ADA.pyw](ADA.pyw) with CPython 3.12 x64 and Tk installed. The window can suggest this computer's Tailscale HTTPS address if the local Serve configuration matches the private ADA proxy and has no public Funnel. Check that address before signing in. For this laptop's own matching hostname the desktop can connect over its Tailscale IPv6 address while keeping the original TLS hostname and certificate checks. Another server uses normal DNS.

**Close** and **Hide to tray** keep ADA in the notification area. Click its icon or launch a second time to reopen. Right-click for Write a message, Pause listening, Lock ADA and Quit. Your account controls collapse after sign-in. Use **Account** to get them back. Ctrl+L focuses the editor and Ctrl+comma toggles the account panel.

| Tab | Controls |
|---|---|
| Chat | Conversation history, style, talk and stop |
| Plan | Work, task preview, promise review and focus |
| Journal & life | Entry list, draft preview and life review |
| Tools | Calendar, desktop, study, images and selected code |
| Modes & inbox | Shared mode, pause, inbox and topic controls |

The desktop process and API server have separate lifetimes. Closing this window does not stop the service. Quit desktop ends the tray process. This client works with existing conversations and does not provision a server or start a model.

For a hidden launch, use `pythonw apps/desktop-voice/window.py --tray --local-tailnet`. The optional startup task below uses both flags. It starts the window only in this user's Windows session. The default shortcut uses the standard library and has no local speech pack configured. Follow the speech section to enable desktop dictation. The Android preview has a separate speech runtime.

## Start manually

1. Use CPython 3.12 x64 with Tk. The typed window uses the standard library. From the checkout run `python apps/desktop-voice/window.py` with that interpreter, in a disposable Windows profile for evaluation. Check the server certificate and address before entering any credentials. Type the origin and use Sign in. Re-enter the same origin to Resume. Do not enter a provider URL.
2. Select an existing conversation. History shows both speakers and marks unreviewed input. Style shows the effective server preferences. Send uses the selected chat with evidence retrieval off. Work and Journal request only the current scope. To save a task or a journal entry, type the content, choose its Preview, inspect the exact change, then Confirm shown preview. A new selection, lock, edit, expired review or changed content invalidates confirmation. No rich links or tool commands are executed.
3. If Send times out use Check reply. Pending identity and the original ID travel with the protected renewal credential. The app retrieves status without resubmitting. An unknown or missing ID stays uncertain. If it cannot be reconciled, check the same conversation in the phone client before deliberately signing out and starting over. Rejected authentication or expired access requires sign-in or explicit Resume. A failed connection before a refresh request preserves the saved sign-in. Once sending may have begun, the old refresh credential is never replayed.
4. Double-check history on the phone. This first window lists up to 50 chats, 100 messages per chat and the first server page of work and journal entries. It cannot create a new conversation. Private answers appear only on screen. Use [Mode and outreach](../../docs/OUTREACH.md) to make a shared choice or pause. Windows stays quiet. Check mode reloads a conflicting or unconfirmed value. Inbox displays active topics without their private content. Review promise checks the most recent owner message before offering an editable goal or task.

## Optional speech and startup

Use an isolated interpreter, separate from the server. The optional [lockfile](requirements.lock) repeats the exact CPU wheels in the [speech lock](../../scripts/speech-windows.lock). Install only with `--require-hashes --only-binary=:all:` in the dedicated environment. Supply `--models` pointing at a local verified pack prepared by [the private staging tool](../../scripts/prepare_private_voice.py). The client reuses only the standalone catalogue checks and local speech loader in [speech_native.py](../../src/ada/speech_native.py). No provider, data access layer or server dependency is loaded.

Talk starts one local turn. Pause to finish. Read the recognized text and correct it before Send. Stop listening discards the capture. Windows uses a tone and silent replies during validation. Automatic wake needs both `--validation-wake` and a hands-free capable server. It is restricted to synthetic validation until the live gates pass. One explicit arming ends after one turn. Use the tray to open or pause. Hide does not disarm a deliberately armed listener. Lock invalidates the session and clears displayed data. A generic tray tooltip carries listening state only. Check the identity again after unlocking. Quit stops the client.

Use [startup.ps1](startup.ps1) with `-Mode Plan -Python <local-pythonw-path>` to review the interactive per-user [Task Scheduler](https://learn.microsoft.com/en-us/powershell/module/scheduledtasks/register-scheduledtask) action. Install and Remove are separate explicit modes with confirmation. They never configure the ADA server, automatic voice, passwords or elevated access. Remove checks the registered target before changing anything.

## Boundaries and checks

- [Credential Manager](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew) contains the server-bound refresh record. The access token stays in memory. Sign out removes the local record and requests revocation. If offline, revoke the session separately. Windows profile compromise remains a risk.
- The [tray icon](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shell_notifyiconw), [interactive desktop check](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-openinputdesktop) and [PCM input](https://learn.microsoft.com/en-us/windows/win32/api/mmeapi/nf-mmeapi-waveinopen) require Windows. Capture uses bounded memory buffers. Only text goes to ADA. Stop does not undo a completed submission.
- [Tests](../../tests/test_desktop_voice.py) use an injected transport to the migrated HTTP application, invented logins, an in-memory vault, a withdrawn Tk window and stub tray events. No task registration, Windows sign-in, real credential storage, audio capture or device enrollment is required. Check actual tray visibility, session lock, local recording and device coexistence separately.
- Synthetic Bella speech reached the verified Zipformer loader, but the recognizer clipped initial words on multiple probes. Wake detections varied. No field accuracy or production approval follows from the synthetic checks.

For a second push-to-talk option, add `--whisper` with the verified tiny.en ONNX directory from [the Phase 37 evaluation](../../docs/LAPTOP-SPEECH.md). This is an optional local recognizer for reviewed input up to 30 seconds. It cannot submit on wake or impersonate the pinned engine. The same three synthetic clips yielded the target word on 3/3 Whisper and 0/3 Zipformer attempts in one paired probe. Replaying Zipformer in 20 ms blocks did not fix onset loss. This is diagnostic evidence only. Talk always leaves a draft for review.

## Private Calendar surface

Select a chat and choose **Tools → Calendar**. Use the [separate scoped setup](../../docs/GOOGLE-CALENDAR.md#separate-desktop-enrollment). The view is kept out of the normal transcript and credential recovery record. The initial zone field is UTC. Change it to the intended IANA zone before querying or previewing. If a private outcome is unclear, check the provider before creating any new preview. Hide, close or lock to clear. Voice read and dedicated yes require local speech models and their individual grants. Never use a real account in automated checks.

### Synthetic preview check

The disposable CPU test fed an in-memory local synthesizer through the Windows capture path. Manual Whisper accepted one short affirmative and none of seven alternatives. The streaming decoder accepted neither the affirmative nor any alternative, and five samples were unavailable. This tiny test measures the gate only. It cannot establish consent, speaker identity or a false acceptance rate. Keep voice creation disabled until a disposable test passes with your device, route and microphone. The tap control works independently.

## Desktop actions

Select **Tools → Desktop**. Use the [Windows action guide](../../docs/WINDOWS-ACTIONS.md) for an optional one-scope folder session and the reviewed local counting tool. The panel runs only in an unlocked standard-user session. Closing the panel ends local access. The approved editor is a temporary scratch space with no disk writes.
