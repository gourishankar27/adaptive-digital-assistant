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
