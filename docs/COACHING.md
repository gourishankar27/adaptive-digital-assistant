# Adaptive goals · local pilot

Coaching starts off. Use a disposable account and synthetic goals until native recovery, device checks and the owner trial have evidence. This pilot never changes a task, target or reminder. A goal edit through the existing work preview pauses linked reminders and invalidates the prior agreement. Reconfirm the goal and each reminder separately.

## Owner controls

The authenticated work view can offer **Coach me on this goal** for a goal in the selected scope when the complete capability is available. Review the target and revision. Choose tactics, supportive or separately authorized direct wording, same-day hours, an IANA time zone and topics to exclude. Confirm only a non-sensitive, self-authored goal. The pilot supports one active agreement per scope. A time window uses local wall time. **Not today** holds through the next local midnight. **Pause** and **Stop asking** keep feedback and require deliberate reactivation. Changing preferences never silently shortens an existing hold. Work edits and completion go through their own preview.

`GET /v1/work/{item_id}/coaching` reads an agreement. `PUT` changes it with confirmation, operation ID, scope, owner epoch, erasure sequence and both work and policy revisions. Duplicate operations never repeat a write. The Android client journals the exact change through its encrypted work store. A lost reply triggers only a GET at reconnect. Confirm the matching operation, revision and scope or leave the change unresolved. A user can discard the local intent without changing the server. Storage failure prevents dispatch.

## Private history foundation

Migration 0023 adds encrypted payloads, one DPAPI-wrapped key per owner epoch, and separate erasure markers. A versioned authenticated envelope binds the owner, record, group, anchor, kind, creation time, scope, epoch, quarantine state and revision. Metadata, including timing, relationship IDs, kind and sizes, remains visible to a database operator. Work records retain their earlier storage format. Windows account compromise is outside the at-rest guarantee.

Database-only backups at 0023 can use the v9 manifest with ledger v2. Managed journal and history backup uses [v10](SECURITY-AND-OPERATIONS.md#managed-archive-version-10). The encrypted archive includes a passphrase-wrapped key bundle independent of Windows DPAPI. Keep the backup passphrase separately from the machine. Isolated restore requires an authenticated post-snapshot ledger that covers both the archived floor and the source database’s current erasures. It reapplies deletions, rewraps keys for the destination Windows account and quarantines recovered data. An absent source blocks v9 recovery. The managed writer additionally supports an independently verified current deletion floor. A deletion marker prevents normal restore from reviving an erased record. It cannot wipe bytes from older archive copies.

Only upgrade a disposable database for rehearsal. Set the validation process database URL to a dedicated blank fixture, run `alembic upgrade head` and `alembic check`, then repeat with a populated 0022 fixture. The native test suite requires its own dedicated PostgreSQL instance and client tools. Never downgrade through stored history. Roll back by disabling coaching, preserving history and verifying a restore in a fresh isolated database. Run the history, schema, work, recovery and coaching tests before any personal use.

## A closing line belongs to one turn

An enabled client can call `POST /v1/requests/{request_id}/coaching` after the authenticated request finishes and its recovery journal clears. Reserve returns an opaque ID. Present uses a new operation ID and that reference within 30 seconds. Both check the current owner, scope, conversation, epoch, latest revision, work, consent, quiet window and original typed user event. The server declines historical, memory-off, unreviewed, voice, interrupted, question, approval, blocked topic and unrelated turns. A typed offer of a few free minutes, a direct request, or a relevant obstacle or due window can qualify. Time alone cannot trigger an offer.

Rendering is a separate, temporary line in the same bubble. There is no change to saved answers, prompt snapshots, speech playback or work. A companion suppresses a second curiosity question. Hiding it, leaving the screen, disabling memory or backgrounding clears the client state. If a presentation response is lost, the client never repeats it automatically. Server presentation authorization does not establish that the owner saw it or found it useful.

## Small first steps on request

`POST /v1/work/{item_id}/coaching/steps` asks ADA's model for up to three small first steps. It works only after the owner taps **Suggest small first steps** on a goal with active coaching that allows the small step tactic. The agreed hours limit when ADA speaks up by itself, so they do not block this tap.

The model sees only the goal's own text and the agreed tone. The server refuses a goal that contains a topic to avoid. It leaves out a step with a link, a question, a topic to avoid, or a number or name that the goal does not contain. The name check relies on capital letters, so it can miss some. The model declines goals about health, food, weight, medicine, feelings, law, money decisions or harming anyone. That judgment belongs to the model and can be wrong.

Nothing is stored, and the goal, agreement and feedback do not change. **Make this a task** opens the normal task draft linked to the goal, which still needs its own preview and confirmation. The closing line below an answer keeps its fixed wording. The Windows app does not have this.

## Feedback and progress

Use the buttons in the reply or a short direct answer to the immediately previous offer within ten minutes. Work shows the latest report and a correction control. Silence gives no vote. A report of progress is separate from helpfulness and never marks a goal complete. "Not today" on an offer runs to the next midnight in the agreed zone. An explicit standalone statement of illness or struggle can hold active coaching in that scope even without a previous offer. No diagnosis or reason enters coaching history. The original chat remains subject to normal chat retention.

Only a presented offer accepts feedback. The server follows correction links, using up to 256 recent uncorrected reports for the same goal revision. Counts are samples. Tactics use matching agreement and context, except that a negative latest report rules out repeating the last tactic and an unresolved wrong premise blocks new suggestions. A bad timing rating or dismissal pauses the matching context. More than one in five badly timed ratings with at least five ratings also pauses it. Review the agreement or correct a rating before relying on that context again. No automatic target or schedule changes occur. The encrypted client journal reconciles an uncertain submission by reading the current detail.

## Erase the coaching history

With the validation flag enabled on an isolated instance, authenticated capabilities advertise `goal_coaching_v1`. The default stays disabled. In Work, inspect the goal and select **Review deletion of coaching history**. Compare the count and goal, then tap **Delete coaching records**. Cancelling or leaving the screen abandons the preview. A fresh review is required after two minutes, changed feedback or revised terms. Reconnecting only checks the current detail. If the result is uncertain, inspect it before starting another review.

Deletion covers one agreement, its offers, presentations, ratings, corrections and operation receipts. It retains opaque erasure markers. It leaves the original chat, work revisions, reminders and other history intact. Old encrypted backup copies still need normal retirement. Never restore without a current erasure ledger.

## Validation and rollback

The disposable HTTP exercise uses two independent sessions on a temporary local port. It covers one delivery, exact answer replay, negative feedback, a changed tactic, second-client withdrawal and erasure. The work tests check failure rollback, a linked reminder and native contention with the dedicated PostgreSQL fixture. Time tests exercise 23-hour and 25-hour days and an agreement zone change. Run the coaching, history, companion, work, curiosity, recovery and schema test modules alongside the Android work and chat tests.

For target-device and product acceptance use [the owner checklist](../plans/OWNER-TODO.md). A completed test request is never evidence of useful real-world progress. Disable the pilot on any repeated refusal, stale presentation, revived deletion or work mutation. Keep the data protected pending a separately reviewed purge or verified recovery.
