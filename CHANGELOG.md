# ADA release notes

## Unreleased

- Fix the in-app Google connection, which Google's server refused in every case. Connecting an
  account now uses the ordinary ADA sign-in and explains what went wrong. A zero-length event
  or an empty day no longer fails the whole calendar read. Still off by default and not yet
  used with a real account. See [Google Calendar](docs/GOOGLE-CALENDAR.md#separate-desktop-enrollment).
- Ask about your calendar in an Android chat, typed or spoken. The answer is a temporary card that
  is never saved. See [questions from Chat](docs/GOOGLE-CALENDAR.md#questions-from-chat).
- Ask for a reminder in an Android chat, typed or after "Hello Ada". ADA prepares the text and time
  for you to check, and saves it only when you tap **Set reminder**. See
  [reminders from Chat](docs/DURABLE-SCHEDULING-AND-REMINDERS.md#ask-for-a-reminder-in-chat).
- Find a promise in looser sentences on Android, such as "I need to send Sam the slides before
  Monday". ADA's model reads the message only after you tap to review it. Outreach stays off
  by default. See [a promise in chat](docs/OUTREACH.md#a-promise-in-chat).
- Let ADA's model write a short recap from an open draft on Android. Each sentence shows its
  records, private topics stay out unless you include them, and nothing is saved. See
  [a written recap](docs/LIFE.md#a-written-recap).
- Let ADA's model suggest study questions for an open excerpt on Android, or write your own. A card
  is saved only when you confirm it. See [study and practice](docs/STUDY.md).
- Ask about received mail in an Android chat, such as "Any mail from Ana this week?". ADA reads your
  Gmail inbox only, shows short parts of at most three messages and saves nothing. Off by default and
  not yet used with a real account. See
  [mail questions](docs/GOOGLE-CALENDAR.md#mail-questions-from-chat).
- Ask ADA for up to three small first steps on a goal you are being coached on, on Android. Nothing is
  saved until you turn a step into a task. See
  [coaching](docs/COACHING.md#small-first-steps-on-request).
- Back up an ADA database that runs in Docker, copy the backup to a second place, and rehearse
  restoring it, with `scripts/container_backup.py`. See
  [operations](docs/ALWAYS-ON-OPERATIONS.md#4-rehearse-backup-integrity-and-restore-before-scheduling).
- Add a searchable Android Explore tab, continuous dictation with the optional speech pack and clearer feature setup. The voice composer stays open through pauses until the owner stops recording or a safety or resource limit is reached.
- Add [ADA for Windows](apps/windows/README.md) with Quick Ask, chat, Today, Memory and Journal. Preserve the optional voice client's saved session when the initial network connection fails.
- Keep the beginning and end of the most recent long answer in follow-up context when space permits. The saved answer stays intact.
- "Hello Ada" can open ADA on an unlocked phone after you allow **Display over other apps**.
  A locked phone still only vibrates. The wake setting is more sensitive, listening
  survives short server outages, and ADA tells you when it stops. See the
  [recording guide](docs/HELLO-ADA-RECORDING.md) for tuning it to your voice.
- After "Hello Ada" on an unlocked phone, ADA asks "What do you have in mind?", listens in
  the chat, sends what you say when you pause and reads the answer aloud. Spoken follow-up
  questions work in the same chat. Requests about email, calendars or actions
  wait for a tap. Sending without a tap needs `ADA_HANDS_FREE_ENABLED` on the server. See
  [talking to ADA](docs/PRIVATE-VOICE-CONVERSATIONS.md#talking-to-ada-after-hello-ada).
- Add a read-only Google Calendar connection for the laptop's terminal: `ada google
  connect`, `check`, `ask` and `disconnect`. It is not in chat or the Android app yet.
  See [Google Calendar](docs/GOOGLE-CALENDAR.md).

## 1.0.0 — private personal candidate — 2026-10-24

Prepared as the owner's laptop/S24 FE baseline, not a public distribution.

- Authenticated chat/streaming, explicit cancellation and immutable request/source replay.
- Scoped memory, reviewed corrections/proposals, entities and source-linked history.
- Android chat, documents, projects/tasks and explicit preference/consent controls.
- Password sessions, private Tailscale HTTPS, read-only admin monitoring and encrypted recovery.
- Optional personal voice build: app-owned continuous capture, editable reviewed
  stories, Bella/Kokoro playback and experimental cue-only Hello Ada.
- Same-owner renewal preserves active continuous recording/hold/Stop and the
  selected mode; loss of support requires explicit short-mode fallback.
- New build profiles stage distinctly named APKs with identity/content/hash receipts.
- Current setup/documentation index replaces duplicate historical startup instructions.

Application versions are1.0.0, Android code 28. API v1, schema 0022, journal 19 and
backup-v8 stay unchanged. No new migration or automatic installation is introduced.
Existing IDs, ownership, trust, prompt snapshots and completed replay are retained.

Known limits: native Release/redistribution review and remaining physical speech/
wake/accessibility/resource acceptance are open. Optional services retain their
configuration/consent gates. On-device text generation failed quality and remains
disabled; OCR is off. The normal speech profile can finish on pauses and has the
legacy60s limit. The personal native build must be selected/installed/enabled explicitly.

See [setup](docs/HOW-TO-USE-ADA.md), [release scope](docs/RELEASE-READINESS.md),
[actual checks](plans/STATUS.md) and [implementation history](docs/archive/README.md).
