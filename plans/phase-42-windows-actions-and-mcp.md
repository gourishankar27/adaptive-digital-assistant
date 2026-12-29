# Phase 42 — Windows actions and MCP extensions

**Planned · Features 7, 8, 13, 15 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and requirements

From a phone or the Windows client, find a document, ask for a local summary or request a known app. A separate path previews a development workspace before it starts. Phase 40 supplies a typed operation, frozen authorization and receipt. Reuse [the read-only registry](../src/ada/tools.py), [agent approvals](../src/ada/agents.py), [host supervision](../src/ada/host_supervisor.py) and the existing [Google MCP transport pattern](../src/ada/google_mcp.py). The action helper runs in the intended signed-in desktop session as a standard user. It never exposes a command prompt or a general remote-control socket.

## A. Classify the operation before execution

| Risk | Examples | Decision |
|---|---|---|
| Free after enrollment and a direct request | Search names or approved text under selected roots, summarize a selected safe file locally, inspect allowlisted local Git history, open a fixed benign application with no arguments, show a safe document in a non-executing viewer on an unlocked private display. | No additional tap within the exact grant. Record only result class and opaque receipt. A visible operation on an uncertain display moves to review. |
| Review every time | New folder, broader scope, first connection, selected screen capture, sensitive document display, launching an external viewer, closing an app, opening a destination explicitly supplied by the owner or starting a known development preset. | Explain side effects. Require an authenticated tap for captures, code execution, potential data loss, external disclosure and higher-risk effects. A URL from retrieved content never launches itself. |
| Exact confirmation per change | Writing, moving, sending, uploading, deleting, exporting or changing a file or account, including a development tool that will change files. | Show target, account, complete diff or contents, recipients, timing, overwrite and notification consequences. Decline when consequences cannot be bounded. |
| Never delegated | Arbitrary shell, generated command lines or scripts, elevation, installation, security or policy changes, credentials, tokens, key material, browser profiles, password managers, payments, unsafe macros, unrestricted remote control or the assistant's own security and backup stores. | Deny in the broker before tools or models see protected content. No prompt, plugin or confirmation bypass. |

## B. Build a narrow helper

- Start with read-only, user-selected roots. Resolve an approved handle and stable file identity. Validate the final path against a real directory boundary using [Windows final path APIs](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfinalpathnamebyhandlew). Check [reparse points](https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-points), junctions, hard links, hidden streams, shortcuts, UNC paths, executable associations, case, long paths, changed targets and content limits. Reject ambiguous hard-link provenance and unsupported devices. Revalidate at use, including search indexes. Block secret and configuration material before extraction.
- Keep previews and summaries bounded. Treat extracted text and repository files as inert, untrusted evidence. No active content, external links, macro handlers or model-issued follow-up. A locked or shared destination can return a private result to the phone without opening a window on the laptop.
- Allowlist installed application identities and pinned, fixed parameters. A development preset initially opens an approved editor and folders. Later permit an individually reviewed service start with fixed binaries, working directory, environment, network exposure, output destinations and timeout. No repository startup hooks, unknown workspace tasks or implicit dependency installation. If side effects are unbounded, offer the workspace-only launcher. Bound child processes where applicable with [Windows job objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects).

## C. Make confirmation enforceable

Use a server-generated preview and a short-lived, single-use operation ID bound to owner, session, target version, validated argument digest and side effects. Recheck permissions on execution. Reject stale or modified requests and ask for a new preview. Confirmation only covers the displayed operation. Phase 40 already accepts a dedicated spoken yes for the one visible owner-only Calendar creation preview in an unlocked, signed-in session. This grants no Windows action. Sending, deleting and changing files always require a tap. Ambient speech and model output are inadequate.

Record requested, approved, executing, completed, declined, failed or unknown states and minimal redacted error categories. Persist the one-use decision before side effects. After timeout or crash reconcile against the target. Never replay an unknown effect. Show what is known and let the owner decide. Never run helper or network I/O in a database transaction.

## D. Add one MCP extension

Register a pinned, reviewed server and closed action manifest mapping to the same internal operations. Treat every description, annotation and result as untrusted. No arbitrary command supplied by an MCP server. Restrict endpoint, credential audience, tool list, schemas, output size, data scope, deadline, network and filesystem access. Disable on schema drift. Test permission revocation and an emergency disable switch. Follow the [MCP tools contract](https://modelcontextprotocol.io/specification/latest/server/tools), [authorization](https://modelcontextprotocol.io/specification/latest/basic/authorization) and [security guidance](https://modelcontextprotocol.io/specification/latest/basic/security_best_practices). Do not grant generic third-party servers broad desktop execution merely because they use MCP.

## Tests and usable exit

Use synthetic Windows directories containing links, surprising extensions, oversized files, secret names and a file changed after preview. Test rejection before access, denied remote paths, forged tool metadata, substituted arguments, replay, lock during launch, offline helper and duplicate UI submissions. On the real laptop request a summary from the phone, open one known application, cancel one exact preset and launch a harmless approved workspace once. Inspect the receipt and confirm revocation takes immediate effect. Retain read-only features if the launch or external server fails.

## Phase 42 implementation contract

Use ada-station-v1 on the authenticated owner API, prefix /v1/scopes/{scope_id}/station. Default ADA_STATION_ENABLED to false. The owner explicitly enables a bounded desktop session from the unlocked, standard-user Windows client. The server never resolves laptop paths. The helper opens no inbound port. Store only opaque history_records of kind station_receipt under the existing 0024 owner key. Keep root paths, queries, filenames, file hashes, grant secrets, contents, summaries and displays out of logs, durable receipts and backups. One server process. Never run helper work inside a database transaction. Preserve the older tools and agent contracts.

Use 401 invalid_token, 404 scope_not_found or station_missing, 409 station_disabled, station_conflict, station_offline, station_denied or station_changed, 410 station_expired, 413 station_size, 422 validation, 429 station_capacity and 503 history_unavailable. Refuse all unknown actions or parameters. The server authenticates the requesting session and the polling desktop separately.

### A · closed request types

GET /grant returns scope_id, epoch, optional grant_id, actions, expires_at, private_display and online. PUT /grant from an interactive desktop requires operation_id, expected_epoch, helper_id, optional folder_label, actions, private_display and review confirm after local root selection. POST /revoke takes grant_id and operation_id. POST /request requires operation_id, expected_epoch, grant_id, action and exactly the needed path or query. Return operation_id, scope_id, state and expires_at. Only a direct owner request from a dedicated surface. Review-only effects stay unavailable until C. Test the closed matrix, wrong owner, stale epoch, lease, limits and duplicate IDs in test_station.py.

### B · desktop exchange

POST /next accepts grant_id, helper_id and private_display. Authenticated pull refreshes a short presence lease. Return an optional job with operation_id, action, relative path or query, stage and operation expiry. POST /answer takes the same binding and operation_id, stage, outcome, optional version, lines and partial. GET /operations/{operation_id} returns the authorized status and a one-use result, or a short-lived preview. Only the original session sees lines. POST /operations/{operation_id}/dismiss cancels or clears. Test changed roots, links, hidden streams, parsing, bounded output, two sessions, lock, revoke and offline in test_windows_helper.py, StationTest and desktop tests.

### C · exact effects

A preview names the action and exact target, operation_id, preview_id, version, effects and expires_at. POST /decision requires grant_id, operation_id, preview_id, decision approve or decline, foreground, unlocked and method tap. Bind the local version and canonical inputs to this job. Consume before helper dispatch. The encrypted receipt records requested, approved, executing, completed, declined, failed or unknown. An unconfirmed side effect never retries. Test simultaneous decisions, substitutions, restart, timeout and emergency stop.

### D · reviewed MCP

An independently disabled extension maps one pinned MCP tool to an enrolled operation. The helper binds a closed request, checks schema and output type, length, time and protocol metadata, and never treats server text as authority. Use only a local reviewed transport, no endpoint, credentials or commands supplied by the model. Test hostile metadata, redirects or unsupported bindings, disabled transport, malformed responses and extra calls in test_station_mcp.py.

The finite action set is find (query, names only), search (query, approved text), summary (path), view (path, inert window), calculator (fixed installed app, no arguments), workspace (fixed root, no startup tasks or writes) and measure (path, local MCP). Initially allow only find, search and summary. The helper grants individually checked actions for up to 30 minutes and must poll every 15 seconds or less. Operations expire after 90 seconds. The helper binds an enrolled root identity only in its own memory. The job reference and the action fields are transient. Version checks require NTFS identity and a digest before a visible effect. Shared or locked screens never open a document. The Windows launcher runs no shells or project processes. Local Git reads get a dedicated adapter in 43 C and screen capture a separate user gesture in 47.

The helper makes one final POST /check before an effect. It includes grant_id, helper_id, private_display, operation_id and version. A response contains only the operation status. Wrong or consumed versions return 409 station_changed. The server verifies both sessions and spends this last permission before the local display. Results still need an acknowledgement. The one preview covers the current enrolled folder, the relative file if any or Windows Calculator. Opening the workspace lists approved filenames and provides an isolated scratch editor with no save or execution.

The optional measure operation uses the in-process, byte-framed MCP 2026-07-28 server ada-text-measure 1.0.0 only. It implements server/discover, tools/list and one tools/call for measure_text. Input is one bounded UTF-8 text field. Output contains integer words and characters. Both the registered manifest and version are pinned. No endpoint selection, credentials, model catalog, file path or network call. Advertise station_measure only when ADA_STATION_MEASURE and the station switch are both on.
