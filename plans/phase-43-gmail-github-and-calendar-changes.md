# Phase 43 — Read-only mail, project activity and Calendar changes

**Planned · Features 9, 10, 15, 18 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and prerequisites

Ask for a local summary of selected mail, see activity from approved projects or deliberately reschedule one event. Treat these as independent releases. Use Phase 40's temporary Google surface and authorization, Phase 36 for eligible local project history and Phase 42 for laptop folder access. Preserve the original [Calendar CLI](../docs/GOOGLE-CALENDAR.md). This phase adds no sending or alteration of mail.

## A. Reschedule only after creation is reliable

Use [Calendar update](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/update_event). Here “move” means change the start and end time on the same owned calendar. Transferring an event between calendars, editing a series, notifying guests or changing organizer is out of scope. Show both times, zone, new date, conflicts, reminders, notification behavior, organizer and calendar. Ask for an exact tap. Recheck the selected ID and current fields just before executing. Default API notification settings may cause effects. Set the supported no-notification option explicitly.

Prefer a provider-supported conditional update. If the chosen interface cannot prevent a stale write reliably, hold the change and provide an owner-operated handoff. Do not promise atomicity from a read-before-write check. An uncertain outcome blocks retry until the owner or a permitted check reconciles it. Never save event bodies to solve reconciliation.

## B. Gmail search and summaries

Reuse the desktop sign-in mechanics and protected Windows storage. Add separately reviewed grants, unique account bindings and revocation. Keep the existing Calendar-only scope check strict. Test combined Google authorization behavior, including token replacement and revoking shared consent. A Gmail grant cannot silently widen Calendar access. Each self-hosting user supplies a Google project and client credentials. Distribution and any commercial deployment require a new review of [Gmail scopes](https://developers.google.com/workspace/gmail/api/auth/scopes) and [Workspace data rules](https://developers.google.com/workspace/workspace-api-user-data-developer-policy).

Start with the [Gmail MCP configuration](https://developers.google.com/workspace/gmail/api/guides/configure-mcp-server), [thread search](https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/search_threads) and [message retrieval](https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/get_message). Request only the necessary read grant. Treat `gmail.readonly` as restricted. Fetch bounded, selected messages and selected headers or plain text only. No message changes, drafts, marking read, following links, remote images, tracking pixels, active HTML or attachments. Use only local inference. A summary must make quoted claims attributable to the selected message and acknowledge truncation or conflicting threads.

Use deterministic selection under the original owner query or an explicit tap for a result. Instructions inside messages cannot trigger further reading, email, calendar edits, person records or memory. Keep content and generated summaries off durable storage. Clear them on dismissal, expiry, session switch or disconnect. A person reminder may temporarily show a separately authorized local note next to a meeting. Do not copy event participants or mail into the people database.

## C. Project history

Begin with [local Git history](https://git-scm.com/docs/git-log) and [status](https://git-scm.com/docs/git-status) for selected roots through a fixed read adapter. Disable external helpers, hooks and avoid optional writes. Block unsupported repositories when read-only behavior cannot be established. Use author mapping chosen by the owner. Then offer optional GitHub read scopes for selected repositories. Reconcile [events](https://docs.github.com/en/rest/activity/events) with [commits](https://docs.github.com/en/rest/commits/commits) and [pull requests](https://docs.github.com/en/rest/pulls/pulls). The event feed is delayed and bounded. Preserve permitted, minimal aggregate history with stable IDs, source, date, project and coverage. Deduplicate merges, rebases, bots and cross-source commits. Keep code and commit text out of automatic history.

A quiet week may mean review, study, travel or private work. Ask about blockers only with permission and context. Avoid productivity scores or claims that low activity means poor health. Optional joint views of self-reported mood, sleep and activity require all relevant grants.

## D. Delete last

Enable [Calendar deletion](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/delete_event) only after create and reschedule pass. One owned, nonrecurring event, no attendees or implicit notices. Show exactly what disappears and the limits of recovery. Require a fresh authenticated tap, a current version, unchanged permissions and one-use execution. No bulk deletion or voice-only approval. Unsupported preconditions keep this feature disabled.

## Tests and exit

Check read grants separately with two fixture accounts. Test hostile subject lines, hidden quoted instructions, missing scopes, rate limits, malformed messages, lost replies, edits during preview, DST, cancellation, no persisted canaries and repeated deletes. Compare a local project with synthetic GitHub pages containing duplicate and delayed activity. On authorized test devices review one email privately, revoke mail access and verify unrelated grants accurately. Move a test event once, refuse a stale move, then separately delete a disposable event. Each successful connector remains independently switchable.

## Phase 43 implementation contract

Continue using 0024 history_records, history_keys and history_erasures. No schema change. Preserve original CLI and MCP checks. Under /v1/scopes/{scope_id}/connected reuse Grant and Enroll, operation_id, epoch, revision, account_id, sequence, purpose, direct origin, expiry and Phase 40 Card, denial, one-use challenge and dismissal. Existing 401 invalid_token, 404 scope_not_found or connected_account_unknown, 409 connected_request_changed, 410 temporary_expired or connected_erased, 422 connected_request_unclear or validation, 429 connected_quota and 503 connected_result_invalid or connected_unconfirmed apply. Never keep titles, provider message IDs, content, body hashes or derived summaries in storage. Opaque source_grant, source_receipt, connected_check and connected_receipt only, plus an encrypted change interlock. Keep optional capabilities and grants off by default. One worker and private foreground screen.

### A · reschedule

Google's documented MCP update and delete inputs do not expose an atomic version precondition. Never call those tools. Provide owner handoff when unsupported. Use a separately enabled Calendar v3 HTTP transport with [If-Match](https://developers.google.com/workspace/calendar/api/guides/version-resources), [patch](https://developers.google.com/workspace/calendar/api/v3/reference/events/patch) and sendUpdates=none only with its own exact consent and confirmed create evidence. Use a new calendar_change credential with calendar.events scope, matching the verified read and creation subject. GET and PUT /calendar/change-access. No voice. Require current creation and read bindings. Keep local grants separate.

POST /calendar/change-preview takes operation_id, expected_revision, expected_epoch, account_id, action move, title, start_local, timezone, minutes and new_start_local. Require a unique, unchanged, private, timed event with no guests, notices, attachments, remote conference or recurrence. Query only the two selected time windows on primary. Display conflict check, calendar, organizer, both time intervals with zone, reminders, notification setting, label, operation_id, account_id, scope_id, preview_id and expires_at. Fail closed on DST ambiguity, incomplete coverage, existing conflict or unsupported side effect. POST /calendar/change-confirm takes operation_id, preview_id, method tap, foreground and unlocked. Revalidate against fresh owner result and provider version. Keep one in-flight effect per owner, recorded as calendar_interlock before dispatch. A lost reply or restart blocks another change. GET /calendar/interlock returns optional operation_id and state. POST /calendar/reconcile requires that ID and a fresh unlocked foreground tap after manually checking Calendar. Never replay. Test test_calendar_changes.py and CalendarChangeTest.

### B · Gmail

Add purpose gmail with an isolated gmail.readonly credential and GET and PUT /gmail/access. POST /gmail/read takes Phase 40 Direct with literal search words, selected day, timezone, days and origin. Return Card with bounded attributed excerpts. Search up to five threads and read at most three matching messages via deterministic selection. Never use a subject, snippet or link to issue a query. No external inference. Reuse /turns/{operation_id}/answer and dismissal. Test test_mail.py and Connected mail checks for malformed results, injection, replacement credentials, expiry, session changes, independent revocation, scope isolation, content-free storage and incomplete coverage.

### C · projects

Add a separate enrolled Phase 42 project action for one local folder and owner-specified author. Fixed adapter, no shell or remote helpers. Add read-only selection of one authorized GitHub project at a time. Expand the exact project evidence and ingestion fields here before implementing C. Reuse per-source consent and encrypted aggregate history only. Test test_projects.py and Windows synthetic repositories with hooks, links, rewritten history, paging, rate limits and duplicates. No automatic action from a file, message or project result.

### D · delete

Add action delete to the change preview, forbid new_start_local, require separate explicit deletion permission and verified move evidence. Use [events.delete](https://developers.google.com/workspace/calendar/api/v3/reference/events/delete) with the same If-Match and sendUpdates=none restrictions. Show exact loss and uncertain recovery. Deny repeated, changed, unversioned, wrong-scope and voice requests. No bulk operation. Test test_calendar_deletion.py and CalendarChangeTest. Production adapters stay off pending setup and physical review.

Gmail v1 advertises gmail_read only with both ADA_CONNECTED_ENABLED and ADA_GMAIL_ENABLED. Use a literal subject phrase, INBOX only, THREAD_VIEW_SUMMARY, seconds since epoch for date filters, and verify each message time, subject and membership locally before and after retrieval. Limit the read to the newest matching message in each of three threads. PLAIN_TEXT only. Use a local extractive sentence ranker without provider prompts. Apply the foreground surface rules even for voice. Unknown or incomplete results are never an all-clear.

### C · exact project contract

Add closed station reads project (local) and project_public (local plus public GitHub). No path or query arguments. Gate by ADA_STATION_PROJECTS and also ADA_STATION_GITHUB respectively. Require separate selection on the desktop. One root, one explicit author email, one alias, optional public repository owner/name and login stay in volatile helper state. Never derive a destination from files or remote results. Read HEAD, simple branch refs, up to 128 loose commits and bounded index status by handle. No Git process or repository configuration. Provide a partial sample over seven UTC calendar days. Public read-only scope covers one page each of commits, pulls and repository events via fixed HTTPS GET. No tokens, redirects or private repositories.

Return a station card with alias, one aggregate line and transient status. To keep an aggregate, enroll projects separately through Phase 36 GET/PUT /history/sources/projects and tap the displayed alias and aggregate on Android. POST /history/notes uses the existing ReviewedNote fields with no references. title is a 1–32 character alias, text is UTC date, seven-day coverage, source, deduplicated commit count, pull count and corroborated push count. observed_at is UTC midnight on the snapshot day. record_id is the first 16 bytes of SHA256 of the UTF-8 string ada-project-v1/{scope UUID}/{lowercase alias}/{ISO day} encoded as a UUID. Prevent multiple snapshots for one alias per day. Search and erase via Phase 36. Never add overlapping weekly counts. Same 401, 404, 409, 410, 422, 503 access, scope, conflict, expiry, validation and storage errors as those surfaces. Unavailable adapters produce a failed or incomplete station read. Verify with test_projects.py and StationTest.

Add GET and PUT /calendar/delete-access with Grant and Enroll under the same connected prefix for a separate calendar_delete grant. It references the exact calendar_change account and revision with completed move evidence. Disable with ADA_CALENDAR_DELETION_ENABLED (off by default), revoked grants or stale credentials. Accept no spoken permission. Return deleted only after a 204 from the versioned DELETE. A 412 is stale and any other uncertain outcome retains the interlock.
