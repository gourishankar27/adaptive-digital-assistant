# Adaptive goals · local pilot

Coaching starts off. Use a disposable account and synthetic goals until native recovery, device checks and the owner trial have evidence. This pilot never changes a task, target or reminder. A goal edit through the existing work preview pauses linked reminders and invalidates the prior agreement. Reconfirm the goal and each reminder separately.

## Owner controls

The authenticated work view can offer **Coach me on this goal** for a goal in the selected scope when the complete capability is available. Review the target and revision. Choose tactics, supportive or separately authorized direct wording, same-day hours, an IANA time zone and topics to exclude. Confirm only a non-sensitive, self-authored goal. The pilot supports one active agreement per scope. A time window uses local wall time. **Not today** holds through the next local midnight. **Pause** and **Stop asking** keep feedback and require deliberate reactivation. Changing preferences never silently shortens an existing hold. Work edits and completion go through their own preview.

`GET /v1/work/{item_id}/coaching` reads an agreement. `PUT` changes it with confirmation, operation ID, scope, owner epoch, erasure sequence and both work and policy revisions. Duplicate operations never repeat a write. The Android client journals the exact change through its encrypted work store. A lost reply triggers only a GET at reconnect. Confirm the matching operation, revision and scope or leave the change unresolved. A user can discard the local intent without changing the server. Storage failure prevents dispatch.

## Private history foundation

Migration 0023 adds encrypted payloads, one DPAPI-wrapped key per owner epoch, and separate erasure markers. A versioned authenticated envelope binds the owner, record, group, anchor, kind, creation time, scope, epoch, quarantine state and revision. Metadata, including timing, relationship IDs, kind and sizes, remains visible to a database operator. Work records retain their earlier storage format. Windows account compromise is outside the at-rest guarantee.

Backups for 0023 use the v9 manifest and ledger v2. The encrypted archive includes a passphrase-wrapped key bundle independent of Windows DPAPI. Keep the backup passphrase separately from the machine. Isolated restore requires an authenticated post-snapshot ledger that covers both the archived floor and the source database’s current erasures. It reapplies deletions, rewraps keys for the destination Windows account and quarantines recovered data. An absent current source blocks this version of recovery. Offline disaster recovery and managed file archives require the Phase 36 extension. A deletion marker prevents normal restore from reviving an erased record. It cannot wipe bytes from older archive copies.

Only upgrade a disposable database for rehearsal. Set the validation process database URL to a dedicated blank fixture, run `alembic upgrade head` and `alembic check`, then repeat with a populated 0022 fixture. The native test suite requires its own dedicated PostgreSQL instance and client tools. Never downgrade through stored history. Roll back by disabling coaching, preserving history and verifying a restore in a fresh isolated database. Run the history, schema, work, recovery and coaching tests before any personal use.

## A closing line belongs to one turn

An enabled client can call `POST /v1/requests/{request_id}/coaching` after the authenticated request finishes and its recovery journal clears. Reserve returns an opaque ID. Present uses a new operation ID and that reference within 30 seconds. Both check the current owner, scope, conversation, epoch, latest revision, work, consent, quiet window and original typed user event. The server declines historical, memory-off, unreviewed, voice, interrupted, question, approval, blocked topic and unrelated turns. A typed offer of a few free minutes, a direct request, or a relevant obstacle or due window can qualify. Time alone cannot trigger an offer.

Rendering is a separate, temporary line in the same bubble. There is no change to saved answers, prompt snapshots, speech playback or work. A companion suppresses a second curiosity question. Hiding it, leaving the screen, disabling memory or backgrounding clears the client state. If a presentation response is lost, the client never repeats it automatically. Server presentation authorization does not establish that the owner saw it or found it useful.
