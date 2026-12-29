# Phase 40 — Bounded tool requests and temporary Calendar answers

**Planned · Features 8, 9, 10 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and prerequisites

Ask about a date in chat or by voice. A temporary card shows an answer, account label, time zone and source time. On closing or reopening ADA the event details are gone. An approved read grant avoids repeated ADA prompts for a direct in-bounds request. Provider-required approvals remain visible. The last checkpoint creates one owned personal event with a precise preview.

Start from [Phase 12](../docs/TOOLS-AND-AGENT-LOOP.md), [Calendar setup](../docs/GOOGLE-CALENDAR.md), [Google credentials](../src/ada/google_account.py#L34), the [MCP client](../src/ada/google_mcp.py#L12) and [Calendar loop](../src/ada/calendar_tools.py#L310). Preserve the CLI and legacy approval protocol. Require working sessions and tested temporary storage behavior. Hands-free reads need Phase 38. Test with synthetic accounts first.

## A. Authorize the request before fetching evidence

1. The server derives a typed request from direct owner input and an enrolled grant. Validate owner, origin, resource type, account, date window, time zone, query, fields, purpose, page and result ceilings, expiry and any approved device. Clarify ambiguity before a call. A model may propose parameters but cannot enlarge authority.
2. Freeze a bounded list of operations. Deterministic paging can use a validated cursor for the identical authorized query. A newly named person, link, file, message ID, date or connected app needs a new owner request. Even an additional lookup at the same service needs prior scope. Show a preview for a user-selected expansion. No automatic follow-up based on an event title, document, email, screenshot, web page, metadata, tool description or model summary.
3. Treat every result as untrusted data. The model receives only selected, sanitized fields for the answer, with no executable tools available after reading. Deny background links, remote images, automatic imports, generated commands, memory creation and cloud fallback. A separate draft reviewed and initiated by the owner starts a new operation.
4. Verify scope again before showing the answer. On expiry, revoke, partial results or provider failure, report missing coverage. Do not fabricate a free day. Never retry a different provider to fill a gap.

## B. Validate the actual Google connection

Use [desktop OAuth with PKCE](https://developers.google.com/identity/protocols/oauth2/native-app) and [Calendar MCP documentation](https://developers.google.com/workspace/calendar/api/guides/configure-mcp-server). Test protection of the Windows token store, account identity, disconnect, revoke and expired sessions. Bind credentials to an authenticated ADA owner and an explicit account. A Windows-user credential file cannot implicitly grant every ADA user the same account. The existing strict two-scope validator must remain valid for the legacy client.

Current code advertises `2025-06-18`. Google's [approval flow](https://developers.google.com/workspace/guides/mcp-elicitation) documents the `2026-07-28` exchange. Negotiate and test supported versions, display real provider challenges and bind each response to its active request. Fail closed on unsupported challenges or altered arguments. Never auto-approve an elicitation. Recheck [quota changes](https://developers.google.com/workspace/guides/quota-pricing) at implementation.

## C. Keep provider material temporary

Use the roadmap's no-save turn before the durable reservation step. Propose a separate authenticated temporary request, status, dismissal and response stream with short expiry and no body logging. Constrain any drive, mail or Calendar routing before the request is stored. Clear buffers on cancel, lock, expiry, account switch, crash and completion. Do not use ordinary chat replay, client pending storage, model transcripts, persistent caches or backup to recover details. Display a neutral expired placeholder and offer a fresh query. This respects the chosen history rule and [Google Workspace data policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy). The same rule excludes automatic conversion into permanent schedule or relationship history.

## D. Create one event, confirm once

Enable a separately granted write adapter only after read acceptance. Start with [create event](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/create_event) on an owned calendar. Exclude recurrence, invitations, shared changes, attachments and conferencing. Require unambiguous local date, zone, duration, destination, title, exact reminders and guest/notification state. The documented notification default is `ALL`. Request `NONE` explicitly when supported and verify it. Block unsupported side effects.

Render a typed before-and-after preview from trusted fields. Bind an expiring one-use approval to principal, account, operation, payload, permissions and version. Build an unlocked tap first, then a dedicated spoken yes in this phase for the one current, visible, signed-in and unlocked owner-only event. Phase 45 may strengthen the check. Sending, deleting and changing files always require a tap. Record only a protected opaque operation ID, state and expiry where provider rules permit. Persist no event content. Execute outside transactions. If the response is lost, reconcile with a permitted identifier or ask the owner to check. Never blindly resend or claim success. Handle a provider's extra confirmation separately. Rescheduling and deletion stay in Phase 43.

## Tests and exit

Extend [Calendar tests](../tests/test_google_calendar.py) and the first-call evaluator with hostile same-source and cross-source text, expired grants, swapped accounts, malformed and oversized responses, DST transitions, paging and provider challenges. Use unique synthetic canaries. Search server database, traces, client storage, diagnostics and a restored backup for all canaries after expiry. Expect zero matches. Verify no unrelated calls by inspecting the fixture transport.

On phone and laptop, read a test date, lock during a private voice answer, reopen the conversation and confirm no details remain. With separate permission on a disposable calendar, cancel one preview and create one event including a lost-response test. A failed write gate leaves the read-only card usable. No live provider check is assumed complete.

## Implementation contracts

Use authenticated HTTP under /v1/scopes/{scope_id}/connected. Keep consent and content-free audit receipts only in 0024 history_keys, history_records and history_erasures, kinds source_grant, source_receipt, connected_check and connected_receipt. No migration. No private body in URLs, new model calls, agent registry expansion, telemetry payloads or queued jobs. Fresh approval after restore. One worker. Use 401 for invalid sessions, 404 for unknown or foreign records, 409 for unavailable, unapproved, ambiguous, conflicting or stale operations, 410 for expired, consumed or erased state, 413 for size, 422 for malformed inputs, 429 for capacity and 503 for storage or transport failures. No provider text in errors.

### A · direct authority

GET and PUT /calendar/access use the shared epoch, sequence, revision, enabled, review and operation_id consent contract with account_id (opaque local binding), days (1–31), voice and expires_at. Return the effective limits and a local label. Add GET /accounts to list the owner’s locally enrolled binding IDs, labels and purpose. Keep the read grant source calendar and write grant source calendar_create distinct. Read acceptance uses one protected marker per grant revision. PUT /calendar/create-access is separate from the read grant. A grant is owner, epoch, account and scope specific. Authorization rechecks the authenticated login or device session on every request. Freeze a single primary calendar operation from the explicit Calendar surface. Input operation_id, expected_epoch, expected_revision, account_id, origin typed or voice, day, timezone, days and optional query. No downstream callable tool catalog. Fixed fields title, start, end and status. At most two pages of ten. Only continue using a validated cursor for that same request. Verify bounded owner, query, pages, role, time, partial coverage and revoked or stale disclosure in test_connected.py and extend test_google_calendar.py and the first-call evaluator. Keep the legacy CLI and two-scope policy isolated.

### B · provider boundary

Desktop-only provisioning connects a separate protected credential for owner, account_id and purpose using browser PKCE. Verify provider identity at enrollment and refresh. Keep credentials and subject outside backups. A disconnect removes the protected file even on a failed remote revoke. No legacy token reuse. Pin the current stateless version per call, fail closed on an incompatible server, verify advertised operations, reject redirects, bound responses and expose only a valid one-time approval choice. Keep provider requestState only in volatile memory with its exact call arguments. Test synthetic OAuth, account swapping, refresh, lock, disconnect, quota and protocol negotiation in test_workspace.py.

### C · temporary turns

Advertise connected_protocol ada-connected-v1 only with the interface enabled. POST /calendar/read consumes the A input with optional delivery inline or stream and produces a volatile card with scope_id, operation_id, state, account_id, label, timezone, observed_at, expires_at, lines, partial and optional challenge (challenge_id, title, message). Inline delivery clears results immediately. Stream delivery allows one event before expiry. Status only reports state. GET /turns/{operation_id} for status, GET /turns/{operation_id}/stream for a checked one-card event stream. POST /turns/{operation_id}/dismiss clears it. POST /turns/{operation_id}/answer accepts challenge_id and choice allow_once or deny_once with an unlocked foreground check. No automatic provider approval. Recheck authorization after I/O. Expiry is at most two minutes. Only an opaque receipt survives. Close on Stop, lock, background or account loss. Verify in test_temporary.py, ConnectedTest and desktop tests with synthetic canaries, real HTTP, restart and backup checks.

### D · event creation

The independent calendar creation grant requires an accepted read connection and explicit write enrollment. POST /calendar/preview accepts operation_id, expected_epoch, expected_revision, account_id, title, start_local, timezone and minutes. Freeze primary destination, no attendees, no recurrence, no conference, no attachments, no reminders and notificationLevel NONE. Return one exact short-lived preview with preview_id, operation_id, scope_id, account_id, label, start_local, end_local, timezone, title, effects and expires_at. POST /calendar/confirm accepts operation_id, preview_id, unlocked, foreground, method tap or spoken and the dedicated response yes only for spoken. Consume once before dispatch, revalidate authority and allow no resend after unknown delivery. A separate Google challenge still requires a tap. Test tap before enabling spoken acceptance in test_event_creation.py and EventConfirmationTest. Confirm voice use is limited to this one preview and no private audio reply is generated.
