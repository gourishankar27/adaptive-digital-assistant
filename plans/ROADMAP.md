# ADA roadmap for daily use and adaptive assistance

**28 December 2026 · Consolidated plan for review · Documentation only**

[Daily reliability](phase-33-daily-reliability.md) · [Model and identity](phase-34-local-model-and-identity.md) · [Adaptive goals](phase-35-adaptive-goals.md) · [Source audit and open checks](roadmap-evidence.md)

## Verdict

Build toward one personal assistant that helps its owner follow through. First remove the lifetime usage limits, make offline behavior predictable and prove that the assistant can change tactics on one real goal. Start collecting useful local history early, so later coaching and recaps have evidence to work with.

The largest risk is combining intimate history, untrusted outside text and the power to act. Keep routine, authorized local reads easy. Make the system enforce what can be read, revealed or changed even when the model misunderstands. The largest performance risk is fitting language, speech and vision into one laptop under ordinary development load.

Cut the default always-listening welfare check, continuous location tracking, unrestricted desktop automation and a second full assistant on the phone. Defer extra models until data shows a gap. Keep the robot as a separate final project. The strongest early demonstration is one changed tactic, an explanation of why it changed and real progress the owner can verify.

## What exists and what changes next

The reviewed source is local `main` at `e1af7e0`. The locally available `origin/main` at `05076a0` changes only documentation. The Google Calendar branch is already merged via `dad9abe`. It provides a limited, terminal-only read integration. No Calendar chat, Calendar writes or Gmail integration is implied. The implementation and tests outrank older plans.

Phase 33 is occupied. 33.1 has local implementation and prior automated evidence. Physical acceptance remains open. Preserve 33.2 for hands-free turns, 33.3 for availability and 33.4 for Windows voice. The first work below extends 33.1 and brings 33.3 forward. Keep 33.2 and 33.4 gated in Phase 38. New numbers start at 34. The first three delivery specifications cover 33, 34 and 35. The later rows link to individual plans covering the remaining features.

The existing work, scheduling, expression, curiosity and reflection features provide useful building blocks. They do not yet form a goal coach. Android has approved transcripts, on-device speech options and an armed cue. A physical wake trial, automatic private playback and a certified laptop speech service are different milestones. The study of on-device answers did not clear its quality gate. Keep authoritative chat on the laptop.

## Settled product decisions

| Decision | Effect on the design |
|---|---|
| No lifetime conversation limit | Remove `MAX_OWNER_ATTEMPTS` and the two separate voice history ceilings. Never require erasing old answers to send another. Keep protections against runaway retries of one operation. |
| Local, useful history | One opt-in per source and declared purpose. Automatically gather useful records within that grant. Give the owner off, inspect, correct, export and delete controls. Routine authorized reads work without another tap. |
| Readable journal | Ordinary local Markdown files are the source of truth. Protect the folder through Windows permissions and volume encryption. Encrypt indexes, caches and backups. Explicitly disclose plaintext exposure to apps running as the owner. |
| No daily limit on initiating | New outreach has no daily counter. Suppress duplicate or irrelevant messages and pause a faulty burst. A person can pause, resume, defer or block any topic. |
| Hands-free before speaker verification | Allow general replies. Route private answers to a verified, unlocked screen. Locked screens and notifications carry no private detail. Speaker matching later adds a privacy check and can never sign anyone in. |
| Keep Google details out of chat history | Use a separate, short-lived answer surface within chat. Omit Google queries, results, prompts, generated summaries and spoken content from persistent history and backups. |
| Owner controls outcomes | ADA may choose a different allowed strategy. The owner alone changes or drops a goal. Preview and confirm each write, send or delete in a file or account. Lower-risk spoken confirmation needs a dedicated, verified approval flow. |
| One ADA across devices | One Windows authority, Android and Windows clients, optional watch sensors. Keep local inference the default. Any future cloud request needs the owner's key, a visible switch and approval of the exact question each time. |

## All 35 feature decisions

**Now** means a first usable slice in Phases 33–39, including early capture. **Later** means behind a named dependency. **Cut** means outside the baseline. A later extension of a Now row still needs its own acceptance checks. Names below refer to existing modules, clients or studies that can be reused. None implies a complete new feature.

| # | Feature | Call | Why and first useful result | Existing ADA starting point | Phase |
|---|---|---|---|---|---|
| 1 | Reliable voice | Now | Measure wake first. Tune pronunciation, compare Whisper, then stream safe Bella sentences with phone fallback. | 29/32/33.1, `HelloAdaService`, `VoiceController`, `streaming.py` | 33, 37–38 |
| 2 | Feminine identity | Now | Make AI identity, she/her and voice selection consistent while preserving old conversations. | `personality.py`, `expression.py`, `voice_style.py`, Kokoro selector | 34, 37 |
| 3 | Adaptive goals | Now | Learn which tactics help one goal through feedback during ordinary chat. | `work.py`, `learning.py`, `curiosity.py`, scheduling | 35 |
| 4 | Mood from voice | Later | Start with explicit check-ins. Only add acoustic estimates that improve on self-report history and accept corrections. | Phase 14 expression, voice styles, Phase 28 review | 35, 45 |
| 5 | Voice ID | Later | Reduce private speech in front of the wrong listener. Screen access works earlier. | Login sessions, `WakeAuthority`, audio coordinator | 38, 45 |
| 6 | Phone backup | Now | Preserve local wake, simple timers and encrypted draft requests offline. Avoid low-quality mobile replies. | Phase 19A study, Android secure store and pending messages | 33, 38 |
| 7 | Laptop actions | Later | Start with scoped find and summarize. Add document opening, fixed app launches and a reviewed development preset. | Phase 12 tools, agent approvals, host supervisor | 42 |
| 8 | MCP tools | Later | Prove the same read boundaries on one external server before accepting extensions. | `google_mcp.py`, `tools.py`, `agents.py` | 40, 42 |
| 9 | Google Calendar | Later | Terminal reads exist. Add temporary chat and voice reads, then separate create, reschedule and delete steps. | `google_account.py`, `google_mcp.py`, `calendar_tools.py`, 28 fixtures | 40, 43 |
| 10 | Gmail | Later | Local read-only search and summaries after hostile content and transient answer tests pass. | Google browser sign-in pattern, tool validation, research isolation | 43 |
| 11 | Screen help | Later | One selected window or screen per explicit request, with preview and cancel. | Document provenance, approved tools, authenticated transport | 47 |
| 12 | Focus mode | Later | Hold ADA interruptions during focused work. System-wide changes require a separate choice. | `scheduling.py`, quiet settings, inbox | 41, 44 |
| 13 | Rubber duck | Later | Work through a bug with the selected code snapshot, read-only. | Document sources, `retrieval.py`, question and listen styles | 46 |
| 14 | Watch data | Now | Start with synced sleep, steps and heart rate. Live beat intervals need a separate feasibility trial. | Android authenticated HTTP, encrypted journal, scheduling | 39, 45 |
| 15 | GitHub activity | Later | Observe selected local repositories first, then read approved GitHub projects. Ask about delays. | Work scopes, Phase 12 read tools, Phase 28 reports | 42–43 |
| 16 | Listening log | Now | Start a permitted local history while there is time to collect it. Coverage and duration are estimates. | Android lifecycle and secure storage, import validation | 36, 39 |
| 17 | Music by mood | Later | Use requested context and eligible history. Try Android playback only with compatible, permitted players. | Preferences, approved tool path and explicit tone | 44–45 |
| 18 | People memory | Later | Show a sourced conversation note before a meeting. Require linked deletion first. | `entities.py`, `consolidation.py`, `proposals.py`, schedules | 43, 48 |
| 19 | Speaking first | Later | Start with a quiet message. Add neutral speech only with reliable mode and privacy checks. | Curiosity, reminder inbox, Phase 28 drafts, audio coordinator | 41, 45 |
| 20 | Bedtime check-in | Now | User starts a short reflection. Offer an optional wind-down and stop when asked. | Voice styles, self-reports, existing work and reflection reports | 39, 45 |
| 21 | Promise keeper | Later | Suggest a commitment for review. Follow up only after acceptance. | Proposal review, work previews and reminders | 41 |
| 22 | Future you | Later | An explicitly recorded personal clip can be replayed privately after backup and deletion work. | Voice lifecycle, schedule occurrences, encrypted backup | 45, 48 |
| 23 | Argue with me | Later | Offer a counterargument with dated, exact, verifiable quotes or say evidence is missing. | `evidence.py`, source versions and retrieval | 46 |
| 24 | Journal | Now | Start a readable local entry, a journal view and explicit export early. | Reviewed capture, document preview, `operations.py` | 36 |
| 25 | Life recaps | Later | Weekly first. Longer stories need coverage, dates, sources and deletion-safe regeneration. | `reflection.py`, work briefs, episodes | 48 |
| 26 | Life search | Later | Find similar periods with links and uncertainty. Separate reported happiness from a prediction. | Scope and time filters, hybrid retrieval, source cards | 48 |
| 27 | What works for me | Later | Offer a small reversible experiment and measure a defined outcome. | Preference learning, work history and reflection | 48 |
| 28 | Camera vision | Later | Verify the installed model on images first. One approved photo per question. | Ollama provider, upload checks, Android capture lifecycle | 34, 47 |
| 29 | Where did I leave it | Now | Start with a reviewed location note. An image can later suggest a last-seen observation. | Memory review, entities and source timestamps | 36, 47 |
| 30 | Desk robot | Later | Separate low-risk hardware demo after software is stable. | Authenticated client contract and expression state | 50 |
| 31 | Open source release | Later | A public repository still needs a license, reproducible setup and safe redistribution. | Phase 20 release checklist, build locks and synthetic evaluations | 49 |
| 32 | Modes | Later | Put a persistent override on both clients before any unsolicited speech. | Owner preferences, scheduling and capabilities | 41, 44 |
| 33 | Quiz me | Later | Prefer source-backed spaced practice and transparent grading. Small excerpts work first. | Documents, PDF extraction, work goals, scheduling | 46 |
| 34 | Quiet check-in | Cut | Silence is weak evidence of distress and ambient listening is costly. Reopen only with a measured benefit and separate consent. | Existing mic ownership and pause controls only | Optional study after 44 |
| 35 | Knows where I am | Later | Named places, coarse transitions and context-specific suggestions. Avoid a movement trail. | Android consent, work context and inbox | 44 |

## Build order and dependencies

There are 18 numbered stages including the Phase 33 continuation and the separate robot. Each arrow describes a separately testable delivery. Stop after a useful slice. A later number is an ordering preference. Only the prerequisites in the second column are required. Avoid turning the later groups into multi-feature implementation requests.

| Phase | Required inputs | Increment and interface | Failure check and usable exit |
|---|---|---|---|
| [33 · Daily reliability](phase-33-daily-reliability.md) | Current stream, Android login and 33.1 | Remove three lifetime checks → preserve sign-in across outages → show availability and separate local wake → physical acceptance. | Cross 1,001 and replay the first turn. Run eight hours armed including an hour offline. Keep tap-to-speak if the hardware gate fails. |
| [34 · Model and identity](phase-34-local-model-and-identity.md) | Existing local model, 33 A for long runs | Equal benchmarks → shared residency policy → explicit new identity version and voice preference. | Run cold, warm and loaded comparisons. Legacy conversations replay. A slow model cannot win by default. |
| [35 · Adaptive goals](phase-35-adaptive-goals.md) | 33 A, work, ordinary chat and consent | Enroll one goal → present an optional in-reply step → learn from structured feedback. | Two-week owner trial. Show an actual useful step and a changed tactic. A refusal suppresses the offer across clients. |
| [36 · Local history and journal](phase-36-journal-and-private-history.md) | Existing backup, deletion and authenticated Windows access | Confirm one readable file → journal list, view and export → encrypted index, selective erase and restore. Add reviewed last-seen notes. | Reopen an external edit without overwriting it. Restore an older backup after deletion. No erased entry returns and unrelated goals still open. |
| [37 · Laptop speech](phase-37-laptop-speech.md) | 34 resource report, authenticated Android transport | Chunked recognition and vocabulary → phone fallback → first safe sentence with Bella. | Compare 60 labeled utterances and 50 complete turns. Force disconnects and interrupted playback. Keep manual local speech if slower or unsafe. |
| [38 · Wake, hands-free and phone fallback](phase-38-hands-free-and-offline.md) | 33 D for hands-free, 36 for saved clips, 37 for laptop audio | Tune keyword → 33.2 typed speech provenance and private display → offline timers and draft queue → Windows owner window and 33.4 tray voice. | Held-out calls, 24 hours of negative exposure, lock and replay checks. An offline timer works. A queued turn sends at most once after review. |
| [39 · Early history and bedtime](phase-39-health-listening-and-bedtime.md) | 36 encrypted intake and deletion. Sources independent. | Sleep import → user-started bedtime → steps and heart rate. Separately, validated listening import → filtered sessions. | Reconcile a delayed sleep update, a deleted record and a paused or switched player. Missing permissions leave the other sources working. |
| [40 · Bounded tools and Calendar](phase-40-bounded-tools-and-calendar.md) | Phase 12, 19B, session checks, new ephemeral answer path | Freeze the user-requested reads → Calendar chat card → voice to private screen → single personal event creation. | Hostile titles trigger zero extra calls. Reload reveals no event details. Confirm exactly one event even after an uncertain response, or show unresolved status. |
| [41 · Modes and outreach](phase-41-modes-and-outreach.md) | 35, existing schedules, authenticated phone and Windows settings | Manual mode and an inbox → quiet notifications → neutral home opener → reviewed promise suggestion. | Simultaneous clients emit once. Test override, stale presence, guest, focus, burst pause and lock. Owner-started chat still works. |
| [42 · Windows actions and MCP](phase-42-windows-actions-and-mcp.md) | 40 authority checks, authenticated Windows helper | Approved-folder reads → safe document and app launches → fixed development preset → one audited MCP read adapter. | Reject path escapes and changed targets. A remote request opens exactly the approved item. A crashed helper cannot duplicate a launch. |
| [43 · More sources and Calendar changes](phase-43-gmail-github-and-calendar-changes.md) | 36, 40. Local Git also uses 42. | Reschedule an owned event → separate Gmail read grant → local Git and GitHub summaries → Calendar deletion last. | Verify stale event conflict, hostile mail, missing credentials and delayed activity. Reconcile each write before another attempt. |
| [44 · Context, focus and music](phase-44-places-focus-and-music.md) | 41. Listening history optional. | Multi-signal Auto → named-place transitions → offer focus → eligible player handoff. | Disable location mid-trip. Test wrong mode, no handler and unreliable background delivery. Provide manual mode, ADA-only focus and a song suggestion. |
| [45 · Voice privacy, mood and watch study](phase-45-speaker-mood-and-watch.md) | 36, 37, 38. Watch needs 39. | Speaker privacy test → correctable prosody hints. Independently test live watch intervals and controlled personal recordings. | A replay or uncertain result never unlocks an account. Compare with self-report and sensor quality. Keep private screen, self-report and synced sleep if studies fail. |
| [46 · Study and code companion](phase-46-study-and-code-companion.md) | Work and approved documents. Live code selection needs 42. | Cited quiz cards → scoped read-only code session → sourced counterargument. | Verify each answer and quote against the pinned revision. Stop on stale selection or unsupported claims. |
| [47 · One-shot vision](phase-47-on-demand-vision.md) | 34 image test and 40 untrusted-content checks, 36 for remembered observations, 42 for laptop capture | Single camera question → selected screen capture → explicit last-seen confirmation. | No capture after cancel or session change. Embedded text triggers no action. A wrong object match remains a rejected suggestion. |
| [48 · People, search and recaps](phase-48-people-life-search-and-recaps.md) | 36 deletion proof plus enough approved source coverage | Last-conversation card → search by period → weekly narrative → monthly and yearly stories → one experiment. Route personal clips through private playback. | Remove a person, rebuild and restore. Quotes, aggregate counts and missing weeks remain verifiable. Never infer a cause from a trend. |
| [49 · Release preparation](phase-49-release-and-model-choice.md) | Stable chosen subset and license inventory | Reproducible setup and model switch → synthetic demo → independent clean install and review. | A new user can configure their own keys, turn sources off and restore demo data. Withhold components with unresolved rights. |
| [50 · Desk robot](phase-50-desk-robot.md) | Separate hardware scope and stable narrow interface | Simulated response → limited bench movement → opt-in speaker orientation and gentle expression. | Disconnect and emergency stop leave actuators safe. No access to history, raw room audio or tools. |

**Parallel opportunities for one developer.** Start the first journal file and listening-format validation during the coaching trial. Begin recognition benchmarks once the model baseline exists. The two-week observation and the phone's battery trial need elapsed time without blocking unrelated design. Calendar read safety can be verified with synthetic fixtures without waiting for voice. Do not delay the core goal pilot for a wearable or automatic emotion detection.

## Rules that need explicit revision

These are proposed changes to named rules. The owner decisions above settle product behavior. New authorization, storage and delivery paths still need implementation review and tests. If a gate fails, keep the safe path in that row. No personality, prompt, model, nearby device or recorded voice can grant a permission.

| Current rule or boundary | Proposed new rule | Retained protection or fallback |
|---|---|---|
| Streaming and both voice paths count lifetime usage | Remove the three counts in Phase 33. | Bounded attempts for one ID, cancellation, concurrency, timeouts, request size and honest backup warnings. |
| 33.1 wake depends on live server verification | Separate the locally armed detector from the grant to read or send. | No private service while disconnected. Stop on explicit revocation, sign-out or microphone permission loss. |
| Approved, on-device transcripts only | A new optional audio path reaches the owner's laptop. Hands-free speech carries distinct unreviewed provenance through the entire pipeline. | Manual review stays available. No promotion to an owner fact, goal, approval or training sample. |
| Completed replies are the safe playback boundary | Permit early locally synthesized sentences only on a constrained, interruptible general-answer path. | Never speak provisional tool results, citations, private data, promises or action outcomes. Commit the final answer once. |
| Prompt identity belongs to versioned conversations | New versions express one female AI identity and user-selected voice across clients. | Explicit upgrades and old replay. No changes to trust, tone consent or privileges. |
| Phase 12 is a closed, read-only registry with approval per call | Add a separate direct-request route for an enrolled account, purpose, root, query range and resource type. Explicitly enabled collectors have fixed schedules and fields. | Keep legacy agent approvals. New sources, wider access and provider approvals require a fresh owner decision. |
| No general executor or account mutations | Introduce fixed capabilities one at a time. Every file or account change has an exact confirmation and one-use authorization. | Unknown outcomes require reconciliation. No bulk action, arbitrary shell or approval from retrieved text. |
| Model output and external material are never authoritative | Freeze the operation and bounds from the direct owner request before any result enters the model. | The server enforces the permitted sequence. Even another read of the same source cannot be added by content. |
| Goals and reminders change through owner review | Opt-in coaching may select tactics and timing inside an agreement. | Goals, promises and schedules stay under explicit owner control. Refusal and correction take immediate precedence. |
| Phase 25 has a fixed catalogue, cadence, 30-day repeat check and limited inbox/interview counts | Add an independently versioned coaching and outreach policy with **no daily cap**. Existing limits on legacy interview or inbox requests cannot throttle the new path. | Topic suppression, meaningful change, quiet hours, one follow-up per turn and a malfunction pause. Preserve legacy behavior until explicitly migrated. |
| Phase 27 uses a durable inbox and foreground polling. Phase 28 produces reviewable drafts. | Opt in to device delivery after a mode check. A new policy may offer an approved topic at a suitable time. | A generated draft alone cannot notify, speak, run a tool or create memory. Keep inbox-only fallback. |
| Tone is explicit. No automatic mood inference. | Separate permission for acoustic estimates from active, owner-directed speech. Only adjust expression or suggest a gentler tactic. | Self-report wins. No diagnosis, autonomous intervention, extra permissions or quiet-mode override. |
| No ambient capture for welfare inference | Keep ambient classification outside baseline. If reopened, use a distinct visible local classifier. | No recording, transcription, saved audio or automatic alarm. Normal wake and voice permissions do not enable it. |
| No passive cross-source history | One reversible grant per source and purpose for selected local records. | Encrypt sensitive fields and derived records. Keep Google content ephemeral. Readable journal files are the explicit exception at the application layer. |
| Owner-wide erasure and database-oriented backup | Add source and record deletion, downstream invalidation, file-aware encrypted backups and a current deletion ledger. | Preserve unrelated records and prompt versions. Refuse unsafe restore. Disclose copies outside ADA's control. |
| No automatic location or device-context inference | Opt in separately to named places and selected signals for Auto. | No trail or online place lookup. Manual mode persists. Privacy uncertainty vetoes speech. |
| One local model boundary | Future cloud use is off by default. Show the exact standalone question and provider for one approval. | No files, memory, retrieved content, speech, credentials, system history or automatic retry to a cloud model. Refusal keeps the turn local. |

## One assistant across three devices

| Component | Responsibility | Data allowed to cross the boundary |
|---|---|---|
| Windows laptop | Authenticated ADA server, local PostgreSQL, encryption keys, backups, history, policy, goals, scheduling, local Ollama, separate speech service, tightly limited action helper and optional Windows client. | Clients use versioned ADA HTTPS APIs only. A desktop helper accepts typed local requests from the authenticated service. Native clients never connect to PostgreSQL or Ollama. |
| Android | Wake cue, phone speech fallback, chat, approvals, mode control, timers, opt-in sensor adapters, notification filtering and short encrypted recovery queue. | Owner-bound request IDs and epochs, approved text or bounded audio, minimal selected records and acknowledgements. No full replica or general on-phone reasoning. |
| Watch | Initially supply synced measurements through the phone. Later collect approved intervals during an active sensor session. | Timestamped valid samples or aggregates with quality and source. No chats, contacts, journal or action authority on the watch. |
| Third parties | Selected providers serve explicitly authorized operations. Their own data and transport terms still apply. | Only the specific provider request. No sending unrelated local context. External service sign-in is separate from permission to use a cloud model. |

**Normal turn.** The client authenticates, supplies an idempotent request ID and the current conversation. The server verifies owner, scope, time, deletion state and feature versions before constructing candidates. It freezes eligible sources, reserves local state, closes the transaction, then performs model or network calls. It rechecks before any disclosure or effect. Partial output remains provisional. Completion is committed once with its versions. Failed or repeated operations resume safely. Secret tokens, raw speech, prompts and private quotations stay out of operational logs.

**Temporary turn.** Detect a Google operation or a private one-shot capture before entering normal durable chat. Prefer an explicit integration chip or a no-save request classification step. Hold the user query and source response only in bounded volatile buffers. Avoid normal Android pending journals, generic chat traces, event deltas, conversation titles, clipboard, reply auto-play, app-switcher thumbnails, notifications, embeddings and backups. Never silently route an ambiguous private query through the normal log. If a regular chat asks for Google details, offer a temporary lookup before fetching. Close or expire the card and show a generic placeholder at most. A restart requires a new request.

**Collector.** A clear grant names source, purpose, fields, frequency, retention and destination. No additional approval for every sample or routine bounded read. Use a source-specific cursor, stable record key and version, capture and effective time, time zone, origin, confidence and deletion state. Queue with encryption, deduplicate on the laptop and discard queue payloads on acknowledgment or expiry. Backfill gaps explicitly and expose missing coverage. Stop on revoked consent. Never interpret new content as a user command.

**Connectivity and compute.** Keep the existing private HTTPS deployment pattern, one [Uvicorn worker](https://uvicorn.dev/settings/) until capacity coordination is shared, and [FastAPI worker memory constraints](https://fastapi.tiangolo.com/deployment/server-workers/). Restrict [Caddy proxying](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) or [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) to intended clients. A private network can still use [encrypted relays](https://tailscale.com/docs/reference/derp-servers). Disclose that distinction. For strict device-only location, compute locally and send only the derived state over a verified acceptable path or keep it on the phone. No public listener, external push payload, new relay or hosted inference by default.

The [model phase](phase-34-local-model-and-identity.md) allocates a 16 GiB GPU and 32 GiB system with a 12 GiB language GPU envelope and 4 GiB system headroom. Foreground speech and chat preempt optional summaries. Keep one generation in flight, cap context, measure p50 and p95 at each boundary and run background analysis only while idle. Treat 3 seconds typical and 5 seconds p95 to first safe audio as proposed targets. Model tags, package size and arithmetic are insufficient to certify fit.

## How to use the individual plans

The phase files are the working specifications. Select one checkpoint at a time. Each names its inputs, proposed interface, failure behavior, verification and an observable exit. A successful checkpoint never grants permission to implement the rest of a phase. The [source audit](roadmap-evidence.md) explains discrepancies between the proposals and the current tree.

| Review question | Where the decision lives |
|---|---|
| What is permitted to run without a second prompt? | [Windows risk table](phase-42-windows-actions-and-mcp.md) and [direct tool authority](phase-40-bounded-tools-and-calendar.md) |
| How is the goal protected from its coach? | [Pilot and learning rules](phase-35-adaptive-goals.md) |
| Which device may speak, and when? | [Delivery rules](phase-41-modes-and-outreach.md), [Auto and focus](phase-44-places-focus-and-music.md) and [speaker privacy](phase-45-speaker-mood-and-watch.md) |
| Which records survive, and how are they erased? | [Readable files and recovery](phase-36-journal-and-private-history.md), [source imports](phase-39-health-listening-and-bedtime.md) and [linked life history](phase-48-people-life-search-and-recaps.md) |
| Which parts could be shared publicly? | [Release gates and model choice](phase-49-release-and-model-choice.md) |

## Shared engineering and validation requirements

These apply to each checkpoint. Proposed endpoints, capabilities and record names acquire meaning only after implementation and contract review. Existing clients must continue working.

1. **Check the baseline.** Inspect the current head, [architecture](../docs/ARCHITECTURE.md), [OpenAPI](../contracts/openapi.json), [standards](STANDARDS.md), status, migrations, tests, client versions and evidence for dependencies. Distinguish proposed, implemented, locally checked and target-verified. Do not promote old test results to new ones.
2. **Test the invariant before expanding writes.** Cover a valid owner, another owner, expired session, wrong scope and time, stale epoch, changed revision, duplicated ID, concurrent requests, partial failure, restart and revocation. Keep authenticated server authority for every private request. Protect secrets, prompts, source quotes, media, places and private output from logs and public fixtures.
3. **Version contracts.** Bind payload, origin and action to request or operation ID. Preserve immutable evidence, old prompt snapshots and authorized completed replay. Gate new clients by actual capabilities. Keep server, Android and web parsers, contract tests, dependency locks and build wrappers synchronized. Store portable paths with forward slashes and test Windows behavior.
4. **Migrate only if needed.** Inspect the active [Alembic history](../migrations/versions) at implementation. Continue after the actual head. Never modify released migrations. Review [generated migration candidates](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) manually. Build clean and populated-upgrade fixtures on disposable PostgreSQL. Compare schemas, constraints, indexes and tenancy. Test [concurrency and lock order](https://www.postgresql.org/docs/current/explicit-locking.html), affected deletion inventories, backup readers and current-ledger restore to a fresh isolated database. Include key and file recovery when applicable.
5. **Ship a reversible slice.** Keep network calls outside database transactions, foreground work ahead of reflection, and one server worker until capacity is coordinated across processes. New adapters start disabled. Test loss of a provider or feature flag, cancellation and fallback. Reverting a flag must preserve consent history and already approved data. Never roll back privacy by restoring a stale backup.
6. **Record evidence.** For future implementation run the applicable pytest, Ruff, PostgreSQL, client, real HTTP, accessibility, lifecycle and physical device checks prescribed by the repository. Record exact versions, results, skips, failures and unresolved gates in status and work log. Documentation validation alone cannot certify a feature.

## Main risks and unresolved choices

| Risk | How to decide | Usable fallback |
|---|---|---|
| Messaging history grows past backup capacity | Test long-run growth and full restores. Surface backup age, space and failures. | Keep history accessible and switch to a tested file-aware format before expanding ingestion. |
| ADA becomes intrusive | Review the goal trial, unwanted timing, burst tests, mode errors and corrections. | Owner-initiated coaching or inbox only. |
| Speech competes with the main model | Compare p95 time, quality, VRAM, RAM and heat under a normal load. | Phone recognition, CPU synthesis and typed answers. |
| A provider reaches a second tool or leaks into history | Run hostile-content and persistence canary tests, including after restart and restore. | Disable that adapter and retain ordinary local chat. |
| Deletion is incomplete or a folder syncs | Verify storage location, key recovery, conflicting edits and a deleted-record restore across devices. | Keep information in the owner's chosen local file, without secondary indexing. |
| Watch, listening, focus or location access proves unreliable | Measure latency, coverage, energy, device support and policy scope separately per adapter. | Self-report, manual places, ADA-only focus and a local player. |
| Release terms or personal artifacts are unresolved | Review license inventory, metadata, history, provider rules and clean installation. | Private development and a synthetic demo with cleared components. |

The main open product choices are the first trial goal and its success measure, the allowed folder and app lists, tolerance for measured phone battery cost, which watch and player adapters perform adequately, and the final distribution license. None blocks the first reliability checkpoint. No unverified model, future integration or external policy is assumed to pass.

**First implementation candidate for later approval.** Phase 33 A removes the lifetime stream and voice limits with replay and failure tests. Stop after that change for review. The next product decision comes from the Phase 35 goal trial.
