# Source audit and review decisions

**28 December 2026 · Static review for the [roadmap](ROADMAP.md).** This is a planning record. No feature, schema upgrade, device trial or provider connection is certified by it.

## Baseline and evidence

The local checkout is [`e1af7e0`](https://github.com/gourishankar27/adaptive-digital-assistant/commit/e1af7e0e8e6b1012dc770643692e163629e22c05). The available remote-tracking reference is [`05076a0`](https://github.com/gourishankar27/adaptive-digital-assistant/commit/05076a09c7fa88111443e7c12013e2bd0ba8c23b). Their diff contains eight documentation files. Source, apps, migrations, tests, scripts, contracts and evaluations match. This comparison uses local Git references. It does not claim that a newer upstream commit cannot exist.

The read-only Calendar branch tip `e37f3eb` is an ancestor of local HEAD. The merge is `dad9abe`. The last reviewed migration is [0022](../migrations/versions/0022_long_reviewed_voice.py), with the [v8 backup mapping](../src/ada/operations.py#L238). [Status](STATUS.md) and [work log](WORKLOG.md) contain prior results with real skips and different dates. The previous [Phase 33 document](version1_plan/phase-33-always-on-hands-free-voice.md) remains useful for acceptance and history. The current roadmap resolves planning conflicts without changing archived files.

## Twelve findings checked against source and tests

| # | Assessment | Evidence and consequence |
|---|---|---|
| 1 | Confirmed for streaming, with an extra voice cap | [Registration](../src/ada/streaming.py#L61) counts persisted attempts per owner and per request. [Duplicate handling](../src/ada/streaming.py#L107) returns status for completed or running requests. [Ordinary non-streaming chat](../src/ada/service.py#L265) has a distinct reservation path. [Short voice](../src/ada/voice.py#L13) and [long voice](../src/ada/long_voice.py#L185) each have a separate 1,000-record limit. [Stream](../tests/test_streaming.py#L414) and [voice](../tests/test_voice.py#L218) tests enforce rejection. Remove all three owner ceilings. The [24-hour cursor rule](../src/ada/streaming.py#L412) is not a reason to delete attempts. |
| 2 | Confirmed risk during password rotation | [Coordinator](../apps/android/app/src/main/java/dev/ada/assistant/data/PasswordRefreshCoordinator.kt#L51) rejects pending refresh and [writes the marker before HTTP](../apps/android/app/src/main/java/dev/ada/assistant/data/PasswordRefreshCoordinator.kt#L61). Cached access can avoid rotation. An offline launch need not always fail. [Server revocation on reuse](../src/ada/passwords.py#L210) explains why clearing every timeout would be unsafe. Reuse the [existing readiness check](../apps/android/app/src/main/java/dev/ada/assistant/data/ServerProfiles.kt#L95). |
| 3 | Confirmed disarm path | [Wake verification](../apps/android/app/src/main/java/dev/ada/assistant/audio/WakeSessionMaintainer.kt#L14) can return null after connectivity errors. The [service loop](../apps/android/app/src/main/java/dev/ada/assistant/audio/HelloAdaService.kt#L94) stops on failed renewal and checks every 30 seconds. The [lease also expires](../apps/android/app/src/main/java/dev/ada/assistant/audio/WakeAuthority.kt#L16). Separate local keyword permission from server authority. |
| 4 | Confirmed future trust issue | Current [short](../src/ada/voice_api.py#L14) and [long](../src/ada/long_voice.py#L79) input require approval. There is no current hands-free submission to mislabel. If naively added, [reservation](../src/ada/service.py#L449) creates the user event before registration, [evidence](../src/ada/evidence.py#L61) uses `user_explicit` and [source versions](../src/ada/models.py#L204) restrict labels. [Long voice readback](../src/ada/long_voice.py#L251) expects explicit trust. A durable new trust class needs an additive migration plus end-to-end changes. |
| 5 | Confirmed gap in linked removal | The [erase job](../src/ada/deletion.py#L268) clears owner content and advances the global epoch. [Work item](../src/ada/work.py#L79) and [list](../src/ada/work.py#L365) checks depend on that epoch. [Backup ledger](../src/ada/operations.py#L182) and [restore](../src/ada/operations.py#L339) need record-level coverage. Existing object controls do not establish a comprehensive person-to-all-copies purge. |
| 6 | Real integration risk | The [current Calendar loop](../src/ada/calendar_tools.py#L310) is transient. [Terminal output](../src/ada/cli_google.py#L109) deserves care. Reusing normal [chat persistence](../src/ada/service.py#L325) for Google data could retain content in several stores. The [Workspace data policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy) addresses permanent copying and allowed caching. Use no-save temporary content for both providers. |
| 7 | Confirmed coaching gap | [Templates](../src/ada/curiosity.py#L25), [cadence](../src/ada/curiosity.py#L471), [30-day repeat check](../src/ada/curiosity.py#L509), [channel limits](../src/ada/curiosity.py#L545) and [hour deferral](../src/ada/curiosity.py#L625) differ from the new policy. [Android](../apps/android/app/src/main/java/dev/ada/assistant/ui/ChatViewModel.kt#L860) skips long input for this prompt. [Work follow-up](../src/ada/work.py#L522) is owner-requested. [Changing work](../src/ada/work.py#L310) can pause reminders. Separate tactics from goal edits and ordinary curiosity. |
| 8 | Valid comparison criticism | [Configuration](../src/ada/config.py#L14) defaults to the older model, 8,192 tokens and one generation slot. [Agent settings](../src/ada/agent_provider.py#L67) and [Calendar evaluator](../scripts/evaluate_calendar_tools.py#L93) differ. [The evaluator](../scripts/evaluate_calendar_tools.py#L60) scores a first call. Equal quality and load testing must apply to all candidates. A hidden local context setting or guaranteed unload delay cannot be inferred from these files. |
| 9 | Confirmed limited loop risk | [Tool output is labeled untrusted](../src/ada/calendar_tools.py#L298), yet [the next completion](../src/ada/calendar_tools.py#L316) can request another permitted read. [The closed Google client](../src/ada/google_mcp.py#L12) restricts this to four Calendar reads today. Freeze inputs, argument bounds, query and deterministic pagination before retrieval. A source allowlist alone is insufficient. |
| 10 | Settings confirmed, cause unproven | [Android configuration](../apps/android/app/src/speechNative/java/dev/ada/assistant/audio/LocalSpeechFactory.kt#L40) sets eight trailing blanks and a 0.5 threshold. [Pack preparation](../scripts/prepare_private_voice.py#L115) writes one phrase tokenization. Test pronunciation, blank count and threshold against held-out sessions before training. |
| 11 | Method corrected | The [physical gate](version1_plan/phase-33-always-on-hands-free-voice.md#L66) includes eight armed hours. Separate that test from wake accuracy. Start with five settings of twenty live trials plus a day of negative exposure. Report uncertainty for counts, repeat weak conditions and avoid unsupported accuracy claims. |
| 12 | Confirmed bounded ingestion and backup | [Documents](../src/ada/documents.py#L35) allow 256 KiB per upload, 100 files, 20 versions and 10 MiB per owner. [PDFs](../src/ada/pdfs.py#L11) have a 16-page bound. [Recovery payload](../src/ada/operations.py#L29) is bounded at 256 MiB. The v8 database archive and ledger do not cover a future independent journal folder, portable keys or retained clips. Selected excerpts can support the first quiz. |

**Additional capacity checks.** [Work receipts](../src/ada/work.py#L146), [work revisions](../src/ada/work.py#L275), [items](../src/ada/work.py#L299), [briefs](../src/ada/work.py#L484), [curiosity receipts](../src/ada/curiosity.py#L23) and [scheduling](../src/ada/scheduling.py#L36) have separate limits. Audit retention behavior, recovery contracts and user-visible exhaustion before reusing them for recurring events. Do not implement a new counted receipt for every passive sample. This is not a blanket request to remove safety, payload, rate, document or per-request bounds.

## How the two proposals were reconciled

- Keep the detailed coaching loop, explicit memory and performance budgets, personal file recovery, risk classes and source-specific verification. Use a smaller set of numbered phases with separately reviewable changes and a plan file for every stage. Keep the original 33 labels and correct the first new phase number.
- Move removal of the three lifetime checks ahead of model work. A broad cleanup of finished streams risks losing status. Session refresh safety needs more than a reachability probe. Retain the uncertain-outcome marker when a request may have reached the server.
- Give identity and model evaluation a separate stage. Do not infer model speed, speech fit, real Calendar reliability or a production license from previous reports. Allow a text-only goal trial without waiting for sleep or voice ID.
- Use readable journal files with protected storage. Reject the interim chat-as-journal approach because ordinary chat has multiple durable copies and no verified entry-wide purge. Keep provider-sourced details outside stored chat and long-term recaps.
- Replace fixed daily outreach quotas for the new path with owner preferences, context, deduplication and a recoverable burst pause. Keep private replies available on protected screens before voice matching. Keep the ambient check-in outside normal release.
- Keep the Spotify developer platform outside scope. Imports and Android session access need separate terms and coverage tests. Defer unsupported sources independently. A public repository still needs a license and personal-data review.

## Where the two draft roadmaps landed

Use the first column as the only active numbering. The two middle columns are references for reviewers comparing the original longer proposal and the shorter alternative. Overlap means a draft milestone was split across independent checkpoints.

| Active phase | Astra draft | Claude draft | Decision |
|---|---|---|---|
| 33 | 33, 37 | Before 34, part of 36 | Keep the existing wake number, add daily reliability and separate offline permission from authentication. |
| 34 | 33 | 34 | Isolate the fair model comparison and identity. |
| 35 | 34 | 40 | Put conversational coaching before sensor-dependent experiments. |
| 36 | 35, 45, first step of 74 | 37, part of 46 | Keep readable files, selective deletion and a manual last-seen note. |
| 37 | 38–39 | 35 | Deliver recognition before laptop synthesis. |
| 38 | 33, 37, 40, 43–44 | 36, 39, timers from 40 | Keep separate acceptance for personalized wake, hands-free, offline drafts and Windows. |
| 39 | 36, 53, 59 | 37, 42 | Start sleep, listening and bedtime independently. |
| 40 | 48–49, 51 | 38 | Establish frozen tool permissions, then Calendar reads and a first confirmed create. |
| 41 | 41, 57–58, 61 | 40–41 | Manual mode and quiet delivery precede speech. Confirm commitments. |
| 42 | 46–48 | 38–39 | Narrow Windows helper, then external MCP extension. |
| 43 | 50, 52, 55, 76 | 43 | Keep mail and project reads separate. Delete Calendar events last. |
| 44 | 41, 56, 65–66 | 41, 44, 47 | Context, focus and permitted music. Ambient silence monitoring stays outside release. |
| 45 | 42, 54, 67, 75 | 42, 45, 50 | Test speaker privacy, affect, watch access and personal audio independently. |
| 46 | 60, 62, 64 | 47–48 | Ground learning, debugging and debate in selected sources. |
| 47 | 72–74 | 46 | One image flow with optional last-seen evidence. |
| 48 | 63, 67–71 | 42, 48–49 | Build search, people, playback and recap views from eligible history. |
| 49 | 77 | 51 | Review licenses and verify setup before publication. |
| 50 | 78 | Separate hardware | Keep the simulator and physical safety gates independent of core ADA. |

## What remains unverified

This review examined local files, available Git references, prior reports, tests as text and official documentation linked in each phase. The source drafts were treated as proposals. Existing validation in the status and work log is historical. The review used no private production records, new inference, provider connections, migration runs, application tests, installations or physical devices.

Earlier local metadata inspection showed the requested model advertising image support. The public plan uses a generic hardware envelope. No public package description proves the actual model digest, available comparator, runtime behavior, image accuracy, memory fit or measured speed. Hardware gates remain open for power, microphone reliability, audio interruptions, speaker spoofing, health sync delay, sensor availability, background transport, player support and location processing. Device encryption, backup capacity, OneDrive redirection and the absence of private data from every historical copy need separate checks.

Real provider grants, tenant policies, supported protocol versions, notification behavior, safe conditional mutations, terms for non-API media use, release licenses, applicable distribution rules and future cloud, speaker, detector or robot component choices remain open. Treat time-sensitive documentation as a planning reference and recheck it at implementation. If a particular technology has no chosen implementation, its vendor, version, model card and license remain unverified.
