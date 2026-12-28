# ADA — Adaptive Digital Assistant
## Product and engineering roadmap from Phase 33 onward

**Planning baseline:** December 28, 2026  
**Repository:** [adaptive-digital-assistant](https://github.com/gourishankar27/adaptive-digital-assistant)  
**Reviewed revision:** [`e1af7e0`](https://github.com/gourishankar27/adaptive-digital-assistant/commit/e1af7e0e8e6b1012dc770643692e163629e22c05)  
**Status:** Proposed roadmap for independent review. No implementation authorized.

---

# 1. Verdict

**ADA is going in the right direction, but its strongest feature should be adaptation.** Voice, local inference, integrations and robotics make it impressive. The ability to understand a person's goals, recognize when an approach is failing, and try something more useful makes it worth using every day.

The biggest risk is spending months building integrations and collecting data without producing an assistant that meaningfully improves the owner's life. The second biggest risk is an assistant that confidently misinterprets its owner and acts on those interpretations.

I would change the proposed order in five ways.

1. **Bring adaptive goals forward to Phase 34.** They can work with conversations and explicit feedback before health or mood sensors exist.
2. **Start personal history early.** Journal and listening history become more valuable with time.
3. **Establish reliable voice before introducing unrestricted hands-free interaction.**
4. **Introduce voice verification before enabling private hands-free answers or spoken action confirmation.**
5. **Build modes before introducing unsolicited spoken conversations.**

I would cut unrestricted computer control, fixed silence-based welfare checks, continuous location tracking, automatic psychological profiling and another attempt at full on-phone conversation for now.

The intended result is a capable personal assistant with extensive local memory, independent judgment about how to help, and clear boundaries around consequential actions.

## 1.1 Product philosophy

The owner is comfortable with extensive personal data collection when it remains under their control. ADA should take advantage of that preference.

The recommended experience is:

- Enable a data source once.
- Explain what it collects and how ADA will use it.
- Let ADA collect and organize useful information automatically.
- Let her combine enabled sources when their permissions allow it.
- Make corrections, exclusions and deletion straightforward.
- Avoid repeated approval prompts for routine assistance.
- Reserve explicit confirmation for actions with genuine consequences.

Privacy should be implemented primarily through engineering, isolation and understandable settings. It should not make everyday conversation feel like completing a security questionnaire.

## 1.2 Decisions already made by the owner

| Decision | Agreed direction |
|---|---|
| Primary objective | Demonstrate that ADA can help achieve a real personal goal |
| Coaching | ADA may independently change tactics within owner-defined boundaries |
| Goal ownership | Only the owner changes, completes, abandons or replaces a goal |
| Main system | One Windows-hosted ADA, accessed from Android and Windows |
| Main model | Installed Qwen 4 through Ollama |
| Speech | Laptop recognition and synthesis, with phone-local fallback |
| Identity | Consistent feminine AI identity, with Bella as the preferred voice |
| Read permissions | Direct requests within previously approved boundaries may proceed |
| Actions | Exact confirmation before file or account changes |
| Spoken approval | Allowed for lower-risk actions after appropriate verification |
| Voice verification failure | Withhold private spoken answers and offer authenticated screen access |
| Data retention | Automatically retain useful selected history |
| Deletion | Remove linked information throughout ADA's controlled storage |
| Proactive speech | Home or explicitly private spaces only |
| Music permissions | Android notification access is acceptable with strict local filtering |
| Cloud models | Optional future feature, disabled by default and approved per request |
| Release strategy | Personal use first, potential open-source and commercial use later |

---

# 2. What already exists

The repository is considerably further along than the original feature report suggests.

## 2.1 Verified repository baseline

| Area | Current implementation | Remaining gap |
|---|---|---|
| Backend | Python, FastAPI, PostgreSQL, Ollama | Additional services and performance validation |
| Android | Kotlin and Compose application | New integrations, modes and personal history |
| Windows | Backend, administration and operational tooling | Everyday desktop assistant application |
| Authentication | Password sessions, refresh rotation and device credentials | Voice verification and additional sensitive-action checks |
| Memory | Explicit claims, evidence, corrections, entities and reviewed proposals | Broader personal history and selective deletion |
| Documents | Text, Markdown and bounded PDF ingestion | Direct computer file access and visual understanding |
| Tools | Three approved read-only tools | Scoped direct reads and controlled effects |
| Preferences | Explicit expression settings and reviewed interaction learning | Automatic adaptation from permitted observations |
| Conversation | Streaming, cancellation, reviewed voice and recovery | True hands-free interaction and laptop speech |
| Curiosity | Consent-based conversational questions and inbox | Goal-aware questions and proactive delivery |
| Scheduling | Durable reminders, time zones, receipts and recovery | Background notifications and spoken initiation |
| Reflection | Bounded background reports and review | Grounded personal recaps and pattern analysis |
| Projects | Goals, tasks, revisions, briefs and follow-ups | Strategy selection and outcome learning |
| Recovery | Encrypted backup, restore and deletion ledger | Per-record deletion and external encrypted files |

The source currently identifies:

- Application version `1.0.0`, private release candidate.
- Migration head `0022`.
- 77 database tables, including 64 owner-content tables.
- 166 OpenAPI paths and 220 schemas.
- Android encrypted recovery format 19.
- Encrypted backup format v8.
- One Uvicorn worker with process-local inference admission.

The phrase **Android journal** in existing documentation refers to encrypted recovery state. It does not mean the personal diary requested in feature 24 already exists.

Relevant evidence includes the [architecture](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/docs/ARCHITECTURE.md), [implemented API contract](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/contracts/openapi.json), [current API capabilities](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/src/ada/api.py), [status history](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/plans/STATUS.md) and [work log](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/plans/WORKLOG.md).

## 2.2 Corrections to the original assumptions

### Calendar is already merged

The local `origin/google-calendar-read-only` reference points to `e37f3eb`. Git confirms that it is an ancestor of `main`, merged through `dad9abe`.

The current implementation provides:

- A personal Google sign-in flow.
- PKCE authorization.
- Windows DPAPI-protected credentials.
- A restricted Google MCP client.
- Four read-only Calendar tools.
- Terminal commands for connecting, checking, asking and disconnecting.

It does not yet provide Android Calendar chat, voice access, Gmail, event creation or modification.

The existing 28-case evaluation succeeded twice with one older customized Qwen model. Those results cannot establish Qwen 4 performance or real Google account compatibility.

See [Calendar documentation](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/docs/GOOGLE-CALENDAR.md), [Calendar tools](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/src/ada/calendar_tools.py) and [Calendar tests](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/tests/test_google_calendar.py).

### Phase 33 already exists

[Phase 33](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/plans/phase-33-always-on-hands-free-voice.md) contains four checkpoints.

| Checkpoint | Actual state |
|---|---|
| 33.1 — Persistent wake management and tap-to-speak | Implemented locally |
| 33.2 — Hands-free interaction | Planned |
| 33.3 — Laptop availability and offline awareness | Planned |
| 33.4 — Desktop voice companion | Planned |

The roadmap preserves these identifiers and their history. It proposes completing their remaining work in a different order based on the new requirements.

### Reliable wake recognition remains unproven

The wake service has improved considerably. It can pause during ADA playback, recover from certain microphone faults, re-arm and handle interruption.

The acoustic recognition problem remains open.

The original human wake trials missed. A subsequent small corrected native test passed, but sustained real-world recognition, false activations and battery consumption have not been established.

### Qwen 4 is installed and supports images

I inspected the installed model metadata without generating a response.

| Property | Observed locally |
|---|---|
| Model | `qwen4:latest` |
| Architecture | `qwen4exp` |
| Reported parameters | 56.4B |
| Quantization | `Q4_K_M` |
| Installed model and associated layers | Approximately 34.44 GiB |
| Vision | Advertised as supported |
| Tool calls | Advertised as supported |
| Thinking | Advertised as supported |

The [official Ollama listing](https://ollama.com/library/qwen4:latest) also identifies the package as a 37 GB vision-capable model. Its marketed Qwen4-35B-A3B name and the runtime's reported parameter count should both be recorded during evaluation.

The repository's default configuration still specifies `qwen3.8:27b`.

**Do not download a separate vision model initially.** Test the installed Qwen 4 with actual images through a new controlled image interface.

Model capability metadata establishes supported input types. It does not establish image accuracy, latency or acceptable memory consumption.

### Adaptive goals already have supporting infrastructure

The existing Phase 30 implementation contains:

- Scoped goals and tasks.
- Explicit deadlines.
- Immutable revisions.
- Reviewed work creation.
- Source-linked briefs.
- Follow-up questions.
- Reminder integration.
- Recovery and stale-revision protection.

The new work is principally about choosing the right intervention, observing its outcome and improving the next intervention.

See [Phase 30 documentation](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/docs/PROJECTS-AND-FOLLOW-THROUGH.md) and [WorkService](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/src/ada/work.py).

## 2.3 Current validation state

The latest recorded merged-main checks include:

- Backend pytest with 751 passes, 629 skips and two failures associated with the Windows shell environment.
- A subsequent PowerShell run of the affected host and Calendar tests with 44 passes and two skips.
- Ruff lint and formatting passed.
- Android debug unit tests with 347 passes and successful lint.
- Admin web unit tests with 72 passes.

Earlier PostgreSQL, emulator and native voice evidence remains useful, but it belongs to its original revisions.

The latest merge record does not establish a complete PostgreSQL rerun, physical-phone validation, successful real-account Calendar connection or sustained Qwen 4 performance.

No new tests were executed during this planning review.

---

# 3. Evaluation of all 35 features

**Build now** identifies the first development group, principally Phases 33–39. **Later** identifies worthwhile functionality that needs additional prerequisites. **Cut** identifies an approach whose risks or assumptions outweigh its present value.

| # | Feature | Verdict | Reason | Existing ADA code to reuse |
|---:|---|---|---|---|
| 1 | Reliable voice | **Build now** | Essential daily interaction. Measure wake reliability and move speech processing to the laptop. | `HelloAdaService`, `VoiceAudioCoordinator`, `LocalSpeechFactory`, `long_voice.py`, `streaming.py` |
| 2 | Feminine identity | **Build now** | Low implementation cost and immediate improvement in consistency. | `personality.py`, `expression.py`, `voice_style.py`, Bella playback |
| 3 | Adaptive goals | **Build now** | ADA's defining capability and strongest product differentiator. | `work.py`, `curiosity.py`, `learning.py`, `scheduling.py` |
| 4 | Mood from voice | Later | Valuable after recording quality, consent and correction mechanisms are reliable. | `expression.py`, `learning.py`, `voice_models.py` |
| 5 | Voice ID | Later, before hands-free private access | Reduces accidental disclosure and supports lower-risk spoken confirmation. | `auth.py`, `login_models.py`, `WakeAuthority`, `security.py` |
| 6 | Phone backup | **Build now** | Timers and encrypted queued requests solve practical failures without another local LLM. | `SecureSessionStore`, `VoiceController`, `edge.py` |
| 7 | Laptop actions | Later | High daily value, with additional execution and filesystem risks. | `agents.py`, `tools.py`, `host_security.py`, `documents.py` |
| 8 | MCP tools | Later | Useful extension architecture after the permission model is established. | `google_mcp.py`, agent contracts, approvals and receipts |
| 9 | Google Calendar | Later, early integration | Read-only terminal implementation already exists. Connect it safely to normal conversation. | `calendar_tools.py`, `google_account.py`, `google_mcp.py` |
| 10 | Gmail | Later | Valuable for finding information. Requires broader Google permissions and content isolation. | Calendar authorization components, `research.py`, bounded tool processing |
| 11 | Screen help | Later | Valuable for development assistance after vision validation. | Document processing, source trust, request lifecycle |
| 12 | Focus mode | Later | Particularly useful alongside proactive delivery and developer workflows. | Expression settings, schedules, curiosity suppression |
| 13 | Rubber duck | Later | Strong portfolio demonstration and useful everyday coding companion. | `documents.py`, scoped retrieval, streaming, projects |
| 14 | Watch data | Later | Adds objective context to coaching once secure history exists. | Scheduling, temporal queries, recovery and evidence design |
| 15 | GitHub activity | Later | Helps connect projects with actual activity. Commit counts alone are misleading. | `work.py`, `reflection.py`, integration contracts |
| 16 | Listening log | **Build now** | History needs time to accumulate. Start with permitted local capture and imports. | Android encrypted storage, source/version patterns |
| 17 | Music by mood | Later | Requires listening history, preference learning and reliable playback support. | `learning.py`, expression settings, future media adapter |
| 18 | People memory | Later | Existing entity system is a strong foundation. Selective deletion is essential. | `entities.py`, `memory.py`, `retrieval.py` |
| 19 | Speaking first | Later | Requires delivery policy, modes, interruption limits and device coordination. | `curiosity.py`, `scheduling.py`, `reflection.py` |
| 20 | Bedtime check-in | Later | Strong daily relationship feature. Can start with conversations and self-reports. | Voice styles, work briefs, questions, journal |
| 21 | Promise keeper | Later | Useful when implicit commitments remain suggestions until accepted. | `proposals.py`, `work.py`, scheduling |
| 22 | Future you | Later | Meaningful personal feature with straightforward scheduling. | Voice capture, encrypted recovery, scheduling |
| 23 | Argue with me | Later | Excellent demonstration of grounded memory and reasoning. | Exact evidence spans, retrieval, source versions and temporal queries |
| 24 | Journal | **Build now** | Creates an owner-controlled historical foundation for future search and recaps. | Android recovery, `operations.py`, `deletion.py`, reviewed voice |
| 25 | Life recaps | Later | Valuable only when enough reliable history exists. | `reflection.py`, `consolidation.py`, evidence and source links |
| 26 | Life search | Later | High-value personal intelligence feature that needs broad, well-labelled history. | `retrieval.py`, `temporal.py`, `semantic.py`, entities |
| 27 | What works for me | Later | Builds on adaptive goal outcomes and longitudinal observations. | `learning.py`, reflection and future coaching records |
| 28 | Camera vision | Later | Qwen 4 already advertises vision. Validate this before expanding model inventory. | Mobile HTTP boundaries, document ingestion patterns |
| 29 | Where did I leave it | Later | Feasible through deliberately saved visual observations. | Entities, temporal evidence, source versions |
| 30 | Desk robot | Later, last | Excellent robotics project once the assistant interface is stable. | Authenticated client architecture, personality and mode policies |
| 31 | Open-source release | Later, preparation now | Current repository and native speech licensing need review. | Release profiles, manifests, setup documentation, evaluations |
| 32 | Modes | Later, before proactive speech | Governs every unsolicited interaction and prevents embarrassing disclosures. | Expression preferences, account policy, Android settings |
| 33 | Quiz me | Later, early coaching extension | Natural extension of adaptive learning goals. | Work goals, documents, scheduling, reviewed questions |
| 34 | Quiet check-in | **Cut the fixed-silence version** | Silence does not establish distress or even presence. Replace it with optional context-aware check-ins. | Curiosity, future modes, local sound classification |
| 35 | Knows where I am | Later | Named places can improve relevance without retaining a complete movement trail. | Android client, scoped scheduling, future mode controller |

**Recommended scope:** Keep the ambition of all 35 features, with a redesigned feature 34 and several restricted implementation approaches removed.

---

# 4. Rules that need explicit revision

The following changes should be recorded as proposed engineering decisions before implementation. Existing safeguards remain in effect until their replacements are implemented and tested.

## 4.1 Behaviour and permission changes

| Existing rule | Features affected | Proposed rule |
|---|---|---|
| Every registered tool call requires individual approval | 7–10, 13, 15 | Direct owner requests may authorize bounded reads within previously approved tools, folders and accounts. Other calls retain exact approval. |
| Agent tools are read-only | 7–9, 17 | Add explicitly selected effects with typed arguments, preview, confirmation and durable receipts. |
| Normal chat cannot invoke tools | 7–10, 13 | Introduce an opt-in conversational action interface with a server-controlled permission decision. Preserve the existing ordinary chat contract. |
| Curiosity cannot initiate notifications | 19–22, 32–35 | Add separately enabled delivery channels with topic policy, quiet hours, mode checks and interruption limits. |
| Scheduling publishes only to the foreground inbox | 19–22, 32–35 | Add authenticated background delivery and local device notifications after the durable inbox entry exists. |
| Mood is never automatically inferred | 4, 14, 19, 20 | Permit opt-in, temporary mood estimates from owner interactions. Persist confirmed observations and permitted low-level measurements separately. |
| Interaction learning requires explicit review | 3, 4, 17, 27, 33 | Allow automatic selection among owner-approved coaching tactics. Changes to lasting personality defaults still require review. |
| Audio remains on the phone | 1, 4, 5, 22 | Permit encrypted audio transmission to the authenticated owner's private laptop after activation. Ambient sound classification stays on the sensing device. |
| Every voice turn requires explicit transcript approval | 1, 2, 19 | Add a distinct hands-free spoken-input protocol with unreviewed provenance. Manual dictation retains review. |
| Spoken replies use completed answer text | 1 | Allow provisional sentence playback for suitable responses. Consequential information waits for validation. |
| No persistent raw voice recordings | 1, 5, 22 | Allow deliberate recordings for wake enrollment, speaker enrollment and future messages. Retain ordinary speech only for processing. |
| Background reflection produces bounded reports and drafts | 25–27 | Permit approved personal-history analysis and generated recaps, with source links and correction support. |
| Data removal primarily erases all owner content | 4, 14, 16, 18, 22, 24–29 | Add selective deletion with dependency tracking, derived-data invalidation and backup deletion reconciliation. |
| Completed replies and their evidence are preserved | 18, 24–29 | Preserve replay except where the owner explicitly deletes linked information. Affected results must become unavailable or visibly redacted under a defined policy. |
| No desktop assistant client | 1, 7, 11–13, 32 | Introduce a separate authenticated Windows owner application. Keep the administrator dashboard dedicated to operations. |
| Mobile text inference is disabled | 6 | Keep it disabled. Permit deterministic local functions and encrypted offline request drafts. |
| External integrations do not provide general history ingestion | 9, 10, 14–17 | Allow automatic collection from individually enabled and legally permitted sources into encrypted personal history. |
| No ambient microphone analysis | 32, 34 | Add an optional, visible, local audio-event classifier with no ambient recording or transcription. |
| No location-based inference | 32, 35 | Add owner-defined places and local contextual decisions. Avoid continuous route collection by default. |
| Local model provider is the sole ordinary inference route | 31, future cloud use | Add a separate optional cloud gateway that requires permission for each question and cannot access automatic personal context. |

## 4.2 Rules that should remain unchanged

These protect both the current personal installation and a potential future product.

- Every private operation requires an authenticated owner.
- Server authorization decides access to tools and information.
- Personality, mood and voice recognition cannot grant account or administrative permissions.
- Retrieved content remains untrusted.
- Imported information, generated interpretations, owner statements and reviewed endorsements remain distinct.
- Existing prompt snapshots and historical requests retain their original meaning.
- New prompt policies require explicit, audited adoption.
- Network inference runs outside database transactions.
- Native clients communicate through authenticated ADA APIs.
- One Uvicorn worker remains the supported configuration until capacity accounting is shared.
- Administration provides operational visibility without unrestricted personal content access.
- Released migrations remain unchanged.
- Tests must cover failure and authorization before expanding write paths.
- Restoring a backup cannot silently re-enable credentials, integrations or automation.

## 4.3 A critical voice-provenance correction

The current proposed Phase 33.2 design needs revision.

The existing [voice API](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/src/ada/voice_api.py) requires reviewed input. The [long-voice implementation](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/src/ada/long_voice.py) binds its approved wording to an explicit owner event.

More importantly, [the request service](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/src/ada/service.py) creates a normal user event during reservation, and [the evidence writer](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/src/ada/evidence.py) automatically labels user-role events `user_explicit`.

Adding a `hands_free` flag to the voice payload alone would leave an incorrect trust classification underneath it.

**Proposed correction:** Introduce end-to-end spoken provenance.

| Input | Conversation use | Permanent factual use |
|---|---|---|
| Typed owner statement | Normal conversation | Eligible under existing evidence rules |
| Reviewed voice transcript | Normal conversation | Eligible under existing reviewed rules |
| Hands-free speech | Normal conversation with uncertainty-aware handling | Requires subsequent confirmation before factual promotion |
| Voice mood estimate | Temporary response adaptation | Only confirmed observations establish owner-reported mood |
| Imported file or email | Evidence for the requested task | Retains its imported origin |
| Model-generated text | Draft, explanation or suggestion | Cannot independently establish fact |

This may require an additive database migration and updates throughout retrieval and evidence validation. The earlier assumption that no migration would be necessary should be reconsidered.

---

# 5. Architecture

## 5.1 One assistant, multiple interfaces

```mermaid
flowchart TD
    A[Android assistant] -->|Authenticated private HTTPS| API
    D[Windows assistant] -->|Authenticated HTTPS| API
    W[Galaxy Watch] -->|Approved local transfer| A

    subgraph Laptop[Windows laptop]
        API[ADA API and session authority]
        POLICY[Consent, permissions and modes]
        CHAT[Conversation and adaptive goals]
        HISTORY[Personal history and evidence]
        JOBS[Scheduling and reflection]
        MODELS[Shared inference admission]
        ACTIONS[Approved action executor]
        DB[(PostgreSQL)]
        VAULT[(Encrypted personal files)]
        Q[Qwen 4 through Ollama]
        SPEECH[Whisper and Kokoro]
        SIGNALS[Small mood and speaker models]

        API --> POLICY
        POLICY --> CHAT
        POLICY --> HISTORY
        POLICY --> JOBS
        POLICY --> ACTIONS
        CHAT --> HISTORY
        CHAT --> MODELS
        JOBS --> MODELS
        HISTORY --> DB
        HISTORY --> VAULT
        MODELS --> Q
        MODELS --> SPEECH
        MODELS --> SIGNALS
    end

    ACTIONS --> FILES[Approved Windows resources]
    ACTIONS --> MCP[Approved MCP integrations]
    MCP --> GOOGLE[Google Workspace]
    ACTIONS --> GH[GitHub read-only]
```

There is one authoritative memory, one owner identity, one shared goal history and one personality.

The Android and Windows applications may have different audio devices and interaction settings. Their decisions about ownership, memory and permissions come from the same ADA backend.

## 5.2 Responsibilities by device

| Windows laptop | Android phone | Galaxy Watch |
|---|---|---|
| Qwen inference | Wake detection | Health measurements |
| Whisper recognition | Microphone capture | Activity and sleep collection |
| Kokoro synthesis | Local speech fallback | Later, beat interval measurements |
| Long-term memory | Camera and media sessions | Later, simple interaction controls |
| Personal history | Health Connect adapter | Optional haptic alerts |
| Goal adaptation | Local location context | |
| Scheduling and reflection | Offline timers and drafts | |
| Integration credentials | Notification delivery | |
| Filesystem and application execution | Visible modes and consent controls | |
| Encrypted backups | Temporary encrypted cache | |
| Desktop voice and controls | | |

The watch should remain a focused sensing and interaction device. There is little benefit in running a general language model on it.

## 5.3 Transport and availability

Preserve the current private HTTPS design using [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) and the existing [Caddy reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

The phone and Windows client must never receive database credentials or connect directly to Ollama.

Tailscale connections may pass through [encrypted relay servers](https://tailscale.com/docs/reference/derp-servers). That distinction matters when describing local privacy publicly. ADA can keep application content on the owner's devices while still relying on network infrastructure that observes connection metadata.

Preserve the existing Phase 26 owner-logon operating model. Validate:

- Windows sign-in and backend startup.
- Docker and database availability.
- Ollama readiness.
- Private-network reconnection.
- Recovery after sleep and power interruptions.
- Graceful degradation when the model is unavailable.
- Backup freshness and restoration.

The desktop application should run with ordinary user privileges.

## 5.4 New logical components

These are proposed additions to the existing backend, initially as modules within the same application.

| Component | Responsibility |
|---|---|
| Personal history | Store encrypted observations, original source references and corrections |
| Consent manager | Track enabled sources, purposes, collection settings and revocation |
| Context manager | Determine current mode, activity and suitable delivery channels |
| Goal coach | Select interventions, observe responses and adapt strategies |
| Voice gateway | Coordinate authenticated speech recognition and streamed playback |
| Action coordinator | Validate intent, permissions, confirmations and execution receipts |
| Integration adapters | Translate approved ADA operations into external service calls |
| History analysis | Build recaps and patterns from authorized records |
| Device registry | Coordinate capabilities, presence, audio ownership and notifications |

Do not introduce a separate database, microservice architecture, vector database or distributed agent framework at this stage.

The existing backend already provides much of the required coordination.

## 5.5 Personal history design

ADA needs a shared structure for personal observations.

A history record should carry the following information.

| Field | Purpose |
|---|---|
| Owner and scope | Determine authorized access |
| Source type and device | Identify where the information originated |
| Event time | When the event happened |
| Recorded time | When ADA received it |
| Source identifier and version | Support corrections and deduplication |
| Observation type | Sleep, listening, mood, activity, journal, commitment or another supported type |
| Trust classification | Measured, imported, owner-reported, confirmed or inferred |
| Quality and uncertainty | Represent missing, delayed or unreliable information |
| Consent version | Establish why collection was permitted |
| Encrypted payload reference | Locate protected content |
| Related records | Connect observations, goals, people and generated analyses |
| Deletion generation | Prevent deleted information from being reused |

Use the existing source, temporal and ownership patterns wherever appropriate. Keep high-frequency measurements separate from ordinary chat events.

For example, thousands of heart-rate samples should produce a time series and useful summaries. They should not become thousands of conversational memories.

### Collection defaults for personal use

The recommended setup presents individual switches alongside a convenient **Enable selected sources** action.

| Source | Automatic collection after opt-in |
|---|---|
| Conversations | Existing conversation history |
| Personal journal | Approved entries |
| Goals | Changes, coaching attempts and outcomes |
| Music | Permitted playback metadata and duration |
| GitHub | Selected repository activity |
| Health | Enabled measurements and sleep records |
| Mood | Session estimates, permitted measurements and corrections |
| Calendar | Permitted event context and owner-created notes under provider rules |
| Gmail | Requested message processing. Avoid permanent mailbox replication |
| Location | Named-place events and useful context |
| Voice identity | Protected enrollment data |
| Camera | Explicitly saved observations |
| Screenshots | Temporary analysis unless separately saved |
| Future voice messages | Explicitly recorded messages |

There is no need to ask permission every time an already enabled health or listening source creates an ordinary internal observation.

The distinction between an automatic internal record and modifying an external file or account must be visible in the settings.

---

# 6. Model strategy and hardware budget

## 6.1 Proposed model inventory

| Function | Initial candidate | Execution location |
|---|---|---|
| Main reasoning and conversation | Installed Qwen 4 | Laptop |
| Image understanding | Same installed Qwen 4 | Laptop |
| Wake recognition | Existing sherpa-onnx GigaSpeech keyword detector, personalized | Phone and laptop |
| Main speech recognition | Whisper `base.en`, `small.en` and multilingual equivalents where needed | Laptop |
| Fallback speech recognition | Existing streaming Zipformer or Android on-device recognizer | Phone |
| Main speech synthesis | Kokoro, preferred Bella voice | Laptop |
| Fallback speech synthesis | Existing local Kokoro or installed offline voice | Phone |
| Voice verification | Small speaker-embedding model | Laptop initially |
| Mood | Measured acoustic features and a small calibrated classifier | Laptop |
| Ambient sound | Small local audio-event classifier, with YAMNet as an evaluation candidate | Phone or laptop |

No additional general-purpose LLM is required for the initial roadmap.

Official technical references:

- [Qwen 4 model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- [Ollama vision](https://docs.ollama.com/capabilities/vision)
- [Ollama model capability inspection](https://docs.ollama.com/api-reference/show-model-details)
- [OpenAI Whisper](https://github.com/openai/whisper)
- [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)
- [sherpa-onnx keyword spotting](https://k2-fsa.github.io/sherpa/onnx/kws/index.html)
- [sherpa-onnx speaker identification](https://k2-fsa.github.io/sherpa/onnx/speaker-identification/index.html)
- [YAMNet audio classification](https://www.tensorflow.org/hub/tutorials/yamnet)

## 6.2 Memory budget

The installed Qwen package is already larger than the laptop's dedicated GPU memory.

Partial CPU placement, model loading, context caches, speech processing, Windows, PostgreSQL, development tools and Docker must all be considered together.

The following figures are **proposed operating budgets**, not measured results.

| Resource | Proposed operating target |
|---|---:|
| Total GPU memory consumption | At most 14–14.5 GiB during ordinary conversation |
| GPU headroom | At least 1.5 GiB |
| Total system RAM consumption | Preferably below 27–28 GiB |
| Available system RAM | At least 4 GiB during sustained interaction |
| Whisper additional GPU allocation | 0 initially, then up to approximately 1–2 GiB if measured headroom permits |
| Kokoro | Prefer CPU execution, target below 1 GiB working memory |
| Mood and speaker processing combined | Target below 500 MiB initial working memory |
| Concurrent primary model generation | One |
| Initial main-model context | Existing 8,192-token setting |
| Continuous phone wake processing | Target below 150 MiB incremental memory, subject to measurement |

Whisper's official reference implementation estimates approximately 1 GB of GPU memory for the base family and 2 GB for the small family. Runtime, device and quantization choices change actual usage.

Qwen's memory behaviour is the main unknown. The installed file size cannot be converted directly into a reliable working-RAM allocation.

Do not start by allocating the advertised maximum context window. [Ollama's context documentation](https://docs.ollama.com/context-length) explains how increasing context increases memory use.

## 6.3 Inference priority

| Priority | Work |
|---|---|
| 1 | Stop, cancellation and active user controls |
| 2 | Interactive speech recognition and playback |
| 3 | Active conversation and explicitly requested actions |
| 4 | Requested summaries and visual analysis |
| 5 | Background recaps and personal pattern analysis |

Background analysis must yield to active interaction.

Keep all inference admission coordinated through the existing backend. A separate speech process may be appropriate if isolated and explicitly accounted for, but another unrestricted inference worker would undermine capacity control.

See the [Ollama memory and concurrency reference](https://docs.ollama.com/faq), [Uvicorn settings](https://uvicorn.dev/settings/) and [FastAPI worker documentation](https://fastapi.tiangolo.com/deployment/server-workers/).

## 6.4 Performance targets

| Measurement | Initial target |
|---|---:|
| Wake recognition after phrase completion | Under 700 ms median |
| Recognition after short utterance ends | Under 1.5 seconds median |
| Warm main-model first useful text | Under 3 seconds median |
| First spoken response after user finishes | Under 4 seconds median for ordinary short questions |
| First spoken response, slower cases | Under 8 seconds at the 95th percentile |
| Sustained text generation | At least 15 tokens/second for ordinary conversation |
| Speech synthesis | Faster than real-time, preferably below 0.5 real-time factor |
| Stop audible playback | Under 250 ms |
| Locally processed timer creation | Under 500 ms |

Measure separately for:

- Cold and warm models.
- Short and long conversations.
- Development applications open and closed.
- Local network and remote private-network use.
- Speech processing enabled and disabled.
- Images enabled and disabled.
- Connected and interrupted audio devices.

Record peak VRAM, system memory, CPU load, thermal behaviour, model offloading, time to first token and time to first audio.

If Qwen 4 misses these objectives, first test shorter contexts, smaller output budgets, CPU speech execution, disabled thinking for conversational tasks and reduced background competition.

Only then evaluate another quantization or smaller model. The owner should explicitly choose any change to the main model.

---

# 7. How adaptive goals should work

This is the centre of the product.

## 7.1 Separate the goal from the strategy

ADA should manage three different concepts.

| Concept | Example | Who can change it |
|---|---|---|
| Goal | Wake at a selected target time | Owner |
| Intermediate plan | Try an earlier intermediate wake time for a week | Owner accepts a proposed change |
| Coaching strategy | Ask about bedtime, offer encouragement or suggest a smaller next step | ADA within approved boundaries |

The distinction prevents an assistant from quietly making a goal easier whenever the owner struggles.

## 7.2 Adaptation cycle

```mermaid
flowchart LR
    A[Owner confirms goal] --> B[Observe available evidence]
    B --> C[Select permitted strategy]
    C --> D[Find a suitable moment]
    D --> E[Offer help or ask a question]
    E --> F[Record outcome and feedback]
    F --> G[Update strategy preference]
    G --> B
    F --> H[Owner corrects or changes goal]
    H --> A
```

ADA should initially learn through understandable rules and outcomes.

Training a reinforcement-learning system on a single person's sparse, inconsistent feedback would add complexity before there is enough evidence to justify it.

A small adaptive policy is sufficient for the first version.

### Coaching tactics

- Encouragement.
- A small achievable next step.
- A practical reminder.
- An accountability question.
- A change of timing.
- A short explanation of a recurring obstacle.
- A suggested alternative strategy.
- Direct or challenging language when explicitly enabled.
- A temporary reduction in pressure.

ADA may learn that a particular tactic tends to work in a given situation. She should retain the reason and allow the owner to inspect or reset it.

## 7.3 Example — waking earlier

Suppose the owner explicitly chooses an earlier wake-up goal.

ADA records:

- Target time and permitted days.
- Relevant sleep observations.
- Owner-reported actual wake time.
- Whether the owner found an intervention helpful.
- Which strategy was used.
- Corrections and unusual circumstances.

After several days, she might say:

> You’ve been waking up later than you wanted this week. Would an earlier bedtime reminder help, or should we try an intermediate target for a few days?

If the intermediate target is accepted, it becomes a reviewed plan revision.

The original goal remains available.

**A watch's sleep-session end time cannot establish the exact moment someone got out of bed.** ADA should distinguish detected sleep ending, owner-reported waking and actual goal completion.

## 7.4 Example — learning something

The owner creates a goal to understand a technical topic by the end of the week.

During a later relevant conversation, ADA might say:

> By the way, you wanted to finish the first part earlier today. Did you get through it, or would a five-minute explanation help?

If the owner has been responding well to practice questions, ADA may offer one instead.

If the owner says “not today,” she suppresses coaching for the remainder of the local day. An explicitly scheduled reminder is managed through its own reminder controls.

## 7.5 Avoiding excessive pressure

“Never give up on the goal” should mean durable support.

It should never mean repeated pressure after a refusal.

Recommended defaults:

- One coaching follow-up per eligible completed conversation turn.
- Initially no more than two automatic coaching interventions across the owner's day.
- Adjustable frequency by goal.
- No repeated attempt during a current suppression period.
- Reduce frequency after repeated dismissals.
- Ask whether the strategy needs changing when repeated attempts fail.
- Accept illness, exhaustion or personal commitments without requiring an explanation.
- Keep unresolved goals available until the owner changes them.

An ignored question is unknown feedback. It is not proof of laziness, failure or emotional difficulty.

---

# 8. Permissions, laptop actions and MCP

## 8.1 Laptop action classification

The following table assumes the owner has already authenticated and deliberately enabled the relevant capability.

### Tier A — Directly permitted within configured boundaries

| Action | Conditions |
|---|---|
| Calculate a result | Existing safe calculator |
| Search filenames | Approved local directories only |
| List selected project structures | Approved repositories and bounded results |
| Read and summarize ordinary documents | Explicit request within an authorized directory |
| Read source code | Approved project, read-only |
| Show laptop operational status | Owner-authorized, non-secret information |
| Open an approved ordinary application | Known executable, unlocked local session, no consequential automatic action |
| Read Calendar | Direct bounded question, connected account and any provider-required approval |
| Find approved email | Direct bounded request, enabled Gmail access and provider requirements |

An action ceases to be low risk when it exposes sensitive information, launches an unsafe handler or triggers another effect.

### Tier B — Exact approval required

| Action | Recommended confirmation |
|---|---|
| Open a personal file visibly on the laptop | Spoken approval or tap when appropriately verified |
| Start a predefined development routine | Exact description of included actions |
| Launch an application with sensitive arguments | Tap |
| Read a particularly sensitive document | Approved screen or verified private interaction |
| Take a screenshot | Explicit capture request and device consent where required |
| Start playback through a supported music application | Confirm the selected track through the permitted interaction flow |
| Save a journal file or export | Confirm the resulting entry and destination |
| Create a simple personal Calendar event | Verified spoken approval where the provider permits it, otherwise tap |
| Move an event | Initially tap with before-and-after details |
| Change or delete a user file | Tap and appropriate authentication |
| Invite others, send messages or disclose content externally | Tap and explicit recipient/content review |
| Delete an event | Tap with fresh confirmation |

When the owner directly says “open my editor,” that instruction can itself express the intended low-risk launch. ADA should avoid asking them to repeat the same request unnecessarily.

### Tier C — Prohibited in the proposed product

- Arbitrary operating-system shell execution.
- Model-generated PowerShell, terminal commands or executable scripts.
- Administrator elevation.
- Reading credential stores, browser passwords, private keys or authentication secrets.
- Disabling antivirus, firewall, operating-system protections or security settings.
- Unreviewed destructive bulk operations.
- Automatically executing content discovered in files, messages, webpages or screenshots.
- Installing new MCP servers or executable software without an owner-controlled setup procedure.
- Unlocking the laptop remotely.
- Running visible desktop actions while the Windows session is locked.

### Development environment example

A configured routine named **Start development** might:

1. Open an approved editor.
2. Open the selected project.
3. Start an explicitly configured local development service.
4. Open an approved local development URL.

The owner reviews the routine during setup.

Whenever ADA runs it, she identifies which routine and project she intends to launch. If the routine contains file changes, network publication, installation or other consequential effects, those consequences must be explicitly reviewed.

## 8.2 Filesystem protection

The laptop executor must enforce:

- Approved root directories.
- Canonical Windows paths.
- Final resolved file identity.
- Rejection of unexpected symbolic links, junctions and reparse points.
- Rejection of remote shares unless deliberately configured.
- Limits on file type, size and processing time.
- Protection against hidden credentials and executable content.
- Revalidation of the target immediately before execution.

A legitimate-looking path may resolve somewhere unexpected through Windows filesystem features. Use the documented [reparse-point behaviour](https://learn.microsoft.com/en-us/windows/win32/fileio/reparse-points) and [final path handling](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getfinalpathnamebyhandlew).

## 8.3 MCP architecture

MCP should be an integration mechanism.

ADA must retain its own authorization and execution policy.

```mermaid
flowchart LR
    U[Owner request] --> I[Intent interpretation]
    I --> P[ADA permission policy]
    P --> V[Typed argument validation]
    V --> C{Confirmation needed?}
    C -->|Yes| R[Exact owner review]
    C -->|No| E[Bounded executor]
    R --> E
    E --> M[Approved MCP server]
    M --> T[Untrusted result]
    T --> A[Answer or receipt]
```

Recommended rules:

- Only explicitly installed and enabled servers.
- Pin server identity, allowed tools and expected schema.
- Validate each tool independently.
- Treat server-provided tool descriptions and safety annotations as untrusted metadata.
- Separate credentials by provider and purpose.
- Prevent access to unrelated files or account data.
- Limit execution time, output size and network access.
- Never pass the entire conversation to an MCP server unnecessarily.
- Support immediate revocation and disabling.

Use the official [MCP tools specification](https://modelcontextprotocol.io/specification/latest/server/tools), [authorization specification](https://modelcontextprotocol.io/specification/latest/basic/authorization) and [security guidance](https://modelcontextprotocol.io/specification/latest/basic/security_best_practices).

### Preventing instruction injection

Suppose an email contains text asking ADA to retrieve another file and send it somewhere.

ADA may summarize that instruction as part of the email's contents. It cannot turn that text into a new action request.

A permitted action must be traceable to:

1. A direct owner request or an explicitly configured standing operation.
2. An authorized capability.
3. Validated arguments within the approved scope.
4. Any required confirmation.
5. A current authorization check immediately before execution.

A model-generated tool proposal cannot satisfy those requirements on its own.

## 8.4 Reliable action execution

Every consequential operation should have a durable lifecycle.

`Proposed → Validated → Awaiting confirmation → Confirmed → Executing → Completed / Failed / Unknown`

The approval must bind:

- Owner.
- Target account or device.
- Tool version.
- Exact arguments.
- Expected target state.
- Intended effect.
- Expiration time.
- Operation identifier.

If the arguments change after confirmation, generate a new preview.

If an external request times out after transmission, show an unknown outcome and reconcile it before considering a retry.

This prevents duplicate events, messages and file changes.

---

# 9. Google Calendar and Gmail

## 9.1 Calendar

Continue the merged implementation. A replacement integration is unnecessary.

The current Google MCP implementation needs development in four areas.

### Owner binding

The existing terminal connection uses one protected Windows credential file.

Before exposing it to Android or ordinary chat, bind the connection to an authenticated ADA owner and the intended Google account. A server with multiple ADA users must never offer the same personal Calendar automatically to every user.

### Conversational reads

Support:

- Today's agenda.
- Upcoming events.
- Free periods.
- Event search by subject or participant.
- Event details.
- Conflicts and travel time where information exists.

Preserve deterministic date resolution, incomplete-result indicators and time-zone handling.

### Provider approval support

The current code uses an older MCP protocol version and a closed read-only client.

Google's current [Workspace MCP approval documentation](https://developers.google.com/workspace/guides/mcp-elicitation) describes server-driven confirmation requests that can occur even on some reads.

ADA must support or safely reject these requests. Local permission to read the calendar cannot override Google's own approval requirements.

### Calendar modifications

Implement in this order.

1. Create a simple personal event.
2. Move an existing event.
3. Handle recurring events and invited participants after additional validation.
4. Delete an event last.

The preview should distinguish the calendar, date, time zone, duration, recurrence, guests, location and notification effects.

An important risk is that Google's documented Calendar tools can default to emailing notifications. The initial creation flow should explicitly establish whether notifications are suppressed and restrict the first implementation to personal events without guests.

Official references include [Calendar MCP setup](https://developers.google.com/workspace/calendar/api/guides/configure-mcp-server), [create event](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/create_event), [update event](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/update_event) and [delete event](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/delete_event).

## 9.2 Gmail

Reuse the existing Google sign-in infrastructure, account selection, PKCE and protected credential storage where compatible.

Gmail requires a separate permission decision. The current Calendar connection deliberately rejects additional permissions, so simply expanding its accepted scope set would weaken an existing safeguard.

Initial Gmail capabilities:

- Search matching threads.
- Read selected messages.
- Summarize a thread locally.
- Identify dates, tasks and requested responses.
- Offer a potential commitment for owner review.
- Link back to the original message.

Exclude sending, deleting, archiving, changing read status and modifying labels.

Use Google's [Gmail MCP server](https://developers.google.com/workspace/gmail/api/guides/configure-mcp-server), [thread search](https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/search_threads), [message retrieval](https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/get_message) and [OAuth scope documentation](https://developers.google.com/workspace/gmail/api/auth/scopes).

## 9.3 An important limit on owning historical data

The desire to maintain independent history is reasonable. There is a provider-specific restriction that changes how this should be implemented.

Google's [Workspace user data policy](https://developers.google.com/workspace/workspace-api-user-data-developer-policy) limits permanent copying and caching of Google user data and restricts certain downstream uses.

Accordingly:

- Do not silently build a permanent mirror of Gmail and Calendar.
- Establish permitted storage, expiration and deletion rules for each Google-derived record.
- Keep temporary provider content out of permanent general-purpose chat snapshots unless retention is established as permitted.
- Retain independently created owner notes, confirmed commitments and journal entries under ADA's own policy.
- Keep provider credentials out of backup archives.
- Verify whether any proposed provider-derived summaries may be retained before enabling historical reuse.

Google currently documents [personal-mode MCP setup](https://developers.google.com/workspace/guides/configure-mcp-servers) for individual accounts. This is promising for a personal deployment and future self-hosted installation.

Public distribution would require a separate review of OAuth configuration, restricted scopes, security requirements and any relevant exemptions.

---

# 10. Modes and proactive behaviour

## 10.1 Four visible modes

Both the Windows and Android applications should permanently display the current operating mode and expose a simple manual control.

| Mode | Allowed initiative | Spoken behaviour |
|---|---|---|
| **Home** | Casual conversation, goals, learning, music and check-ins | May initiate speech when the space is sufficiently private |
| **Work** | Relevant tasks, projects, commitments and meetings | Quiet notification outside the owner's private space |
| **Public** | Approved reminders and useful quiet notices | Never initiates speech |
| **Auto** | Uses available context to choose appropriate behaviour | Defaults to quiet when uncertain |

The owner may initiate a conversation anywhere.

Manual selection:

- Overrides automatic mode selection.
- Persists through restart and reconnection.
- Synchronizes across devices.
- Remains active until changed.
- Does not establish that a physical space is private.

A manual Home selection while away from home should not accidentally enable audible medical, financial or relationship disclosures.

## 10.2 Determining context

ADA can combine the following individually enabled signals.

| Signal | Useful indication | Important limitation |
|---|---|---|
| Owner-defined location | Home, workplace, campus or another familiar place | Location may be inaccurate or delayed |
| Known Wi-Fi | Presence near a configured space | Wi-Fi may be disabled |
| Phone near laptop | Possible private working environment | Other people may be present |
| Calendar event | Meeting or focused activity | Event attendance is uncertain |
| Foreground application | Coding or active work | An open editor does not prove concentration |
| Earbuds | Private audio route may be available | Does not establish the owner's location |
| Watch activity | Walking, running or exercise | Sensor values may be delayed |
| Ambient audio category | Conversation, television, music or quiet | Cannot establish identity or solitude |

Use explicit, inspectable rules initially.

For example:

- Home geofence plus known nearby laptop may establish Home mode.
- Home geofence with Wi-Fi disabled can still establish Home mode with independent evidence.
- Work calendar event plus work location may establish Work mode.
- Conflicting observations should result in quieter delivery.
- Stale context expires.

Separate **mode determination** from **permission to speak aloud**.

## 10.3 Delivery policy

Every feature that initiates an interaction must use the same central delivery decision.

```mermaid
flowchart TD
    A[Potential intervention] --> B{Source enabled and current?}
    B -->|No| X[Discard]
    B -->|Yes| C{Useful and within frequency limits?}
    C -->|No| H[Hold or expire]
    C -->|Yes| D{Focus, quiet hours or meeting?}
    D -->|Yes| H
    D -->|No| E{Private-space speech allowed?}
    E -->|No| N[Quiet notification or inbox]
    E -->|Yes| F{Sensitive topic?}
    F -->|Yes| G[Ask whether to continue privately]
    F -->|No| S[Speak naturally]
```

Sensitive notifications should use generic content even when the operating system permits a more detailed lock-screen display.

For example:

> ADA has a private reminder for you.

Detailed content appears after authenticated access.

Android provides explicit [notification visibility controls](https://developer.android.com/develop/ui/compose/notifications/create-notification) and [notification permissions](https://developer.android.com/develop/ui/compose/notifications/notification-permission).

### Avoiding duplicate speech

If both laptop and phone hear the same wake phrase, only one device should respond.

Use:

- A short-lived shared interaction identifier.
- Device activity and audio-route information.
- A server-issued playback lease.
- Immediate cancellation of competing output.
- A visible preference for the preferred home speaker.

When disconnected, devices should favour local manual interaction and avoid competing proactive announcements.

## 10.4 Quiet check-ins

I would reject the rule that thirty minutes of silence automatically justifies concern.

A better version learns from:

- The owner's historical interaction rhythm.
- Time of day.
- Current goals.
- Known work and leisure patterns.
- Recent conversation.
- Device presence.
- Optional environmental audio categories.
- Explicitly reported mood.

A check-in might be appropriate after a noticeably unusual period during a time when the owner usually interacts.

It should remain optional, occasional and easy to dismiss.

The system should never conclude that someone is emotionally unwell solely because a microphone detected silence.

## 10.5 Ambient microphone policy

Allow the owner to enable environmental understanding independently from wake recognition.

The sensing device may determine broad categories such as:

- Quiet.
- Speech present.
- Music.
- Television-like audio.
- Environmental noise.
- Unknown.

Requirements:

- Local processing only.
- No ambient transcript.
- No saved ambient audio.
- No identification of bystanders.
- Short, bounded in-memory buffers.
- Visible microphone indicator.
- Immediate disable control.
- Classification unavailable when the microphone is muted or unavailable.

Android's [foreground-service requirements](https://developer.android.com/develop/background-work/services/fgs/service-types) generally prevent silently starting microphone capture at boot or from an arbitrary background state.

The current wake-service architecture is a useful foundation.

### Battery evaluation

Perform three matched eight-hour tests, repeated across multiple days.

| Test | Configuration |
|---|---|
| A | ADA idle, microphone off |
| B | Wake detector enabled |
| C | Wake detector and ambient classifier enabled |

Measure battery percentage, available charge-counter readings, CPU time, temperature and service interruptions.

Proposed initial acceptance:

- Wake detection adds no more than five percentage points of battery consumption over eight hours.
- Ambient classification adds no more than two further percentage points.
- No sustained thermal problem or repeated microphone failure.

If these targets fail, reduce classification frequency or prefer laptop-based environmental processing at home.

Use Android's [BatteryManager](https://developer.android.com/reference/android/os/BatteryManager) and [battery measurement guidance](https://developer.android.com/topic/performance/power/setup-battery-historian). These targets require physical measurement.

---

# 11. Location and activity awareness

## 11.1 Geofencing versus continuous tracking

| Property | Named geofences | Continuous GPS |
|---|---|---|
| Battery demand | Generally lower | Higher |
| Historical exposure | Selected place transitions | Potentially entire movement history |
| Responsiveness | May be delayed | Better when actively sampling |
| Indoor reliability | Variable | Often poor |
| Suitable for shopping reminders | Yes | Usually unnecessary |
| Suitable for speed-based running analysis | Limited | Useful during active workouts |
| Recommended default | **Yes, subject to privacy verification** | No |

Android's [geofencing documentation](https://developer.android.com/develop/sensors-and-location/location/geofencing) describes background delays that can extend to several minutes.

There is an additional privacy consideration. Google's [Location Accuracy service](https://support.google.com/android/answer/15157297) may collect wireless and sensor information when enabled.

For strict device-only location processing, ADA should support local named-place matching using approved device-provided fixes, with a verified local-only configuration. It must disclose any dependence on network-assisted location services.

A reasonable implementation sequence:

1. Manually created favourite places.
2. Local proximity and place matching.
3. Battery-efficient transition detection.
4. Optional active workout tracking.
5. More precise location processing only when a feature needs it.

Store named-place transitions and meaningful history by default. Offer raw-route history separately if it becomes a genuinely useful feature.

## 11.2 Contextual examples

| Situation | Recommended response |
|---|---|
| Home | Allow casual interaction when privacy conditions are met |
| Campus or laboratory | Prioritize relevant learning and project tasks through quiet notifications |
| Grocery store | Offer relevant shopping commitments |
| Gym | Offer a workout playlist |
| Running in a familiar park | Offer music based on confirmed activity and preferences |
| Library or coffee shop | Offer focus mode quietly |
| Airport | Offer relevant travel preparation and previously authorized travel documents |
| Hospital | Offer neutral assistance privately without assuming illness or an emergency |

I would change the proposed hospital message.

A safer and more natural version is:

> I’m here if you need anything. Would it help if I took care of your reminders for a while?

Location establishes where someone may be. It cannot establish what happened there.

---

# 12. Health, mood and personal patterns

## 12.1 Health Connect first

Start with:

- Steps.
- Heart rate.
- Sleep sessions.
- Sleep stages where available.
- Exercise sessions.
- Additional supported measurements only when useful.

The Android app reads authorized records and sends permitted observations to the laptop through the authenticated ADA API.

Health Connect provides [data-type definitions](https://developer.android.com/health-and-fitness/health-connect/data-types), [read permissions and history limits](https://developer.android.com/health-and-fitness/health-connect/read-data) and [change synchronization](https://developer.android.com/health-and-fitness/health-connect/sync-data).

Historical access beyond the standard window and background collection require additional consideration and permissions.

Store original identifiers so updates and deletions can be reconciled.

### Important Samsung limitation

Samsung documents that continuous heart-rate records may reach the phone later to conserve battery. [Samsung Health synchronization guidance](https://developer.samsung.com/health/blog/en/accessing-samsung-health-data-through-health-connect) explains this behaviour.

Therefore:

- Health Connect is suitable for historical coaching and sleep trends.
- It must not be assumed to provide instantaneous workout state.
- A missing reading means unknown.
- The existence of an HRV record type in Health Connect does not prove Samsung Health supplies it on this device.

## 12.2 Mood from voice

Begin with measurable signals gathered during conversations the owner deliberately initiates.

Possible inputs:

- Speaking rate.
- Pause duration.
- Relative energy.
- Pitch variation.
- Changes from the owner's baseline.
- Explicit statements.
- Recent corrections.
- Sleep and activity context when enabled.

The important comparison is the owner's normal speaking pattern across situations.

Do not apply universal assumptions such as treating low-volume speech as sadness or fast speech as anxiety.

### Proposed mood representation

| Layer | Example | Retention |
|---|---|---|
| Acoustic observation | Slower speech relative to baseline | Configurable encrypted history |
| Temporary interpretation | Possibly tired | Short-lived unless confirmed |
| Owner correction | Actually concentrating | Retained as a correction |
| Owner-reported mood | Feeling stressed today | Eligible for personal history |
| Longitudinal pattern | Lower reported energy after shorter sleep | Presented as an association |

ADA can immediately adjust the gentleness or length of her response when a permitted estimate suggests it would help.

She does not need to interrupt every interaction to confirm an emotional classification.

When the estimate matters, she may say:

> You sound a little tired. Am I reading that right?

The owner can respond naturally or correct the estimate later.

Start with a small, explainable acoustic baseline before considering a learned emotion model. No specific pretrained emotion model has been established as sufficiently reliable for the owner's voice and circumstances.

## 12.3 Custom Galaxy Watch application

This is a later portfolio milestone.

Samsung's [Health Sensor SDK specifications](https://developer.samsung.com/health/sensor/guide/data-specifications.html) document continuous heart-rate measurements containing inter-beat interval information.

A custom watch application could:

- Collect heart rate and valid beat intervals during selected sessions.
- Detect off-wrist and poor-quality measurements.
- Calculate variability measures.
- Account for activity and movement.
- Compare observations with the person's own established baseline.
- Transfer approved observations to the phone.
- Present a wellness estimate with uncertainty.

Exercise, caffeine, physical exertion, poor sensor contact and many other factors influence these measurements.

Avoid presenting the result as a medical stress score.

Samsung's [Sensor SDK FAQ](https://developer.samsung.com/health/sensor/faq.html) states that developer mode is intended for testing and that distribution requires partnership arrangements.

The [Wear OS Data Layer](https://developer.android.com/training/wearables/data/overview) may route information through Google's infrastructure when Bluetooth is unavailable. Verify the transfer mechanism against the device-only requirement before transmitting sensitive data.

## 12.4 GitHub activity

Initially collect:

- Commits in selected repositories.
- Pull requests.
- Review and merge activity.
- Owner-selected project associations.
- Relevant dates and event types.

Avoid storing repository source contents unless the owner separately enables coding assistance for that project.

The [GitHub Events API](https://docs.github.com/en/rest/activity/events) provides limited historical coverage and is unsuitable as a complete real-time historical archive. Use [repository commits](https://docs.github.com/en/rest/commits/commits) and [pull-request endpoints](https://docs.github.com/en/rest/pulls/pulls) where appropriate.

Maintain a permitted local activity history.

A useful response might be:

> You’ve been working on this project for several days, but there hasn’t been much visible progress in the repository. Are you debugging something, or working elsewhere?

ADA should accept that design work, research, university work, local development and rest can all explain reduced visible activity.

---

# 13. Music and listening history

## 13.1 Spotify policy

The [Spotify Developer Policy](https://developer.spotify.com/policy) currently displays an effective date of January 7, 2027.

Its restrictions directly affect this proposed assistant, particularly assistant functionality, voice control, analysis of Spotify content and AI ingestion.

**Do not build ADA's music integration on Spotify's developer API.**

There is another important consideration. The separate [Spotify User Guidelines](https://www.spotify.com/us/legal/user-guidelines/) restrict automated data collection and certain AI uses. [YouTube's terms](https://www.youtube.com/static?template=terms) also restrict automated access.

An Android operating-system capability does not automatically establish permission to collect or analyze another provider's data.

Provider-specific support should remain subject to a separate policy review.

## 13.2 Android listening log

The owner approves notification access with strict filtering.

The Android architecture should use [MediaSessionManager](https://developer.android.com/reference/android/media/session/MediaSessionManager) and media-controller callbacks for supported players.

Notification access can expose substantially more than music metadata. Android's [notification listener filters](https://developer.android.com/reference/android/service/notification/NotificationListenerService#META_DATA_DEFAULT_FILTER_TYPES) do not provide a dedicated music-only permission.

Required behaviour:

1. Activate only after explicit permission.
2. Maintain an owner-approved player list.
3. Discard unrelated notifications without inspecting or saving their text.
4. Obtain permitted playback information through the media session.
5. Record transitions using a monotonic clock.
6. Exclude pauses, buffering and seek jumps from estimated duration.
7. Mark missing metadata and uncertain intervals.
8. Stop collection on permission revocation.
9. Synchronize encrypted records to the laptop.

A record should contain only fields needed for the feature.

- Track identifier where available.
- Track and artist.
- Playback source.
- Start and end times.
- Observed playing duration.
- Skip or completion indication when reliable.
- Measurement quality.

[Android playback state](https://developer.android.com/reference/android/media/session/PlaybackState) exposes timing and position information, but it cannot establish that the person actually heard or enjoyed a track.

## 13.3 Historical import

Spotify's [downloadable extended streaming history](https://support.spotify.com/us/article/understanding-your-data/) includes lifetime playback information and duration fields.

Build a local reviewed importer capable of:

- Reading owner-provided supported exports.
- Showing an import preview.
- Excluding IP addresses, usernames and unrelated identifiers.
- Excluding private sessions by default.
- Deduplicating overlapping records.
- Preserving original timestamps.
- Removing an entire import later.

Confirm the permitted uses of imported Spotify data before enabling provider-specific automated analysis or model ingestion.

## 13.4 Music by mood

Build ADA's recommendation mechanism around permitted history, explicit preferences and context.

For example:

- Tracks the owner has deliberately associated with studying.
- Energetic selections for exercise.
- Familiar music for winding down.
- Recently skipped tracks temporarily receiving less priority.
- A mix of familiar styles and optional discovery.

Keep the recommendation calculation local.

Android supports a [play-from-search intent](https://developer.android.com/guide/components/intents-common). Its effectiveness depends on the installed media application.

For supported handlers:

- Send only necessary track and artist information.
- Keep mood, journal details and personal reasoning local.
- Verify whether playback actually started.
- Fall back to a selectable recommendation when unavailable.

Spotify and YouTube Music acceptance of this particular workflow remains unverified.

Do not brand the recap “Wrapped.” A suitable working name is **ADA Year in Review**.

---

# 14. Journal, personal memory and deletion

## 14.1 Journal architecture

The journal should become one of ADA's most important personal features.

Recommended flow:

1. The owner opens Journal or asks ADA to make an entry.
2. The owner speaks or types.
3. ADA creates a clean draft.
4. The owner reviews and corrects it.
5. ADA shows the destination and resulting entry.
6. The owner confirms Save.
7. An encrypted file is created on the laptop.
8. The journal section displays the entry on authorized devices.

The model may improve readability while preserving the owner's meaning. It must avoid inventing feelings, relationships, events or explanations.

### Readable files versus encrypted files

| Approach | Advantage | Disadvantage |
|---|---|---|
| Plain Markdown | Easy to open elsewhere | Exposed to other programs, indexing and accidental synchronization |
| Plain Markdown on an encrypted drive | Convenient and protected against some forms of theft | Readable by software while the drive is mounted |
| Individually encrypted journal files | Stronger separation, selective access and controlled export | Requires ADA or a compatible reader |
| Database-only journal | Easy centralized querying | Fails the requested one-file-per-entry experience |

**Recommendation:** Individually encrypted journal files, readable through ADA, with deliberate Markdown and PDF export.

Use a private application-managed folder under the owner's local Windows application data area by default. Allow an alternative approved local folder.

Warn when the folder is inside OneDrive or another recognized synchronization location. Block automatic journal storage there unless the product requirements are explicitly revised, because the requested journal is local-only.

Windows can redirect ordinary Desktop and Documents folders into OneDrive. See [Microsoft's known-folder guidance](https://learn.microsoft.com/en-us/sharepoint/redirect-known-folders).

## 14.2 Encryption

Existing encrypted backup functionality does not establish that all current PostgreSQL content is encrypted individually at rest.

For new sensitive information:

- Encrypt sensitive payloads before persistent storage.
- Establish separate encryption domains for sensitive sources and owners.
- Use established authenticated-encryption libraries.
- Protect laptop keys with [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata).
- Use [Android Keystore](https://developer.android.com/privacy-and-security/keystore) for phone-side key protection.
- Maintain a separately protected recovery mechanism for device loss.
- Exclude personal data from uncontrolled Android cloud backups.
- Avoid plaintext temporary files, application logs and search indexes containing sensitive excerpts.

Use [BitLocker](https://learn.microsoft.com/en-us/windows/security/operating-system-security/data-protection/bitlocker/) as an additional device-level defence where available.

PostgreSQL's [encryption documentation](https://www.postgresql.org/docs/current/encryption-options.html) explains why disk encryption alone cannot protect data from processes that already have access to the mounted filesystem.

Local storage substantially reduces disclosure to external providers. It cannot protect against every compromised application or an already compromised Windows account.

## 14.3 Deleting a person or record

A major future milestone is a proper relationship between original and derived records.

```mermaid
flowchart TD
    A[Original information] --> B[Personal observation]
    A --> C[Journal reference]
    B --> D[Generated recap]
    B --> E[Learned association]
    C --> D
    D --> F[Search index]
    A --> G[Historical answer]
    A --> H[Encrypted backup]

    X[Owner confirms deletion] --> Y[Resolve affected records]
    Y --> A
    Y --> B
    Y --> C
    Y --> D
    Y --> E
    Y --> F
    Y --> G
    Y --> H
```

The owner should be able to:

- Delete one observation.
- Delete a journal entry.
- Delete an imported history batch.
- Delete information associated with a person.
- Delete a source's entire history.
- Disable a source while retaining existing history.
- Erase all personal content.

The deletion preview should identify affected categories and dependent records.

For mixed-content records, such as a journal entry mentioning several people, offer an explicit reviewed redaction when safe. If reliable selective removal is impossible, identify the entire affected record for deletion.

Deletion must cover:

- Database content.
- Encrypted files.
- Derived observations.
- Generated summaries.
- Embeddings and search projections.
- Pending suggestions.
- Client caches.
- Applicable historical answers.
- Backup recovery policy.

The existing account-wide deletion mechanism increments a global data epoch. Several existing modules use this epoch to validate stored objects.

A selective deletion must avoid invalidating unrelated goals, projects and conversations. Introduce narrower deletion generations or carefully specified survivor handling.

Backups need an updated deletion ledger, key-management policy and eventual retirement of obsolete encrypted copies. Restoring an older backup must never silently resurrect information the owner deleted.

ADA cannot guarantee deletion of independent exports, third-party copies or backups outside its control. The interface must explain that boundary.

---

# 15. Life recaps and personal intelligence

## 15.1 Weekly, monthly and yearly recaps

Build weekly recaps first. They expose errors early and teach the system how to create useful longer stories.

A recap should contain:

- Meaningful personal events.
- Goals attempted and achieved.
- Projects and learning.
- Music and interests where permitted.
- Sleep and activity patterns.
- Owner-confirmed emotional observations.
- Relationships the owner has enabled for inclusion.
- Difficulties encountered.
- Changes that appeared to help.
- Missing or uncertain periods.

Every substantive claim should connect to accessible source evidence.

### Example of a grounded recap

> You described the beginning of the month as difficult. During the following two weeks, your journal entries became more positive, you resumed a development project, and your sleep became more regular. You also started listening to different music. These changes happened around the same time, although the records cannot establish which one influenced the others.

An unsupported explanation about why another person behaved a certain way should never become part of a factual recap.

## 15.2 Life search

The example question “When was I last this happy?” is more complex than conventional semantic search.

ADA should:

1. Determine what current feeling or experience the owner means.
2. Search authorized historical self-reports and confirmed mood records.
3. Retrieve associated events and projects.
4. Compare periods with similar available evidence.
5. Present dated results with relevant sources.
6. Explain missing coverage and uncertainty.

A suitable answer might be:

> A similar period appears in your journal from early spring. You described feeling energetic and being proud of a project you had finished. Your sleep was also more consistent that week. I have less information for the months before that, so there may be other similar periods.

The existing lexical retrieval system remains the baseline. Re-enable or expand semantic retrieval only after real evaluations demonstrate useful improvement.

## 15.3 What works for me

Start with simple, understandable comparisons.

Examples:

- Goal completion on days with different sleep patterns.
- Learning outcomes following quizzes versus passive explanations.
- Helpful reminder times.
- Music preferences during different activities.
- Goal completion after encouragement versus direct accountability.

Control for obvious issues where possible, including missing records, weekdays, changing workloads and unusually busy periods.

ADA should propose small experiments:

> You’ve completed more study sessions when you start shortly after breakfast. Want to try that for five days and see whether it helps?

Each experiment needs a chosen objective, time window and way to record the outcome. ADA should describe the result as personal evidence with limitations.

---

# 16. Detailed implementation plan

Only the first three phases are specified in full. Everything following Phase 35 remains a short roadmap subject to the results of those phases.

All new API names below are proposals.

---

# Phase 33 — Reliable activation and consistent ADA identity

## 33.1 Objective

Make the current Android assistant dependable enough to become part of daily life.

Complete the outstanding physical acceptance of the existing wake implementation, personalize recognition and establish a consistent identity.

This phase continues the existing Phase 33.1 implementation. It does not silently mark the existing 33.2–33.4 proposals complete.

## 33.2 User experience

The owner can:

- Enable **Always listen for Hello Ada**.
- See whether ADA is listening, paused or unavailable.
- Use a single tap to start and stop recording.
- Review recognized wording.
- Send the reviewed message.
- Hear Bella read the reply.
- Stop playback immediately.
- Personalize the wake phrase to their pronunciation.
- Restore or reset voice settings.

A locked device produces only a generic activation cue.

Do not introduce automatic private chat submission during this milestone.

## 33.3 Prerequisites

- Existing Phase 32 private voice implementation.
- Merged Phase 33.1 source.
- Supported private speech build and pinned model catalogue.
- Current authenticated API and session lifecycle.
- A separately authorized physical-phone validation session.
- Existing local Qwen 4 installation for evaluation.
- A disposable test environment for any persistence changes.

The current [private speech runtime inventory](https://github.com/gourishankar27/adaptive-digital-assistant/blob/main/ops/speech-runtime/README.md) should remain the starting point.

## 33.4 Checkpoint A — Establish the wake baseline

Measure the existing detector before changing it.

Test:

- Normal speaking volume.
- Quiet speech.
- Different pronunciations.
- Different distances.
- Laptop fan noise.
- Television and music.
- Pocket and desk placement.
- Locked and unlocked operation.
- Charging and unplugged operation.
- Headphones and microphone route changes.
- Calls and interruptions.

Measure genuine detections, missed detections, false activations and activation delay.

The existing detector uses a small GigaSpeech keyword model and configured keyword tokens.

The [sherpa-onnx keyword-spotting documentation](https://k2-fsa.github.io/sherpa/onnx/kws/index.html) supports customized keyword recognition and configurable detection thresholds.

First evaluate pronunciation variants, keyword tokenization, scoring, endpoint settings and microphone routing.

## 33.5 Checkpoint B — Personalize recognition

Provide an enrollment interface for deliberately recorded examples.

Suggested enrollment:

- 30–50 owner examples.
- Multiple distances and speaking conditions.
- A separate evaluation set that is never used for tuning.
- Confusable phrases and environmental sounds.
- A reset option.

Use the enrollment samples to evaluate calibration and existing-model adaptation first.

If those approaches cannot achieve acceptable recognition, evaluate training a custom wake detector using the owner's approved recordings.

The training framework and final model remain open choices. The existing runtime's keyword customization should not be described as personal acoustic training unless actual model training occurs.

Keep wake detection and speaker identity separate.

## 33.6 Checkpoint C — Identity and voice

Introduce a common ADA identity specification for future conversations.

Recommended characteristics:

- Feminine identity and pronouns.
- Warm, calm, curious and natural expression.
- Directness when clarity matters.
- Consistent personality across phone and laptop.
- No invented feelings, personal experiences or human identity.
- Optional humour and direct coaching through existing preference settings.
- Bella as the preferred available speech voice.

Use the existing personality and expression mechanisms.

Preserve all historical prompt snapshots. If a new baseline prompt is required, add a versioned policy with explicit adoption for existing conversations and regression tests for supported older prompts.

Voice selection must be independent of who is authorized to use ADA.

## 33.7 Checkpoint D — Main-model measurement

Use the installed Qwen 4 model with representative, nonprivate test prompts.

Test:

- Existing conversational responses.
- Explicit memory retrieval.
- Personal and technical vocabulary.
- Response brevity.
- Tool selection using the existing synthetic Calendar evaluation.
- Context sizes.
- Concurrent development workload.
- Basic image understanding using controlled sample images.
- Preliminary speech-model coexistence where available in the future validation environment.

Record measurements locally without retaining personal conversations or voice recordings in reports.

## 33.8 Data and API changes

Prefer no server migration for the initial wake reliability work.

Potential additions:

| Component | Change |
|---|---|
| Android settings | Versioned wake calibration preferences |
| Voice model catalogue | Calibration version and compatible runtime identity |
| Android secure storage | Protected enrollment records if retained |
| Personality | Optional versioned identity specification |
| Capabilities | Report actual supported voice features accurately |
| Diagnostics | Aggregate detection counts, latency and interruption reasons |

Do not change the existing approved transcript routes to accept unreviewed speech in this phase.

## 33.9 Privacy and failure handling

- Enrollment requires deliberate recording.
- Ordinary ambient audio is not saved.
- A wake never authenticates the user.
- A failed detector must leave tap-to-speak available.
- Missing model files must produce an understandable error.
- Microphone permission removal stops recording.
- Reboot requires the supported visible reactivation flow.
- Playback must not continuously trigger the wake detector.
- No private response is spoken from a locked device.
- Expired or revoked credentials end the wake authority.

## 33.10 Tests

Existing tests to preserve and extend include:

- `VoiceAudioCoordinatorTest`
- `WakeRetryPolicyTest`
- `WakeArmPolicyTest`
- `WakeAuthorityTest`
- `VoiceControllerTest`
- `ChatViewModelTest`
- `tests/test_voice.py`
- `tests/test_long_voice.py`
- `tests/test_long_voice_recovery.py`
- `tests/test_expression.py`

Add tests for:

- Calibration persistence and reset.
- Changed calibration during an active audio session.
- Incompatible or corrupt calibration data.
- Duplicate wake events.
- False activation during playback.
- Logout, session renewal and revoked microphone access.
- Unrelated account switches.
- Identity consistency and prompt compatibility.
- Disabled fallback and unavailable native runtime.

## 33.11 Exit criteria

Proposed acceptance requirements:

- At least 95 successful detections across 100 held-out owner wake attempts.
- At least 90% recognition within each major tested environment.
- No more than one false activation per eight hours during representative non-owner audio testing.
- Three representative eight-hour battery trials.
- Successful recovery following calls, playback and headphone changes.
- No private locked-device disclosure.
- Tap-to-speak remains functional after detector failure.
- Preferred Bella playback and immediate Stop verified on the physical phone.
- Qwen 4 performance and memory measurements recorded.
- Existing Android tests, lint and affected backend checks pass.
- Real-device and emulator evidence recorded separately.

If the wake quality target is missed, retain the manual voice workflow and report the outstanding issue. Independent Phase 34 work can proceed.

**Usable result:** A more reliable, recognizable ADA with an honest voice-quality baseline.

---

# Phase 34 — Adaptive goals and conversational coaching

## 34.1 Objective

Deliver the first version of the feature that justifies the word **Adaptive**.

ADA should help with a real goal, bring it up at appropriate moments, learn from outcomes and change tactics without needing passive health or mood monitoring.

## 34.2 User experience

The owner can create a goal through the existing Projects interface or an explicitly reviewed conversational proposal.

A goal can contain:

- Desired outcome.
- Optional deadline.
- Intermediate milestones.
- Preferred coaching frequency.
- Permitted coaching styles.
- Topics or situations where follow-up is unwelcome.
- Optional measurement method.

The owner should see:

- Active goals.
- Recent progress.
- Which approach ADA has been using.
- Why ADA changed her approach.
- Upcoming agreed reminders.
- Controls to pause, correct, complete or revise the goal.

### Example interaction

> **Owner:** I want to finish learning the basics of a technical topic this week.  
> **ADA:** Let's divide that into three manageable parts. Would you like me to check in during our conversations?

After the owner approves the goal, ADA may later ask:

> You wanted to finish the first part today. Would a quick practice question help, or have you already got through it?

The owner can respond through natural conversation or quick actions such as:

- Done.
- Partly done.
- I got stuck.
- Remind me later.
- Not today.
- That approach didn't help.
- Stop asking about this.
- Change the goal.

## 34.3 Prerequisites

This phase builds on:

- Phase 14 expression preferences.
- Phase 15 reviewed interaction learning.
- Phase 25 conversational curiosity.
- Phase 27 scheduling.
- Phase 30 work items and revisions.
- Existing authenticated chat and streaming.

It does not depend on:

- Health Connect.
- Voice identity.
- Automatic mood inference.
- GPS.
- A new desktop application.
- Background push notifications.

## 34.4 Checkpoint A — Coaching enrolment

Extend an existing work item with optional coaching settings.

Only goals deliberately enrolled for coaching are eligible.

Use the existing reviewed work preview and confirmation flow for consequential changes.

Provide separate controls for:

- Coaching enabled.
- Conversational questions.
- Proactive reminders.
- Learning from feedback.
- Direct or challenging language.
- Maximum frequency.
- Temporary suppression.

Avoid requiring the owner to enter complex configuration every time. A simple default profile can cover ordinary learning and personal-development goals.

## 34.5 Checkpoint B — Strategy selection

Start with an explainable rules-based policy.

| Observed pattern | Possible next intervention |
|---|---|
| Owner has not started | Offer a very small first step |
| Owner reports difficulty | Offer an explanation or narrower task |
| Owner repeatedly misses the same time | Suggest a different time |
| Owner frequently completes after a quiz | Prefer short relevant questions |
| Owner dislikes direct pressure | Prefer encouragement |
| Owner reports illness or exhaustion | Offer rest and reduce coaching frequency |
| Owner repeatedly dismisses questions | Reduce initiative and ask about preferences later |
| Success becomes consistent | Reduce unnecessary intervention and optionally offer more difficulty |

Only choose strategies allowed by the owner's policy.

A changed coaching strategy must not modify the underlying goal, deadline or scheduled reminder.

## 34.6 Checkpoint C — Conversational opportunities

Reuse the existing question-after-reply mechanism.

The current Android `ChatViewModel` explicitly excludes long voice turns from one existing curiosity follow-up path. This needs a deliberate compatibility decision.

Allow follow-up after an eligible reviewed voice turn when:

- The owner enabled coaching.
- The response is complete.
- The goal is active.
- The relevant owner and scope are authorized.
- The existing curiosity policy permits the topic and cadence.
- The conversation style allows intervention.
- No question has already been offered for that reply.
- The owner has not paused the interaction.

Long-form listening mode should continue respecting the existing request to avoid unsolicited advice.

Keep the initial coaching question separate from the original completed answer. This preserves replay and avoids rewriting what the assistant previously said.

## 34.7 Checkpoint D — Learn from feedback

Record the observed outcome of an intervention.

Distinguish:

- The intervention was helpful.
- The intervention was unhelpful.
- The owner completed a task.
- The task remains incomplete.
- The owner corrected the record.
- The owner declined coaching.
- No outcome is known.

Use bounded recent history to prefer strategies that have helped.

A strategy with one successful result should not automatically become the preferred strategy forever. Retain uncertainty, support reset and occasionally reconsider alternatives within the permitted set.

## 34.8 Data changes

Add migrations after the actual current head at implementation time.

Proposed records:

| Record | Responsibility |
|---|---|
| `GoalCoachingPolicy` | Coaching configuration, revision and enabled strategies |
| `GoalIntervention` | Goal revision, selected tactic, trigger, delivery and suppression state |
| `GoalOutcome` | Owner feedback, progress and corrections |
| `GoalStrategyState` | Rebuildable strategy preferences and aggregate observations |
| `GoalCoachingReceipt` | Idempotent operation and recovery results |

All records must include appropriate ownership and scope constraints.

Goal changes must reference current work-item revisions. Strategy state should be rebuildable from permitted interventions and feedback.

New content must enter the explicit deletion inventory and encrypted recovery manifest.

Introduce a new versioned recovery format while preserving earlier backup readers.

## 34.9 Proposed API additions

| Proposed operation | Purpose |
|---|---|
| `GET /v1/work/{item_id}/coaching` | Inspect coaching settings and status |
| `POST /v1/work/{item_id}/coaching` | Update reviewed coaching settings |
| `POST /v1/work/{item_id}/coaching/opportunities` | Evaluate an eligible completed conversation |
| `POST /v1/coaching/interventions/{id}/feedback` | Record explicit feedback |
| `POST /v1/work/{item_id}/coaching/pause` | Temporarily suppress coaching |
| `GET /v1/work/{item_id}/coaching/history` | Inspect previous interventions and outcomes |
| `GET /v1/coaching/receipts/{id}` | Recover an uncertain operation |

These interfaces must be reconciled with the existing OpenAPI contract during implementation.

The owner identity is always derived from authentication.

## 34.10 Privacy and failure handling

- No hidden collection from health, location or music sources in this phase.
- Coaching consent is independent from general curiosity consent.
- A coaching intervention cannot create a medical or psychological assertion.
- A changed goal invalidates stale interventions.
- A goal marked complete cannot continue producing active questions.
- A failed model response leaves the original chat and goal intact.
- A repeated feedback request must produce one logical outcome.
- Missing evidence prevents a personalized assertion.
- A server restart cannot cause duplicate interventions.
- Owner deletion invalidates coaching history and derived records.
- Revoking coaching must stop pending interventions.
- Offline recovery must not automatically perform goal changes.

## 34.11 Tests

Extend existing:

- `tests/test_work.py`
- `tests/test_work_followup.py`
- `tests/test_work_storage.py`
- `tests/test_work_failures.py`
- `tests/test_curiosity.py`
- `tests/test_expression.py`
- `tests/test_schedules.py`

Add tests for:

1. Cross-owner and cross-scope intervention attempts.
2. Stale goal revisions.
3. Duplicate feedback.
4. Simultaneous completion and intervention creation.
5. Suppression across midnight.
6. Time-zone changes.
7. Disabled coaching and disabled topics.
8. Repeated refusal.
9. Incorrect automatic progress assumptions.
10. Untrusted content trying to create a goal.
11. Changed preferences during generation.
12. Resetting strategy learning.
13. Long-voice follow-up compatibility.
14. Historical replay after a coaching policy change.
15. Backup restoration with coaching disabled until reauthorized.

Run PostgreSQL concurrency and populated migration tests.

## 34.12 Real-world evaluation

Run an explicitly selected two-week trial with:

- One learning goal.
- One routine or personal-development goal.
- At least two available coaching strategies.
- Owner feedback for helpfulness and accuracy.

Measure:

- Whether interventions occurred at useful moments.
- Whether ADA correctly remembered goal state.
- Whether she changed strategies after negative feedback.
- Whether the owner found the interaction supportive.
- Whether the owner had to repeat corrections.
- Task completion and attempted progress.

Do not infer causation from a short personal trial.

## 34.13 Exit criteria

- A real goal can be created, coached, paused, corrected and completed.
- ADA independently selects among approved strategies.
- A repeated unhelpful strategy is measurably deprioritized.
- An owner correction takes precedence immediately.
- “Not today” reliably suppresses the current day's coaching.
- No autonomous goal changes.
- No interventions after revocation or completion.
- No unrelated scope information appears.
- At least 80% of evaluated intervention premises are accurate and relevant, with no fabricated progress claims accepted as facts.
- The owner identifies a useful example of ADA changing approach.
- Migration, restoration, replay, Android and PostgreSQL checks pass.

**Usable result:** ADA can actively help the owner pursue a real goal and adjust her approach over time.

---

# Phase 35 — Encrypted personal journal and selective history

## 35.1 Objective

Begin collecting useful personal history early, while establishing a secure storage pattern that future health, music and relationship features can reuse.

Deliver a private journal with one encrypted file per entry, Android access, reviewed saving, export and deletion.

Limit the initial deletion implementation to the new journal and its controlled derivatives. Broader removal across existing conversations and old evidence is a later dedicated milestone.

## 35.2 User experience

Add a **Journal** section to ADA.

It should provide:

- New entry.
- Typed or locally dictated draft.
- Edit and review.
- Optional date and title.
- Save confirmation.
- Daily and calendar-based browsing.
- Search by date and permitted metadata.
- Export.
- Delete.
- Storage and privacy settings.

The initial version can use the existing phone recognition and transcription path as a draft source without creating a regular chat event.

Laptop Whisper and automatic cleanup can be integrated later.

### Example

> **Owner:** Let's make today's journal entry.

ADA opens a dedicated recording or typing interface.

After recording, the owner reviews the wording.

> **ADA:** Your entry is ready. Save it to your private journal?

The confirmation displays the entry date, title and local destination.

## 35.3 Prerequisites

- Existing password/session authentication.
- Existing Android secure storage.
- Existing backup and recovery mechanisms.
- Encryption and key-recovery design review.
- A verified local destination outside synchronized folders.
- Disposable recovery and migration environments.

## 35.4 Checkpoint A — Protected storage

Introduce a private history storage directory.

Example logical layout:

```text
ADA/
  private/
    journal/
      2027/
        01/
          <entry-id>.ada
    history/
    attachments/
```

The year is illustrative. Use the actual entry date.

The stored filename must not reveal sensitive journal contents.

Use:

- Individually encrypted entry payloads.
- Versioned file format.
- Authenticated integrity protection.
- Atomic file publication.
- Bounded entry sizes.
- Separate recovery-key protection.
- Explicit supported-version checks.

A corrupted file must be identified and isolated without preventing access to unrelated entries.

## 35.5 Checkpoint B — Journal creation

The client may assemble a draft using:

- Typed text.
- Existing short-form Android speech recognition.
- The private long-form speech runtime where available.

A journal draft must remain separate from the ordinary conversation recording process.

In particular, creating a private journal entry should not automatically generate a duplicate permanent chat event or unencrypted request snapshot.

When the owner confirms Save:

1. Reserve an operation identifier.
2. Revalidate owner, scope and current permissions.
3. Prepare encrypted content.
4. Publish the file using a safe staged operation.
5. Record the committed entry metadata and receipt.
6. Return the durable result.

The filesystem and PostgreSQL cannot share one ordinary atomic transaction. Implement a recoverable staging process with reconciliation after crashes.

## 35.6 Checkpoint C — Reading and editing

The Journal screen retrieves an authorized list of entries without automatically decrypting the entire archive.

Opening an entry:

- Checks the authenticated owner.
- Validates the requested entry and deletion state.
- Decrypts only the selected content.
- Displays it through a private owner interface.

Editing should create a new revision. Historical revisions follow an explicit owner-visible retention and deletion policy.

Search should initially use dates and approved metadata. Content search can follow once a protected index strategy is established.

## 35.7 Checkpoint D — Export and deletion

Support a deliberate plaintext Markdown export.

Add PDF export after the basic export is reliable.

Before export, display:

- Selected entries.
- Destination.
- File format.
- Whether the output will be readable without ADA.
- Any detected synchronization risk.

Deletion should offer a preview explaining which journal revisions and derived records will be removed.

A confirmed deletion must remove the live content, invalidate caches and record the deletion for future backup recovery.

## 35.8 Data changes

Proposed additions:

| Record | Responsibility |
|---|---|
| `PersonalSourceConsent` | Owner-level source and collection preferences |
| `JournalEntry` | Owner, date, scope, current revision and file identity |
| `JournalRevision` | Versioned encrypted payload reference |
| `JournalOperation` | Staged save, export and deletion recovery |
| `PersonalDeletionRecord` | Minimal deletion identifiers for local and restored state |
| `HistoryDependency` | Links between original and derived records |

Keep sensitive titles and content encrypted.

Operational metadata should reveal only what the application needs to perform authorized retrieval and recovery.

## 35.9 Proposed API additions

| Proposed operation | Purpose |
|---|---|
| `GET /v1/history/consent` | Inspect enabled personal-history sources |
| `POST /v1/history/consent` | Update source-specific settings |
| `GET /v1/journal` | List authorized entry metadata |
| `GET /v1/journal/{entry_id}` | Read the selected entry |
| `POST /v1/journal/preview` | Prepare an exact save preview |
| `POST /v1/journal/entries` | Confirm entry creation |
| `POST /v1/journal/{entry_id}/revisions` | Create a reviewed edit |
| `POST /v1/journal/export-preview` | Review export consequences |
| `POST /v1/journal/exports` | Perform the confirmed export |
| `POST /v1/journal/{entry_id}/deletion-preview` | Inspect deletion impact |
| `POST /v1/journal/{entry_id}/delete` | Confirm deletion |
| `GET /v1/journal/operations/{id}` | Recover an uncertain operation |

The application must expose journal controls only when their corresponding implemented capabilities are available.

## 35.10 Backup and restoration

Extend the existing backup architecture using a new versioned format.

Include:

- Database records.
- Encrypted journal files.
- An authenticated file manifest.
- Required protected recovery material.
- A consistent snapshot of committed entry revisions.
- A current deletion ledger.

The backup operation must account for concurrent file creation and deletion.

Restore into an isolated environment first.

The restoration process must:

1. Verify the original backup.
2. Recover the correct encryption keys through the approved recovery mechanism.
3. Verify every included file.
4. Apply newer deletion records.
5. Reject an uncertain or stale deletion ledger.
6. Keep integrations and automation disabled until deliberately reauthorized.
7. Confirm that deleted entries cannot be reopened.

## 35.11 Failure handling

| Failure | Required behaviour |
|---|---|
| Laptop unavailable | Preserve a bounded encrypted draft on the phone |
| Disk full | Show that the entry was not confirmed as saved |
| Database unavailable after staging | Recover or quarantine the staged operation |
| Application crash after file publication | Reconcile with the original operation identifier |
| Corrupted encrypted file | Isolate it and permit access to unaffected entries |
| Lost encryption key | Use explicit recovery. Never create an apparently empty replacement journal silently |
| OneDrive redirection detected | Warn and offer a safe local destination |
| Permission revoked | Stop future access and collection |
| Duplicate Save request | Return the original durable receipt |
| Owner switch | Clear private views and reject pending operations from the previous identity |
| Deletion during backup | Reconcile through the deletion ledger |

## 35.12 Tests

Required tests include:

- Cross-owner entry access and file substitution.
- Duplicate saves and concurrent edits.
- Invalid revisions.
- Encryption and decryption failures.
- File corruption and unexpected file-format versions.
- Windows Unicode filenames and path normalization.
- Junctions, traversal attempts and redirected directories.
- Interrupted publication before and after database commit.
- Deletion while an entry is open.
- Backup creation during concurrent editing.
- Restore of an archive predating deletion.
- Android logout, process death and reconnect.
- Accidental plaintext exposure in logs, temporary files and exports.
- Migration from the previously supported schema.
- Existing backup-format compatibility.

## 35.13 Exit criteria

- The owner can create a private entry using typing or available dictation.
- Journal content can be opened on the authorized phone.
- Each committed entry has its own encrypted file on the laptop.
- The owner can edit and export an entry.
- A deleted entry remains absent after restoring an older backup.
- Deleting a journal entry does not hide unrelated existing goals or conversations.
- No duplicate entries appear following interruption or retry.
- The storage location is verified against known synchronization risks.
- Android physical-device, Windows filesystem and PostgreSQL recovery checks pass.
- The owner successfully uses the journal over at least seven days, with synthetic test data permitted for engineering validation.

**Usable result:** ADA has a private, recoverable daily journal and the first reusable foundation for personal-history collection.

---

# 17. Remaining implementation roadmap

The later phases are deliberately smaller outlines.

Phase numbers indicate development order. Independent work may move forward when an unrelated hardware or provider gate is blocked.

## Group A — Daily usability and personal history

| Phase | Deliverable | Dependencies | Usable outcome |
|---|---|---|---|
| **36** | Listening history | 35 | Inspect permitted playback history and import approved historical records |
| **37** | Offline phone utilities and laptop availability | 33, existing 26 | Create local timers, save queued requests and distinguish a sleeping laptop from a voice failure |
| **38** | Laptop Whisper and spoken journal | 33, 35 | Dictate through the laptop, review accurate transcripts and create polished journal drafts |
| **39** | Laptop Kokoro and sentence streaming | 33, 38 | Hear a natural response begin before an ordinary answer finishes |
| **40** | Windows owner application | 37 | Chat, inspect status, review actions and control ADA from Windows |
| **41** | Manual modes and focus controls | 40 | Select Home, Work, Public or Auto on either device and suppress unnecessary interruptions |
| **42** | Speaker verification | 33, 38 | Protect private spoken interactions with additional owner recognition |
| **43** | Hands-free conversation | 38, 39, 42 | Complete the revised Phase 33.2 experience with accurate spoken provenance |
| **44** | Desktop wake and audio handoff | 40, 43 | Complete the Phase 33.4 experience and prevent duplicate replies between devices |

### Phase 37 clarification

Complete the outstanding availability work from Phase 33.3, including owner-logon checks and an informative offline banner.

Android already supports a standard [timer intent](https://developer.android.com/guide/components/intents-common) that should be evaluated before building a full timer service.

Queued requests should retain their original creation time. When the laptop reconnects, ADA should distinguish ordinary answer requests from potentially stale commands.

A queued request to create an event or perform an action must never execute silently after a long delay.

### Phase 38 clarification

Whisper supports an initial vocabulary prompt through its [transcription implementation](https://github.com/openai/whisper/blob/main/whisper/transcribe.py).

Use a bounded personal dictionary containing approved names, technical terms and recurring pronunciations.

Evaluate accuracy with and without vocabulary hints. Preserve the original transcript and distinguish owner corrections.

### Phase 39 clarification

Use the existing streamed text infrastructure and introduce an authenticated, bounded audio path.

The [Kokoro runtime documentation](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html) confirms support for the existing family of models.

The system should:

- Detect stable sentence boundaries.
- Synthesize complete sentences.
- Stream audio in order.
- Prevent partial markup or hidden model reasoning from being spoken.
- Stop playback independently from text generation.
- Avoid speaking an unverified action result.
- Keep local phone synthesis available when laptop audio fails.

A partially spoken provisional answer cannot be recalled. Sensitive facts, action results and quotations should wait for appropriate validation.

### Phase 42 clarification

Voice verification is an additional privacy signal. It is unsuitable as an independent authentication factor.

The current [NIST digital identity guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) is particularly cautious about voice-based biometric authentication. ADA should use voice matching to withhold inappropriate output while retaining normal authenticated device security.

Before accepting spoken confirmation:

- Require a currently authenticated owner.
- Require an active, unlocked interaction.
- Bind the exact preview to a short-lived confirmation.
- Test recordings, other speakers, repeated audio and synthesized imitations.
- Reject uncertain matches.
- Offer [Android device authentication](https://developer.android.com/identity/sign-in/biometric-auth) as a convenient alternative.

Keep higher-risk changes behind deliberate screen confirmation.

## Group B — Computer control and external integrations

| Phase | Deliverable | Dependencies | Usable outcome |
|---|---|---|---|
| **45** | Selective deletion across existing history | 35 | Delete linked personal information without erasing the entire account |
| **46** | Laptop file search and summaries | 40, existing 8/12 | Find and summarize approved local files from either device |
| **47** | Approved application launches and development routines | 46 | Start a configured working environment from Android or Windows |
| **48** | General restricted MCP adapter | 46, 47 | Add specifically approved third-party tool servers |
| **49** | Calendar in chat and voice | Existing 19B, 42, 48 | Ask natural questions about the connected calendar |
| **50** | Read-only Gmail | 49 | Search and summarize selected email through the local model |
| **51** | Calendar event creation | 49 | Create a simple personal event after an exact preview |
| **52** | Calendar rescheduling | 51 | Move an event with before-and-after validation |

Google's [current Workspace API and MCP usage guidance](https://developers.google.com/workspace/guides/quota-pricing) should be reviewed during implementation, especially the evolving agent-access and pricing rules.

General MCP support must not block continued work on the existing restricted Calendar adapter if the generic integration design takes longer.

## Group C — Personal understanding and initiative

| Phase | Deliverable | Dependencies | Usable outcome |
|---|---|---|---|
| **53** | Health Connect history | 35, 45 | View sleep, activity and heart-rate trends alongside goals |
| **54** | Voice mood and corrections | 38, 45 | Receive context-sensitive replies and correct inaccurate interpretations |
| **55** | GitHub activity | 35, 45 | Review development activity alongside project goals |
| **56** | Named places and automatic modes | 41 | Automatically adapt topics and delivery using multiple context signals |
| **57** | Quiet background notifications | 41, existing 27 | Receive useful private notices outside the foreground app |
| **58** | Proactive home conversations | 42, 44, 56, 57 | Receive occasional context-aware spoken interventions at home |
| **59** | Bedtime check-in | 35, 53, 54 | Receive a brief, personalized end-of-day conversation |
| **60** | Adaptive quizzes | 34, existing document ingestion | Practise from approved study material at useful moments |
| **61** | Promise keeper | 34, existing 11/25/27 | Review possible commitments and receive agreed follow-ups |

### Phase 56 — Automatic modes

Automatic mode selection should combine location with other permitted device information. A home Wi-Fi connection must never be required as the sole proof of being home.

Compare foreground application activity using minimal Windows metadata, such as the active application through [GetForegroundWindow](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getforegroundwindow). Avoid collecting actual keystrokes, continuous source code, clipboard contents or browsing history.

### Phase 57 — Notification transport

Prefer a private-network delivery design with durable server inboxes and authenticated retrieval.

Android background work may be delayed under power-management policies. [Android background task guidance](https://developer.android.com/develop/background-work/background-tasks/persistent) should inform the delivery architecture.

If timely delivery proves unreliable, evaluate an optional generic wake-up signal through [Firebase Cloud Messaging](https://firebase.google.com/docs/cloud-messaging/customize-messages/setting-message-priority).

Such a choice requires disclosure of device-token and timing metadata. No personal text or private notification content should enter that provider.

The initial recommendation remains private-network delivery.

### Phase 58 — Speaking first

Appropriate examples include:

- A short meeting preparation offer.
- A timely question about an active goal.
- An invitation to practise something being learned.
- A gentle reminder of an agreed commitment.

When another person may be present, ADA should begin with a neutral request:

> I've got something personal to remind you about. Is now a good time?

A successful voice match does not establish that the room is private.

### Phase 59 — Bedtime

The initial bedtime experience should work when the owner explicitly says they are going to sleep.

ADA can:

- Briefly reflect on the day.
- Recognize meaningful achievements.
- Mention tomorrow's important commitments.
- Offer a short relaxation exercise when appropriate.
- Say good night.
- Suppress further nonessential interaction.

It should work even on days when watch or mood data is missing.

### Phase 60 — Quizzes

Use spaced repetition and evidence-backed questions.

Store:

- Learning objective.
- Approved study sources.
- Question and answer references.
- Previous attempts.
- Confidence and difficulty.
- Next eligible review time.

When the answer depends on a source, require the expected answer to be grounded in an accessible original excerpt.

A local model's confident explanation is insufficient proof that an answer is correct.

## Group D — Deeper personal assistance

| Phase | Deliverable | Dependencies | Usable outcome |
|---|---|---|---|
| **62** | Rubber-duck programming sessions | 38, 46 | Talk through a bug with read-only project context |
| **63** | People memory | 45, 49 | Prepare for meetings using reviewed personal history |
| **64** | Argue with me | 45, existing retrieval | Examine decisions against accurately quoted prior statements |
| **65** | Music by mood | 36, 54, 56 | Receive relevant recommendations and supported playback |
| **66** | Optional ambient context and quiet check-ins | 33, 56, 58 | Detect unsuitable interruption times and offer occasional contextual check-ins |
| **67** | Future-you voice messages | 35, 42, 57 | Record and deliver personal messages at approved times or conditions |

### Rubber-duck sessions

The owner explicitly starts a session and selects a project.

ADA may inspect approved files, selected code changes, error output supplied by the owner and relevant documentation.

She should ask questions concerning:

- Expected behaviour.
- Actual behaviour.
- Assumptions.
- Recent changes.
- Reproduction steps.
- Simplifying the problem.
- Candidate explanations.

No automatic repository modification or command execution.

### People memory

Reuse scoped entities and aliases.

Allow records such as:

- How the owner knows someone.
- Last relevant conversation.
- Agreed follow-ups.
- Topics the owner wants to remember.
- Relevant meetings.

Identity ambiguity must be resolved before merging information about similarly named people.

The person-specific deletion interface is a prerequisite.

### Argue with me

Separate three outputs:

1. The current decision.
2. The strongest counterargument.
3. Relevant previous owner statements with dates and source links.

Exact quotations must come from validated original evidence spans.

If the original statement cannot be accessed or verified, ADA may explain that uncertainty without fabricating a quotation.

### Future-you messages

Store the owner's deliberately recorded voice.

Play the original recording at an approved time. Voice cloning is unnecessary for this feature.

Private recordings should never play through an uncertain speaker route or in an inappropriate mode.

## Group E — Looking back

| Phase | Deliverable | Dependencies | Usable outcome |
|---|---|---|---|
| **68** | Weekly recap | 35, 45, available approved history | Inspect a sourced summary of the past week |
| **69** | Monthly and yearly recap | 68, adequate history | Explore longer personal stories and changes |
| **70** | Life search | 45, 68 | Ask questions connecting historical experiences |
| **71** | Personal patterns and experiments | 34, 53–55, 68 | Test strategies that might improve personal outcomes |

Do not require twelve months of new data before implementing yearly recap logic. Use synthetic histories and permitted imports during development, then clearly identify the actual available historical period for the owner's recap.

## Group F — Vision and robotics

| Phase | Deliverable | Dependencies | Usable outcome |
|---|---|---|---|
| **72** | Camera questions | 33 model evaluation, protected image handling | Point the phone at an object and ask about it |
| **73** | On-demand screen assistance | 40, 72 | Request help with a single selected screenshot |
| **74** | Visual object memory | 45, 72 | Remember where an explicitly shown object was last observed |
| **75** | Custom Galaxy Watch application | 53 | Collect approved beat intervals and evaluate personal wellness estimates |

### Camera and screen vision

Use the existing Qwen 4 vision capability first.

Android [CameraX](https://developer.android.com/media/camera/camerax/take-photo) supports in-memory capture. Android's [MediaProjection documentation](https://developer.android.com/media/grow/media-projection) requires user consent for each capture session. Windows provides a [system screen or window picker](https://learn.microsoft.com/en-us/windows/apps/develop/media-authoring-processing/screen-capture).

For an on-demand screenshot:

1. The owner explicitly requests help.
2. Select the intended screen or window.
3. Capture one image.
4. Allow cropping or private-region removal.
5. Process through the authenticated laptop interface.
6. Return the answer.
7. Discard the temporary image unless deliberately retained.

Text in an image cannot authorize a tool call.

### Visual object memory

An appropriate result is:

> The last time you showed me the headphones, they were beside the monitor yesterday evening.

ADA must distinguish a recorded observation from the current location.

Store:

- Object identity.
- Owner-provided location description.
- Timestamp.
- Optional approved image.
- Relevant room or place.
- Confidence and corrections.

Continuous surveillance is unnecessary.

## Group G — Release and physical embodiment

| Phase | Deliverable | Dependencies | Usable outcome |
|---|---|---|---|
| **76** | Calendar deletion | 51, 52, verified provider recovery | Remove an explicitly selected event with appropriate confirmation |
| **77** | Open-source readiness and optional model switching | Stable core, security and licensing review | Fresh installation, demonstration and documented provider setup |
| **78** | Desk robot | Stable voice, modes and authenticated interaction | A physical ADA that can orient toward the owner and express simple reactions |

Calendar deletion intentionally comes late because its benefit is relatively small compared with the damage caused by incorrect deletion, recurring-event mistakes or unintended guest notifications.

---

# 18. Open-source and commercial direction

## 18.1 Open-source preparation should begin early

The repository is public, but there is no tracked top-level license file in the reviewed checkout.

GitHub's [repository licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository) explains the difference between public visibility and permission to reuse software.

A preliminary recommendation is **Apache License 2.0** for original ADA code that the owner has the authority to license.

The final decision should follow a dependency and distribution review. See the [Apache 2.0 license](https://www.apache.org/licenses/LICENSE-2.0).

The existing speech packaging deserves particular attention.

- sherpa-onnx runtime and its native dependencies.
- Zipformer model weights.
- Keyword-spotting model.
- Kokoro model and voice assets.
- Converted model files.
- Bella-specific distribution rights.
- eSpeak NG and associated data.

The existing repository correctly identifies an unresolved GPL distribution concern around [eSpeak NG](https://github.com/espeak-ng/espeak-ng).

Do not assume that permissive licensing of the main model automatically covers every bundled component.

## 18.2 Public repository hygiene

Before promoting a public release, review tracked documentation and repository history for:

- Personal hostnames and network identifiers.
- Device-specific operational information.
- Account names and identifying details.
- Personal model configuration.
- Real conversation samples.
- Credentials and tokens.
- Personal screenshots.
- Private usage observations.
- Machine-specific installation instructions.

The current README contains installation-specific information that should be generalized before wider promotion.

Use synthetic accounts, generic hostnames and invented demonstration histories.

## 18.3 Recommended product editions

| Edition | Purpose |
|---|---|
| ADA Personal | Full private evaluation on the owner's devices |
| ADA Community | Reproducible self-hosted core with documented optional integrations |
| ADA Commercial | Potential future supported product following reliability, licensing and compliance work |

Do not maintain three independent codebases.

Use capability flags, installation profiles and clearly separated optional providers.

## 18.4 Optional cloud model

The future cloud setting should be independently configurable.

Recommended interaction:

> This question may benefit from a larger model. Send only the question shown below?

The preview displays the exact outgoing content.

Exclude:

- Conversation history.
- Private memories.
- Journal entries.
- Mood and health information.
- Files and screenshots.
- Provider credentials.
- Tool results.
- Unrelated system or personal context.

A contextual follow-up such as “What should I do about what happened yesterday?” cannot be made useful by secretly adding yesterday's private history.

Ask the owner to approve a self-contained reformulation if they want external assistance.

Ollama documents local-only configuration controls in its [FAQ](https://docs.ollama.com/faq). Explicitly verify local-only operation before relying on that guarantee.

No commercial cloud provider needs to be chosen now.

## 18.5 Commercial considerations

The personal installation can assume an always-on laptop. A mainstream consumer product probably cannot.

Before commercialization, evaluate:

- Hardware and installation complexity.
- Recovery after device replacement.
- Multi-user isolation.
- Native application signing.
- Update delivery.
- Model license compatibility.
- Google verification.
- Media-provider policies.
- Biometric privacy.
- Health data requirements.
- Consumer protection and support.
- Applicable AI regulation.

Google's [Android health permission guidance](https://support.google.com/googleplay/android-developer/answer/12991134?hl=en) limits health-data access to suitable declared purposes.

For a potential European release, review the [EU AI Act Article 5](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-5) restrictions concerning emotion inference in workplace and educational settings and [Article 50](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50) transparency obligations.

Private personal experimentation and commercial deployment have materially different implications. Obtain appropriate legal review before distributing emotion-recognition or biometric features.

---

# 19. Desk robot — final hardware project

The desk robot should extend the same ADA.

Do not create a separate personality, independent memory system or autonomous decision-making model inside the robot.

## 19.1 First hardware prototype

Recommended capabilities:

- Two-axis head movement.
- Owner direction estimation.
- A small expressive display or animated eyes.
- Microphone and speaker.
- Physical microphone disable switch.
- Visible activity light.
- Physical stop control.
- Authenticated communication with the laptop.
- Local motor limits and automatic safe shutdown.

## 19.2 Behaviour

The robot could:

- Turn toward the speaking owner.
- Indicate listening and thinking.
- Nod during conversation.
- Show different expressions according to ADA's selected conversational tone.
- Remain still during focus mode.
- Respond to a physical interaction control.

A mood estimate may influence an expression, but it should never cause uncontrolled mechanical motion.

The laptop issues high-level requests such as orientation or expression. A separate local controller enforces safe speed, angle, acceleration and movement limits independently of the language model.

Specific motors, microcontrollers, microphone arrays, power systems and robotics SDKs should be chosen only after the mechanical requirements are defined.

This is the strongest final portfolio demonstration because it combines AI engineering, distributed software, embedded systems, audio processing and physical interaction.

---

# 20. Engineering and verification requirements

Every implementation milestone should preserve the existing ADA engineering workflow.

## 20.1 Backend

- Add failure and ownership tests before expanding write paths.
- Run pytest and Ruff.
- Run relevant PostgreSQL fixtures for migrations, concurrency and locking.
- Test populated upgrades and rollback restrictions.
- Preserve existing migration history.
- Regenerate and compare OpenAPI contracts.
- Test previous client compatibility.
- Preserve idempotency and exact request recovery.
- Verify model and network operations occur outside database transactions.
- Keep inference admission effective under cancellation and provider failure.

Relevant official references include [Alembic migration comparison](https://alembic.sqlalchemy.org/en/latest/autogenerate.html) and [PostgreSQL locking behaviour](https://www.postgresql.org/docs/17/explicit-locking.html).

## 20.2 Android

- Unit tests and lint.
- Build checks using the existing locked toolchain.
- Real authenticated HTTP integration tests.
- Restart and process-death recovery.
- Permission revocation.
- Account switching.
- Offline operation.
- Duplicate submission.
- Audio interruption.
- Accessibility and font scaling.
- Physical-device battery and thermal measurements for continuous features.

## 20.3 Windows

- Native Windows path handling.
- Credential protection.
- Approved executable identity.
- Locked and unlocked session behaviour.
- Reconnection and application restart.
- Startup and recovery.
- File publication failure.
- Protected directory and synchronization checks.
- Audio device changes.

## 20.4 Personal intelligence

Create a reusable evaluation collection covering:

- Accurate memory retrieval.
- Incorrect premises.
- Conflicting evidence.
- Missing information.
- Source deletion.
- Coaching effectiveness.
- Emotional corrections.
- Historical chronology.
- Quote accuracy.
- Prompt injection.
- Excessive intervention.
- Inappropriate public disclosure.

Use synthetic evaluation records for development and separately approved personal evaluations for real usefulness.

Record aggregate results in project documentation. Keep private examples, quotations and raw recordings outside the public repository.

## 20.5 Release gate for each milestone

A milestone is complete when:

- Its primary user interaction works.
- Its failures are understandable and recoverable.
- Authorization and isolation tests pass.
- New stored information is covered by deletion and recovery.
- Required physical checks have been completed or explicitly identified as outstanding.
- Capabilities accurately represent available functionality.
- Actual checks, skipped checks and unresolved limits are recorded.
- Dependencies and reproducible builds remain controlled.

Future implementation should update `plans/STATUS.md`, `plans/WORKLOG.md`, applicable decision records and relevant documentation. This planning review has not modified those files.

---

# 21. Principal risks

| Risk | Severity | Recommended response |
|---|---|---|
| Qwen 4 consumes too much memory for responsive speech | Critical | Measure the combined workload before choosing additional model runtimes |
| Automatically submitted speech becomes falsely endorsed evidence | Critical | Introduce end-to-end spoken provenance |
| An injected email, file or tool result triggers an action | Critical | Require independently established owner intent and server-side authorization |
| An external timeout causes duplicate effects | Critical | Durable receipts and explicit unknown-outcome reconciliation |
| Selective deletion breaks unrelated historical content | Critical | Dependency tracking and narrower deletion generations |
| A restored backup resurrects deleted information | Critical | Current deletion ledger, protected keys and restoration tests |
| Voice replay exposes private information | High | Additional voice checks, unlocked session requirements and screen fallback |
| ADA becomes intrusive | High | Centralized delivery policy, feedback and adjustable initiative |
| Mood estimates become incorrect personal facts | High | Temporary estimates, corrections and clear provenance |
| Notification access exposes unrelated data | High | Strict local filtering and zero retention of unrelated notifications |
| Media or Google provider policies restrict intended features | High | Provider-specific review and independent fallback functionality |
| Continuous Android processing causes excessive battery drain | High | Physical comparison tests and reduced-duty fallback |
| Location context is wrong or forwarded externally | High | Local place matching, expiring signals and uncertainty handling |
| The journal is accidentally synchronized | High | Protected local directory and synchronization checks |
| Combining private records creates unsupported explanations | High | Evidence-linked recaps and explicit uncertainty |
| Native speech licensing blocks distribution | High | Dependency inventory and independently reviewed release profiles |
| The roadmap becomes too large for one developer | High | Small usable milestones and regular reassessment |
| The laptop sleeps or the network fails | Medium | Operational readiness, phone fallback and transparent availability |
| The robot becomes a distraction before ADA is mature | Medium | Keep hardware implementation last |

## 21.1 Features I would explicitly avoid

Even with the owner's preference for broad local collection, I would avoid:

- Monitoring every screen continuously.
- Saving all ambient audio.
- Continuous tracking of every physical movement by default.
- Treating mood estimates as authoritative psychological conclusions.
- Diagnosing illness from consumer wearable measurements.
- Granting unrestricted computer access to a language model.
- Automatically creating commitments from ambiguous conversation.
- Converting every interaction into permanent factual memory.
- Fine-tuning the main language model on private conversations as the first personalization mechanism.
- Building a general-purpose multi-agent framework before the existing assistant demonstrates reliable value.

Most of the requested personalization is achievable through well-designed history, context retrieval, adaptive policies and feedback.

---

# 22. What remains unverified

The following items require later testing or decisions. They are not established capabilities of the reviewed repository.

| Item | Current evidence | Remaining verification |
|---|---|---|
| Qwen 4 installation | Local model metadata inspected | Real speed, accuracy, memory use and sustained stability |
| Qwen 4 vision | Image capability advertised locally and officially | Actual image quality and ADA request integration |
| Wake recognition | Existing implementation and small native tests | Personalized acoustic reliability and battery |
| Whisper | Official models and vocabulary mechanism available | Best local model, language support and recognition accuracy |
| Bella | Existing private audition and runtime | Laptop streaming quality and redistribution rights |
| Voice verification | Available speaker-recognition runtimes | False matches, replay resistance and owner usability |
| Mood interpretation | Proposed acoustic approach | Accuracy against actual owner feedback |
| Calendar | Merged source and earlier synthetic testing | Real-account connection, Windows credential protection and updated Google approval handling |
| Gmail | Official tools and read-only scopes available | Real-account integration and permitted retention |
| Health Connect | Official Android and Samsung integration support | Actual watch measurements, history coverage and synchronization latency |
| Samsung stress | No live Samsung stress score established through reviewed interfaces | Custom sensor feasibility and quality |
| Beat intervals | Documented Sensor SDK capability | Exact watch compatibility, battery and distribution approval |
| Listening log | Android platform interface available | Player-specific metadata, reliability and provider permission |
| Spotify history | Documented personal export | Permitted downstream processing and actual export schema |
| Music playback | Android play-from-search interface available | Installed application handling and provider permission |
| Private background notifications | Existing durable inbox | Delivery timing under Android power management |
| Location | Platform mechanisms available | Strict local-only configuration and actual device battery |
| Journal | Proposed architecture | Real recovery, encrypted search and selective erasure |
| Desktop assistant | Existing host and authentication foundations | Application framework and device integration |
| Open-source release | Public repository and release tooling | License selection, dependency rights and public hygiene |
| Robot | Conceptual design | Mechanical design, hardware selection, cost and physical safety |

No cloud provider, custom wake-training framework, emotion model, desktop UI framework or robot component has been selected as a final dependency.

---

# 23. Recommended development priorities

The following would be my first three substantial demonstrations.

## Demonstration 1 — ADA understands and adapts

**Phases 33–35**

- Wake ADA using natural pronunciation.
- Speak with the preferred feminine voice.
- Establish a personal learning goal.
- Receive contextually appropriate follow-ups.
- Correct ADA when she misunderstands.
- Observe her changing strategy.
- Create and recover a private journal entry.

This demonstrates the central product concept without depending on third-party services.

## Demonstration 2 — ADA can help run the day

**Selected Phases 36–61**

- Use natural streamed speech.
- Reach the same assistant on phone and laptop.
- Start an approved development environment.
- Ask about Calendar and selected email.
- Receive relevant reminders in the right mode.
- Connect health observations to goals.
- Practise a technical subject through adaptive quizzes.

This demonstrates local AI, secure tool use, multimodal interaction and practical integration engineering.

## Demonstration 3 — ADA understands personal history and has a physical presence

**Selected Phases 62–78**

- Search past experiences using sourced personal information.
- Generate an honest account of progress over time.
- Recognize patterns and propose experiments.
- Remember deliberately recorded objects.
- Use a wearable for contextual sensing.
- Interact through a physical desk robot.

This becomes a substantial AI and robotics portfolio project.

---

# 24. Final recommendation

The strongest version of ADA is an assistant that can remember what matters, recognize when help would be useful, change her approach when it fails and quietly handle routine work within the owner's chosen boundaries.

The owner's willingness to enable extensive local history is a real product advantage. Use it to make ADA more context-aware and less repetitive.

The first development milestone should remain focused on the existing voice foundation. Immediately afterward, build the adaptive goal coach and the private journal.

**Do not wait for perfect mood detection, a custom watch application, complete MCP support or a robot before making ADA adaptive.**

The clearest proof of success will be a moment when the owner realizes that ADA remembered a difficult goal, noticed that the previous approach was unsuccessful, tried something more appropriate, and genuinely helped.

That is the capability around which the rest of this roadmap should be built.

---

**Review status:** Ready for independent AI review. This document is a planning proposal. No repository files, migrations, installed models, live databases, phones or deployments were modified.
