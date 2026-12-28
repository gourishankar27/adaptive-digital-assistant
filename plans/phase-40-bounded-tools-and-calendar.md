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

Render a typed before-and-after preview from trusted fields. Bind an expiring one-use approval to principal, account, operation, payload, permissions and version. Use an unlocked tap initially. Record only a protected opaque operation ID, state and expiry where provider rules permit. Persist no event content. Execute outside transactions. If the response is lost, reconcile with a permitted identifier or ask the owner to check. Never blindly resend or claim success. Handle a provider's extra confirmation separately. Rescheduling and deletion stay in Phase 43.

## Tests and exit

Extend [Calendar tests](../tests/test_google_calendar.py) and the first-call evaluator with hostile same-source and cross-source text, expired grants, swapped accounts, malformed and oversized responses, DST transitions, paging and provider challenges. Use unique synthetic canaries. Search server database, traces, client storage, diagnostics and a restored backup for all canaries after expiry. Expect zero matches. Verify no unrelated calls by inspecting the fixture transport.

On phone and laptop, read a test date, lock during a private voice answer, reopen the conversation and confirm no details remain. With separate permission on a disposable calendar, cancel one preview and create one event including a lost-response test. A failed write gate leaves the read-only card usable. No live provider check is assumed complete.
