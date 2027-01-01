# Android / iOS boundary

Phase28 adds capability `reflection_protocol=ada-reflection-v1` and authenticated
owner policy, exact receipts, typed review artifacts/actions and job metadata.
Android22/journal16 retains versions1–15. Every mutation is encrypted before HTTP;
restart checks the original GET receipt and never automatically POSTs. Source
trust/pins, server/owner/epoch binding, paging and late-response fences remain.
"While you were away" shows generated provenance, exact original quotes,
omissions, duration and honest empty/skip outcomes. Keep is not factual acceptance;
question opening never inserts a user turn. Summary generation remains disabled.
See [the reflection guide](IDLE-REFLECTION-AND-DREAM-REVIEW.md) and exported OpenAPI.
Current source requires0019; the following records retain earlier boundaries.


Phase27 exports `ada-scheduling-v1` in capabilities and keeps
`scheduling_background_push=false`. Authenticated owners read/write scheduling
policy, reserve exact preview/confirm/action operations, page inbox/occurrences
and GET operation receipts. Every write requires an operation UUID and its exact
body; confirmation binds preview ID, consent revision and generation. User/server/
scope/epoch checks remain authoritative. See exported OpenAPI for implemented
routes and [the scheduling guide](DURABLE-SCHEDULING-AND-REMINDERS.md) for time,
durable grant and recovery semantics. Android journal15 retains v1–v14; restart
does GET only, explicit retries preserve keys, and foreground polling does not
imply background push. Explicit inbox opening never invents a user turn.
The Phase27 milestone required0018; older phase descriptions below retain their scope.

The generated `contracts/openapi.json` is the implemented Phase 2 contract.
It also includes implemented Phase 08/09 additions and Phase 10's optional
semantic diagnostics. Clients may ignore absent/additive `plan.semantic` and
`semantic_similarity`; original request source cards remain authoritative for
display. Semantic retrieval stays disabled by default. Clients never generate
embeddings or contact the provider/database. Mathematical scores are optional
diagnostics, not truth confidence. See
[Phase 10 policy](EMBEDDINGS-AND-HYBRID-RETRIEVAL.md).
Native clients send `Authorization: Bearer <token>` and JSON over HTTPS. Use UUIDs
for request IDs; preserve the ID/content/time/retrieval options until the request outcome is known. On
503, wait using Retry-After and randomized backoff. On network timeout, query
`GET /v1/requests/{id}` before assuming failure. A 404 means the server has no
request with that ID for the current account. A running response means wait.

Implemented flow:
1. GET /v1/me and /v1/capabilities.
2. POST /v1/personalities or select an existing private profile.
3. POST /v1/conversations with personality_id and an optional owned scope_id.
4. POST /v1/conversations/{id}/messages with request_id and content; optional as_of, use_memory and use_documents.
5. GET conversation events to inspect persisted evidence or resume the UI.

The chat endpoint accepts user text. It rejects unknown fields such as
owner_id, role, system_prompt, or claims. `edge_inference` is explicitly false.
Do not submit an on-device model's output to the user-message endpoint as though
the user wrote it. Show offline generated replies as local drafts and await a
future provenance-aware synchronization endpoint.

Phase 1 adds private project scopes, exact evidence versions and explicit memory
endpoints. Structured writes are user assertions, not a way to silently promote
device-model output to user evidence. `structured_memory=true`, `memory_in_chat=true`
and `automatic_memory_extraction=false` distinguish the implemented boundaries.
Refer to PHASE1-MEMORY.md for the source/claim APIs and temporal corrections.

Phase 2 adds scope-bound retrieval and snapshot citation cards. Show `[M1]` labels
alongside the corresponding `citations` cards from the same request response; do
not resolve labels against the latest scope contents or a different request.
`GET /v1/requests/{id}/retrieval` provides the reserved evidence, budget and planner
state, including for failed attempts. A missing legacy trace returns 404.
Unknown answer labels appear in `citation_warnings` and have no card. Selected
but uncited evidence is available in the trace. Cards establish provenance, not
semantic correctness. See PHASE2-RETRIEVAL.md for the complete retrieval contract.

Existing v1/v2 conversations need an explicit prompt upgrade for retrieval. New
conversations use v4. v3 continues claim retrieval; document retrieval requires
an explicit v4 upgrade. `use_memory=false` disables fresh retrieval while retaining
eligible conversation history. An explicit as_of instant uses the same valid-time
semantics as memory queries. It is part of the idempotent request input.
`use_documents` defaults false and is bound to the request when true. Imported
document cards use separate D labels and `document_citations` / trace document
arrays; they have imported origin/trust, exact versions, spans and locations.
Keep original claim M cards and legacy encrypted journals intact. Source-version
routes keep their original user/model trust contract; use document-version routes
for imported text. Upload recovery commits exact bounded bytes/UUIDs/metadata to
the encrypted verified-owner/server journal before POST and never automatically
replays on restore. See [DOCUMENT-INGESTION.md](DOCUMENT-INGESTION.md).

All new memory timestamps are UTC epoch milliseconds with OpenAPI `int64` fields;
use 64-bit integers. Evidence offsets count Unicode code points, not UTF-16 units.
For supplementary characters, Kotlin/Swift string indices must be converted before
submitting spans. A claim's returned exact quote can be displayed directly.

## Future edge proposal (design only; no endpoint yet)

An eventual authenticated device may propose a result containing:

```json
{
  "proposal_id": "uuid",
  "conversation_id": "uuid",
  "source_event_ids": ["uuid"],
  "task": "draft_summary",
  "model": "configured-on-device-model",
  "model_version": "digest",
  "input_hash": "sha256",
  "output": "untrusted generated text"
}
```

The backend must resolve ownership, verify source IDs and input hashes, apply
size limits, record model-generated trust, and validate any proposed knowledge
separately. Source references cannot cross users or unauthorized scopes. Device
enrollment, offline sequence reconciliation, deletion propagation and credential
revocation must be implemented before enabling this endpoint. A local model can
help with UI intent classification or draft summarization; it cannot grant tools
permissions or become an authoritative memory database.

Phase 03 includes a Kotlin/Compose foundation and typed transport in
`apps/android/`. Phase 04 adds authenticated conversation/history/chat/source UI
and Keystore-encrypted credential/journal recovery for manually issued tokens.
It introduces no server enrollment route or changed chat contract. Creation POSTs
without idempotency keys are reconciled through list refresh after ambiguous loss,
and retries retain the original message UUID and options. There is no Swift client
or Android inference runtime.
The web foundation in `apps/admin-web/` also uses this HTTP contract and cannot
grant admin access. See `contracts/README.md` for response/error schemas and the
apps' READMEs for local development connections.

## Phase 09 identity extension

The implemented scoped identity routes are documented in
[ENTITIES-AND-ALIASES.md](ENTITIES-AND-ALIASES.md). Capabilities add
`scoped_entities`, `entity_writes` and `entity_resolution=explicit_aliases_v1`, with
false/unsupported defaults for legacy servers. Claims/cards optionally carry an
original `subject_entity_id`; selected cards freeze a historical canonical choice.
Recorded retrieval plans retain ambiguous alternatives. Existing subjects, exact
quotes, request IDs and prompt upgrade rules remain unchanged.

Android's reviewed entity writes reserve an exact owner/server/scope/operation/body
in Keystore record v4/256 KiB alongside chat, memory and document recovery.
v1–v3 records survive upgrade. Restore never POSTs; receipt check or identical retry
is explicit. A local discard changes no server identity history. Foreign references,
changed previews and permission fields are enforced by the server. No direct
provider/database client or account inference is introduced.

## Phase 13 episode navigation

Capabilities add optional `episodes=source_linked_v1`,
`consolidation_jobs=bounded_jobs_v1`, `consolidation_generation` and
`consolidation_worker`. Legacy clients/servers retain unsupported defaults.
Android consumes only authenticated HTTP jobs/episodes/original-source routes.
Encrypted journal v7 retains earlier records and reserves one exact owned job
body before submission; restore never POSTs. Navigation contexts are separate
from ordinary chat input and factual retrieval. See
[EPISODES-AND-CONSOLIDATION.md](EPISODES-AND-CONSOLIDATION.md).

## Optional Windows features

The desktop discovers owner grants from authenticated `GET /v1/me/features`. A missing API or grant leaves existing mobile behavior available. The Windows endpoints for decisions, word origins, goal delivery, optional context, suggestions, search, schedule reviews and language feedback are additive. Old clients keep their existing request and response shapes. Word repairs and meaning reviews take the current owner epoch, grant revision, collection and operation ID. A missing session gets 401, wrong space or disabled access gets 404 and stale reviews get 409. A separate audited per-chat prompt upgrade governs future turns on the shared server. Previously completed turns keep their saved snapshots.

Dictionary editing is additive at `/v1/scopes/{scope_id}/dictionary`. POST previews the exact selection first and a repeated body with its approval token applies the edit. Imported rows are validated together. Changing the scope, revision, terms or source collection invalidates the preview. Clarification is a separate, single optional delivery. Reuse of an invalidated optional definition during an unfinished turn can return `context_changed`. Send a new request in that case. Completed request replay is unchanged.

The optional Windows memory recovery API uses authenticated GET `/v1/scopes/{scope_id}/memory/forgotten` and POST `/v1/scopes/{scope_id}/memory/{claim_id}/review`. The latter previews an operation and accepts its five-minute token with the same operation ID. The conversation change stream also advances for memory-only changes. IDs and request arrays can both be empty, and the client must acknowledge the sequence. Hidden claims stay out of claim lookups even when recovery controls are disabled. Old source conversations are a separate owner resource.

The optional memory_changes feature adds a day or conversation filter at GET /v1/me/memory-changes and scoped detail and preview/confirm reverse operations under /v1/scopes/{scope_id}/changes/{identity}. Existing message, retrieval and mobile memory payloads are unchanged.

Optional authenticated sureness reads bind a claim to a space or a request to its original conversation and space. A scoped confirm-current POST requires the displayed stamp, policy revision, operation and epoch. The mobile claim and answer shapes are unchanged.

Small repairs adds GET and POST /v1/scopes/{scope_id}/memory/checks. Reading uses offsets. An explicit scan uses a revision-bound cursor. Dismissal refers to the current finding. A hide operation binds both the finding and selected claim to the same recovery preview as Forget. No new phone fields are required.

Authenticated Recall controls use GET and POST /v1/scopes/{scope_id}/memory/{identity}/recall and an optional scoped POST for a related citation. Only the Windows client asks to display it. Missing embedding data and old prompt versions keep the original selection order.

Windows overnight learning is optional. GET and POST `/v1/scopes/{scope_id}/memory/ideas` and GET `/v1/me/nights` require current access. Source selection and automatic saving are separate. Undo consumes a reviewed signed preview. New claims use the existing memory contract. Android requests lacking explicit attribution cannot opt in by accident.

Owner-only GET and POST `/v1/scopes/{scope_id}/memory/tests` are additive. Evaluations use a disposable context, never a conversation or replay record. Mobile clients need no changes.

POST `/v1/scopes/{scope_id}/patterns` is an optional review using current epoch, feature revision and an operation ID. Acceptance returns a preview only. Existing work and schedule endpoints retain their own confirmation rules.

Optional owner routes GET `/v1/me/commitments`, POST `/v1/me/commitments/{identity}/actions` and POST `/v1/requests/{request_id}/commitment-correction` support desktop review. Desktop reminder previews can carry an accepted commitment ID. Omitting it preserves the previous preview digest. Ordinary reminder confirmation and delivery remain separate.

GET and POST `/v1/scopes/{scope_id}/methods` are additive owner operations. The optional request query selects a completed feedback target. Writes require the entry stamp, operation, policy revision and epoch. They return the current experiment list, including dated votes. Old prompt versions and profile defaults are unchanged.

Owner GET and POST `/v1/scopes/{scope_id}/positions` support evidence review, consideration, withdrawal and retirement in Windows. Writes use an operation ID, epoch, policy revision and a source-bound stamp. Absent or disabled sources return 404. Stale or duplicate grounds conflict. No opinion becomes a claim or owner profile setting.

Owner GET and POST `/v1/scopes/{scope_id}/workshop/cases` require the Workshop grant. The bounded list holds up to 200 active cases. Preview and suggestion return temporary signed selections. Approve, run and retire bind an operation, epoch, policy revision and stamp. A stale stamp conflicts. Export preview returns only the fictional scenario for a separate local file confirmation. Private and temporary chat IDs cannot resolve to an eligible source.

Owner GET and POST `/v1/scopes/{scope_id}/workshop/comparisons` manage up to 256 fictional pairs and optional coaching observations. Scoring requires a current item stamp and cannot reveal configurations before the overall grade. Operation, epoch and feature revision checks apply. Neither endpoint writes ordinary conversations or triggers tools.

Windows Workshop POST `/v1/scopes/{scope_id}/workshop/months` accepts only the authenticated, enabled space, revision, epoch, operation ID, simulate action, life-v1 scenario and 31-bit seed. An identical retry replays the aggregate. A second concurrent simulation gets 503. The caller cannot select a database, owner, provider or external action. The timeline uses fictional dates. Existing phone flows are unchanged.

The optional Windows background status GET `/v1/me/background?scope_id=…` requires a current space grant. PUT accepts scope ID, epoch, policy revision, operation ID and the owner-wide pause choice. It returns the same receipt type as feature updates. Reading this status never starts a job. Neither a client flag nor a custom header can exempt a foreground send. Existing phone polling and reminder endpoints keep their wire format.

### Voice resource controls on the Windows host

Existing prepare and PCM speech requests stay on ada-laptop-voice-v1. A rest can return off or laptop_voice_not_ready before any sound. Retain the answer on screen when no installed alternate voice exists. Never restart partial speech.

The optional step_aside control requires owner authentication plus a fresh, scope-bound 45-second Windows current-user challenge from POST /v1/laptop-voice/local-proof. PUT /v1/laptop-voice/resources consumes the challenge and binds operation ID, epoch, feature revision and policy revision. POST /v1/laptop-voice/resources/sample accepts check-only, expiring foreground hints through the same proof. No user or process identifiers leave Windows in those hints. Do not store challenges, responses or proofs.

The documents feature adds scoped GET reading for authorized capacity and removal availability, plus POST reading/ask for ephemeral questions bound to one version and passage. These require owner, scope and a current grant. Existing upload, research and chat removal requests keep their prior shapes. Confirming removal may cancel pending passage inference while preserving the exclusive-operation conflict until draining finishes.

The optional Windows `curiosity_open` grant adds GET and POST at `/v1/scopes/{scope_id}/interests`. The existing curiosity settings, topic blocks, cadence and no-notification rule remain in force. Generated questions share the optional delivery slot and conversation allowance with ordinary legacy chat questions. Explicit interviews keep their deliberate flow. Phone clients do not need to call these routes.

GET and POST `/v1/scopes/{scope_id}/study-plans` are optional. They operate on an explicitly approved collection for ADA and use the shared idle budget. Existing personal practice, consent, card IDs and scoring are unchanged. Changing or removing a source makes that reading unavailable. An independently approved commitment to study can refer to a plan. Only a later verified result can fulfill it.

GET and POST `/v1/scopes/{scope_id}/books` require the optional Windows books and documents grants. A sealed manifest fixes order, projected part digests, sizes and identities. Prepare, part, publish, advance, question and empty discard reuse feature revisions. Only complete editions can publish. Existing upload and retrieval limits apply. Held chapters are absent from ordinary passage and semantic access. Review of any member includes every uploaded part in the same edition. Confirm only the complete version list and verify the returned source set. Existing clients can continue using individual documents.

The optional `notebook` capability adds GET and POST `/v1/scopes/{scope_id}/notebook`. Predict takes one question or an authorized study note. Version, observe, cite, withdraw and remove use a current investigation ID and opaque stamp. Owner, grant revision, epoch, operation ID, evidence revision, conditions and compatible units are rechecked. Entries can never supply timestamps. Only a new version can change conditions. Prior versions stay readable. The bounded page has at most 50 versions and 100 reports per version. Remove complete investigations to free capacity.

The optional `look_up` capability adds GET and POST `/v1/scopes/{scope_id}/look-up`. Prepare returns an exact five-minute HTTP preview bound to the regular chat, permission revisions, scope and public terms. Send and decline consume it. Edit prepares a new review. Authorize and revoke use the project rule revision. Study requires that revision and an eligible note. Dispatch uses the existing research records, isolated broker and fresh authority. Legacy approval cannot authorize a reserved optional call. A missing broker or local zone holds this path. Exhausted local daily capacity returns 429. Reconcile a timeout in research history before deciding on a new operation.

F13 adds a separate optional GET and POST `/v1/scopes/{scope_id}/follow-ups/v2`. The client explicitly sends `ada-follow-up-v2` with the grant revision, owner epoch, operation and outreach revision. It shares the existing one-use dispatch lease. No follow-up enters the v1 inbox or changes Android topic or claim enums. The claim and delivery have no topic content. Yes requires a new check on the claiming session. Changing an event, active scope, grant or mode invalidates outstanding presentation. Work only admits work topics and Public admits none through this route.

F21 exposes optional authenticated GET and POST `/v1/scopes/{scope_id}/days` for Windows. Journal v1, chat and phone responses are unchanged. The day stamp binds the local date, time-zone and consent revisions, evidence and page revision. POST distinguishes a proposed new selection from explicit acceptance. The server revalidates the readable file and day under the owner lock before reservation and installation. If confirmation is interrupted, check the existing journal operation receipt. Never resend an uncertain write with a new identifier.

Shelf adds authenticated GET and POST at `/v1/scopes/{scope_id}/shelf` behind a separate feature grant. Existing chat envelopes and phone rendering stay unchanged.

Drawing examples are a separate authenticated POST `/v1/scopes/{scope_id}/drawings`. Only the Windows consumer renders the bounded version-one presets. No attachment markup, controls or changes to the answer stream reach legacy clients.

Authenticated GET and POST `/v1/scopes/{scope_id}/customs` provide an optional owner review and a separately authorized Windows callback. An offered ID never changes the saved assistant message or the phone's factual retrieval.

The optional weekly review uses scoped GET and POST `/v1/scopes/{scope_id}/weekly`. It is independent of life recaps, diary and chat. Current phone requests do not opt in to weekly review.

The optional Windows POST /v1/requests/{request_id}/stop-for-join requires a current
authorized scope and feature snapshot. It only cancels an eligible initial stream
without output. Existing cancellation, terminal states and Android replay remain
unchanged. The caller must receive confirmation before preparing another draft.

Optional Windows POST /v1/scopes/{scope_id}/recording-choice interprets an
explicit owner description under the music grant. It returns constrained facets
only. The catalog, key, player and positions are local to Windows. Existing clients
need no new fields and receive no playback commands.

Optional Windows POST /v1/scopes/{scope_id}/routines/draft and /routines/question
under the same scope accept an authenticated feature snapshot and one text input.
They return typed suggestions or a standalone answer with no tool authority.
The Windows client keeps the routine, triggers and receipts locally. Existing
station requests, preview approvals, permission checks and Android calls are unchanged.

Authenticated GET /v1/me/growth uses scope_id and 1–14 weeks, default 12.
A selected metric, start date and matching snapshot stamp return the current
evidence page. A changed view invalidates that request. Read only, optional,
with no change to existing recap types.

### F51

Windows only. The scoped recovery GET and POST require an authenticated owner and explicit recovery grant. A short-lived preview is bound to the scope, snapshot and feature revision. No archive paths, contents, credentials or transfer commands cross this route. Existing phone contracts are unchanged.

### F52

The Windows-only demo flag is additive to optional feature discovery. All demo identity checks and sample data exist in a separate loopback child. No phone route or schema changes.

### Windows initiative compatibility

An existing mobile client can omit `desktop` on both `SchedulePreview` and
`WorkReminderPreview`. The optional field accepts a `DesktopReview` or null.
Omission leaves the existing mobile review path in place. A desktop proposal
does not authorize the change. The current owner still confirms it.

Additional Windows schemas give some components more specific names in the
generated OpenAPI document. Code generators should resolve references in the
same export. Journal page and review, library action, observations, outreach
result, frame opening, check and trial components keep their original JSON
fields. Existing paths and operation IDs remain stable. The desktop feature
manifest can be empty and requires no Android setting or client migration.
