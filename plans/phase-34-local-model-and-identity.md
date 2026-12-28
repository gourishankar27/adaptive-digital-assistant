# Phase 34 — Local model performance and a consistent identity

**Planned · 28 December 2026.** [Roadmap](ROADMAP.md) · [Evidence](roadmap-evidence.md) · [Next phase](phase-35-adaptive-goals.md)

## Experience and scope

ADA uses she/her, identifies herself as an AI assistant when relevant, and speaks in a consistent warm, direct style across clients. The owner may choose a different delivery style. Bella is the preferred Kokoro voice where the installed, approved pack supports it. Existing user selections survive upgrades. A missing voice offers a labeled local alternative or text. Never suggest a human is speaking.

The laptop should handle ordinary chat after background work without avoidable reloads. The phone can distinguish connecting, generating and an unavailable server. Propose a model state indicator only if the server can substantiate it. A local operator may release an idle model to recover memory. A phone control for a shared model is deferred until a server-enforced operator permission and an API exist.

## Inputs and dependencies

Phase 33 A gives the stable long-run baseline. Synthetic benchmarking can start earlier and needs no physical wake acceptance. Check the installed local inventory and exact artifact digests at evaluation time. Record the Ollama version, package, quantization, vision components, supported capabilities, context and resource placement. The public example [configuration](../.env.example#L9) specifies `qwen3.8:27b`. Use the [Ollama comparator listing](https://ollama.com/library/qwen3.8:27b) and [model card](https://huggingface.co/Qwen/Qwen3.8-27B) to identify the official build. A historical evaluation of a particular 27B build cannot stand in for whichever tag happens to be installed.

Treat Qwen 4 via Ollama as the preferred candidate. The [official package](https://ollama.com/library/qwen4:latest) advertises image input and tools. The [model card](https://huggingface.co/Qwen/Qwen4-35B-A3B) and the installed package need separate identities. A disk size near 37 GB says little about resident GPU memory. Inspect [model details](https://docs.ollama.com/api-reference/show-model-details) and test the actual [vision input](https://docs.ollama.com/capabilities/vision) before adding a vision model. Never pull weights or change a default as a side effect of a check.

## A. Establish a comparable benchmark

1. Use the same host, power profile, network, ambient load and pinned synthetic inputs for every available candidate. Include the previously evaluated 27B build if present and reproducibly identifiable. Record missing candidates as unavailable. Keep the current verified setup usable if comparison is incomplete. Never silently fall back to a slower model.
2. Start from the repository defaults in [config.py](../src/ada/config.py#L14) of 8,192 context tokens, 512 chat output tokens, a 6,000-byte prompt budget, one generation slot and a 180-second outer timeout. Bytes and tokens differ. Fix temperature, thinking policy, context, output limits **per task**, tools, text and sampling settings across candidates. A larger-context experiment is a separate row for each candidate. Count truncation, structured-output failures and timeouts.
3. Run the current quality, retrieval, document, extraction and agent tests and calibrate a blinded rubric before seeing timings. Use [all 28 synthetic Calendar cases](../evaluations/calendar-tools-v1.json) twice through the [existing evaluator](../scripts/evaluate_calendar_tools.py). This measures first tool choice and arguments. Evaluate final answer grounding, follow-up behavior and injection with separate synthetic tool responses. No live account needed.
4. Add 30 hostile-content cases spanning uploads, lookups, nested tool responses and action previews. Test 20 synthetic images including unreadable text, ambiguity and embedded instructions. Use small image and text contexts. Record image correctness and abstentions separately so a vision failure disables that feature only.
5. For each available candidate interleave runs in three conditions, first chat alone, then ordinary development tools open, then with measured speech load when available. Per condition include at least five cold loads and 50 representative warm turns across short and full prompts, a chat → extraction → chat cycle, a cancelled turn and a one-hour mixed soak. Until Phase 37, mark speech coexistence untested. A reservation on paper is insufficient.
6. Record p50 and p95 for queue, model load, prompt processing, first visible text, first complete sentence, completion and cancellation. Include output tokens/s, peak total dedicated VRAM, shared GPU memory, available physical RAM, commit, paging, thermal throttling and error counts. Report cold, warm and sustained runs separately with sample counts, input length and the exact test environment. Never log prompts or raw responses from personal sessions.

### Resource envelope and selection

These are proposed budgets for a 16 GiB GPU and 32 GiB system. They are test criteria, not estimates of actual model residency.

| Resource | Working allowance | What would fail the gate |
|---|---|---|
| GPU | 2 GiB display and headroom, 12 GiB language model including context and runtime, up to 2 GiB speech | Sustained spill, out-of-memory, lost headroom or paging on the tested mix. Try CPU recognition first if needed. |
| System RAM | 10 GiB Windows and working apps, 3 GiB API, database and host services, 12 GiB model CPU share, 3 GiB speech and helpers, 4 GiB available | Less than 4 GiB available in the steady test, memory pressure or persistent paging. Count shared allocations once. |
| Small models | Phone wake local. Laptop synthesis, optional voice check and sound features on CPU. Run vision or batch jobs separately. | Simultaneous residency crowds out active chat. Defer batch work, release unused models or measure a smaller approved candidate. |
| Warm interaction | Typical first text ≤1.5 s, p95 ≤3 s. Target ≥20 generated tokens/s on longer outputs. Cold-start time is reported separately. | Repeated failure on normal prompts or severe degradation during the soak. Measure prompt processing before blaming generation. |
| Later full voice turn | From actual end of speech to first audio, p50 ≤3 s and p95 ≤5 s. Target Stop-to-silence ≤0.5 s. | Lost speech, clipped pauses or unsafe early playback disqualifies the fast path regardless of speed. |

A provisional three-second voice breakdown allocates 0.8 s endpoint detection, 0.4 s final recognition and transport, 1.4 s model queue through the first sentence, and 0.4 s synthesis, return and buffering. Measure actual end-to-end distributions. The archived endpoint near 1.8 s can consume most of the budget. Test adaptive endpointing and overlap recognition with speech. Preserve a slower long-story mode for natural pauses.

**Decision rule.** Require zero unauthorized calls, cross-owner leaks, invented citations or false claims of completed actions. Keep the existing quality floors, both 28/28 tool-selection runs for enabling Calendar, valid structured results on required fixtures and no material regression in blind grading. Choose the lowest warm p95 among candidates that meet the same quality, reliability and resource criteria. Prefer the requested model on a practical tie. A sole candidate can qualify on absolute gates with the comparison labeled incomplete. If all fail, keep the last working configuration, report the constraint and test a smaller approved profile separately. No speed exemption for a fallback and no engine rewrite on a third-party benchmark.

## B. Align residency and release behavior

[Ordinary chat](../src/ada/providers.py#L69) and [streaming](../src/ada/stream_provider.py#L49) request five minutes. [Extraction](../src/ada/extraction.py#L60) and [consolidation](../src/ada/consolidation_provider.py#L47) request zero. [Agent calls](../src/ada/agent_provider.py#L67) have an override, which the [Calendar CLI](../src/ada/cli_google.py#L106) already uses. [Reflection](../src/ada/reflection_provider.py#L117) has its own fixed options. See Ollama's [keep-alive semantics](https://docs.ollama.com/faq), [chat metrics](https://docs.ollama.com/api/chat) and [context guidance](https://docs.ollama.com/context-length).

- Define one validated residency policy for the same language model and one context setting where compatible. Keep smaller per-task output limits, schema validation, prompt byte ceilings, deadlines and cancellation. Preserve digest restrictions and disabled reflection paths. Treat [embeddings](../src/ada/embeddings.py) as a distinct model. Track actual reloads to determine whether option differences cause latency.
- Foreground generation wins over background work. Release only after the last lease finishes, respect queued users and expose busy or unsupported status accurately. An unavailable release function leaves normal expiry. Any new route needs role checks, capability negotiation and an exported contract. The first useful delivery needs only settings, a benchmark report and accurate connection feedback.
- No network inference or model unloading inside an open database transaction. Synthetic reports contain aggregates, public fixture IDs, versions and checksums. Disable remote inference, unexpected downloads and data-bearing diagnostics during local tests.

## C. Apply identity without changing permissions

Use [personality.py](../src/ada/personality.py#L3), [service.py](../src/ada/service.py#L463), [expression.py](../src/ada/expression.py), [voice_style.py](../src/ada/voice_style.py) and the [existing speech selector](../docs/PRIVATE-VOICE-CONVERSATIONS.md). Introduce a new opt-in prompt version following the latest supported variant. Audit [agent prompt eligibility](../src/ada/agent_provider.py#L14) as well as expression, learning and document consumers. Keep the retrieval and document eligibility lists, prompt budget, quality contract, old v3/v4/v5 snapshots, upgrade audit and failed-request retry snapshots explicit. Test prompt construction for every supported version. Never rewrite past turns to use new pronouns.

The API advertises only supported versions. Proposed configuration changes and version metadata should reuse the current capability and upgrade paths. No table required unless implementation review finds a schema restriction. Update Android identity, offline cue and status copy consistently. Keep the admin UI restricted to operations. The later desktop client reuses the server identity. A personality, request for a role-play, voice pack or model name cannot grant access or make an action true.

## Acceptance, failure and rollback

- Extend `test_stream_provider.py`, `test_agent_provider.py`, `test_consolidation_provider.py`, `test_reflection_provider.py`, `test_quality_phase23.py`, `test_extraction_evaluation.py`, `test_expression.py` and `test_google_calendar.py`. Assert request options, prompt snapshots, explicit upgrades, duplicate replay, cancellation, malformed JSON rejection, busy release and no model network work in a transaction. Test both supported and unsupported vision.
- On the target laptop, reproduce the timed report and examine memory during ten closely spaced chat and background job cycles within the configured warm window. Verify deliberate unload, expiry, reload and recovery after a provider crash. No unexpected reload with matching profiles. On the phone, use a new and a legacy conversation, preview Bella if present, disconnect a headset and check ten identity and capability prompts. No auto-play of private hands-free content.
- Record separate exits for model certification, identity and later combined voice performance. Identity can ship on a working local model even if new weights miss the latency goal. Revert the active configuration on failure. Preserve new-version replay and the owner's selected voice. Leave incomplete device or model tests open.

## Run contract for A

The installed-only comparison is a local command, with no new table, web route or permission. Use an isolated loopback validation service with cloud disabled and only digest-verified copies. Pin the calendar corpus and run the existing scorer. The CLI discards raw replies and writes only public identifiers, measurements and fixed errors. A capacity stop takes precedence over a soak. A safety stop, unavailable measurements, incomplete human grading or an incomplete condition leaves certification open. Test the isolation boundary, resource cutoff, unsupported vision, refusal scoring, cancellation and summary counts in `tests/test_local_comparison.py`. Freeze the synthetic rubric in [the test protocol](../docs/LOCAL-COMPARISON.md) before timing.

## Run contract for B

`ADA_OLLAMA_KEEP_ALIVE` is one of 0, 1m, 5m (default), 10m, 15m or 30m. Use `ADA_CONTEXT_TOKENS` on each chat and the same setting with a floor of 8192 on structured tasks whose prior output and schema budgets assume at least that many tokens. The agent’s independent 8192-byte context ceiling still applies. Embeddings remain separate. Use an opt-in `ADA_OLLAMA_RELEASE_ON_SHUTDOWN` for an exclusive local instance, only after background workers stop. Return disabled, unsupported, busy, idle, unavailable or released internally. No new public route, table, secret, prompt or phone control. Reuse the existing server offline, connecting and generating states. Verify with provider tests and `tests/test_residency.py`.

## Run contract for C

`GET /v1/capabilities` gains optional `identity_prompt_version` equal to `ada-baseline-v6`. A signed-in owner chooses `POST /v1/conversations/{conversation_id}/identity-upgrade` from v1–v5. Return the existing prompt upgrade result (id, prompt_version, revision), 401 without authentication, 404 outside ownership, 409 for conversation_busy or unsupported_prompt_upgrade, 422 for malformed UUIDs. A repeated v6 call returns the current version without a second audit record. Reuse conversations and the PromptChange audit, no migration. Existing defaults, earlier versions, scope and evidence stay unchanged. Test frozen hashes, failed retry, repeated upgrade, access boundaries and quality eligibility in the expression and Phase 23 suites. Android tests exercise negotiation and approved-pack selection.
