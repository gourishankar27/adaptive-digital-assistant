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
