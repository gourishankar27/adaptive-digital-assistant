# Phase 35 — Adaptive goals in ordinary conversation

**Planned · 28 December 2026 · First product trial.** [Roadmap](ROADMAP.md) · [Evidence](roadmap-evidence.md) · [Original work items](version1_plan/phase-30-projects-and-personal-follow-through.md)

## What would count as useful

Pick one existing, owner-confirmed goal. Let ADA choose among permitted ways to help. In an ordinary conversation she should notice a good opening, finish answering the actual question, and sometimes offer one relevant next step. After negative feedback she changes the approach. After a refusal she leaves the subject alone. Only the owner changes the target, date, status or existence of the goal.

The first proof is a completed real step that the owner says ADA helped them take. An increased number of messages or prompts proves nothing about progress.

**Example, using invented data.** A learner wants to finish a short lesson by Friday. They allow small starting steps and recall practice. A check-in just after a work session feels poorly timed. ADA backs off. At the next suitable conversation the learner mentions having a few minutes free. ADA offers a two-minute exercise on that lesson. The learner can accept, defer, correct the premise or say the exercise helped. The original deadline stays Friday. A later quiz can cite the learner's study notes.

## Inputs and scope

Use working text chat, Phase 33 A, reviewed [work items](../src/ada/work.py), [work contracts](../src/ada/work_contracts.py), [preferences](../src/ada/expression.py), [learning](../src/ada/learning.py), [curiosity](../src/ada/curiosity.py) and [scheduling](../src/ada/scheduling.py). Keep each feature's existing authorization and consent checks. The ordinary model need only answer chat. A new model, sensors, automatic emotion estimates, a desktop client and a push service are unnecessary for the pilot. The Phase 34 policy applies if model wording is enabled.

The new coach starts off. Enroll one non-sensitive goal in an allowed scope. There is no automatic enrollment from chat, existing reminders or past history. Use an isolated synthetic pilot until the new coaching records have encryption, revoke, deletion and tested restore. Defer combining private sources to Phase 36. Do not feed journal, Google, unreviewed speech, third-party text or guessed health information into this milestone.

## A. Owner agreement and controls

- In the existing work detail view show **Coach me on this goal** beside the current target and revision. Let the owner choose permissible tactics, tone, hours, time zone, relevant conversation scopes and topics to avoid. Default to supportive. Tougher language needs separate permission and must never shame or threaten. Show a short preview and record consent.
- Reuse the reviewed work preview and write routes for creating or changing goals. The coach only adds its own agreement. Distinguish **Pause coaching**, **Not today**, **Stop asking about this**, **Edit goal** and **Mark done**. Turning off coaching never changes the work item. A casual commitment is only a candidate until accepted through review.
- Show the last tactic, what the owner reported and why a future offer would be eligible. Include **Helped**, **Didn't help**, **Bad timing**, **That's wrong** and an optional progress check. Accept ordinary language when the referent is clear. On ambiguity, suppress immediately and ask only if needed. A correction replaces the selected observation in future calculations and preserves an auditable supersession link until deletion.
- A direct request to resume or discuss the goal is always allowed. It does not silently clear future quiet preferences. An explicit report of illness or struggle lowers pressure, invites rest or pauses offers without adding a diagnosis. Store a chosen pause deadline rather than the reason.

## B. Decide whether to raise the goal

1. At a normal authenticated turn, identify the owner's present scope, agreed goal, current revision and available time. Evaluate eligibility **before** exposing any goal detail to a model or client. Exclude other owners, scopes, deleted or inactive work, denied purposes, stale revisions, unknown dates, muted topics and disabled coaching. Honor the current prompt, memory and personalization switches.
2. Suppress offers during a refusal, distress, a time-critical problem, approval flow, quiz, interruption, an unrelated sensitive topic or `listen` voice style. No volunteered check-in for an unreviewed voice request. Pass an explicit new signal such as a due window crossing, a reported obstacle, an offered time slot or a requested follow-up. Time passage alone never proves failure. If relevance is weak, say nothing.
3. Choose a tactic from an owner-approved set. Start with a small step, a question, a change of timing, a rehearsal or encouragement. Give a previously helpful tactic preference in a similar situation. After **Didn't help**, choose another permitted tactic on the next eligible occasion or ask to revisit the approach. After **Bad timing**, avoid that context. With no allowed alternative, wait. Do not retry harder.
4. Reserve a single offer ID per eligible source turn and revision. Give the owner's answer priority over any optional addition. Coordinate with the existing curiosity controller so at most one conversational follow-up appears. Recheck consent, current revision and suppression just before display. Cancel on a stale revision, superseded request, disconnect, deleted record or withdrawn consent.
5. Render a short closing line **within the turn** after completion. For the pilot, compose it from a vetted template and the live, approved work fields. Keep it independently removable, accessible and visible in the same reply bubble. Never edit the stored final answer, inject a goal into every saved prompt or send a second message on replay. A failed suggestion cannot turn a successful answer into an error.

**Why this integration.** [ChatViewModel](../apps/android/app/src/main/java/dev/ada/assistant/ui/ChatViewModel.kt#L860) currently requests curiosity after selected replies and skips long voice. [Work follow-up](../src/ada/work.py#L522) creates an owner-requested inbox question. Neither path provides this experience by itself. An optional, separately rendered line lets us test usefulness before duplicating private facts across conversation history. If template wording proves awkward, test ephemeral local paraphrasing of a single selected tactic after the privacy gate. Validate its facts and discard unsuitable wording. Never let model text set a goal, schedule, permission or success label.

## C. Learn without moving the target

| Evidence or owner input | Effect on the next opportunity | What remains unchanged |
|---|---|---|
| Explicit progress and a helpful tactic | Increase the count for that tactic and situation. Offer the next smaller milestone if wanted. | Only an explicit work operation can complete the goal. |
| A miss or no reply | Record a miss only if reported. Silence stays unknown. Wait for new context. | No escalation, missed-day penalty or invented excuse. |
| Bad timing or a dismiss | Hold that context. Require a fresh reason. If over one in five of at least five rated offers are badly timed, pause that context for review. | The owner can still ask for help. This is a quality check, never a daily quota. |
| Not today, stop or correction | Suppress through the next local midnight, indefinitely until re-enabled, or until the corrected premise is resolved, respectively. | Time zone and daylight-saving changes must not resurrect an old offer. |
| An intermediate target would help | Offer a temporary practice step. Preview any actual goal or schedule change separately, including effects on linked tasks. | Rejected proposals cannot change the long-term target. |

Count feedback by tactic and context with visible sample sizes. Track reported progress separately from how pleasant the conversation felt. Do not train on private chat. A small personal sample is a reason to try an alternative, never evidence of causation. No hard daily speaking or coaching limit. The same topic needs a meaningful change or an owner-requested return time. Use the shared burst protection from the roadmap when delivery becomes proactive.

**Later morning example.** An earlier start remains the owner's target. Compare recent reported rising times with the requested window, show how many days have usable observations and ask about gaps. A wearable sleep end is a proxy. It cannot count snoozes or prove when someone got out of bed. Test an earlier preparation cue or an easier first step. A changed alarm, interim success criterion or new deadline needs its own preview and confirmation.

## D. Data and API proposal

Keep [`WorkItem` and its revisions](../src/ada/work_models.py) authoritative. [Edits pause linked reminders](../src/ada/work.py#L264), so recording tactics or feedback must never call the work write path. Warn before a genuine edit and show which reminders need fresh confirmation. Never auto-resume them.

| Proposed record | Minimum data and constraints |
|---|---|
| Coaching agreement | Owner, scope, work item, work revision, consent and policy revisions, state, local zone, allowed tactics and contexts, quiet preferences, current hold and encryption key reference. One active agreement per enrolled item. |
| Coaching event | Owner, agreement and revision, operation ID, optional originating request and offer IDs, event time and kind, tactic, structured feedback or observation, correction reference and delivery state. Unique owner and operation binding, and one offer per source turn. No copied goal text, diagnosis, quotes or model trace. |

Use the same versioned envelope encryption and restore-key approach planned for local history. Start with the narrow fields needed here. Minimize readable join keys and time metadata. Rebuild tactic counts from active events. Avoid a separate scoring service, optimizer, vector store or lifetime receipt limit.

**Proposed contract, subject to review.** Advertise `goal_coaching_v1` only when the complete flow is available. Reuse [work detail and preview](../src/ada/work_api.py#L54). The proposed contract adds three operations.

| Operation | Behavior |
|---|---|
| `GET /v1/work/{item_id}/coaching` | Return the owner's current agreement, explanation, aggregate results and visible controls. No state mutation on read. |
| `PUT /v1/work/{item_id}/coaching` | Validate consent, expected work and policy revisions and operation ID. Enroll, edit boundaries, pause or switch off. Keep deletion separate from off. |
| `POST /v1/work/{item_id}/coaching/events` | Accept typed owner feedback, deferral or correction against an existing offer. Never accept owner, trust, outcome certainty or authorization from model output. |

The server emits a proposed optional companion reference in a **versioned**, authenticated completed-turn representation. Old clients keep their exact response contract. Resolve references only after fresh access checks. A missing or expired offer disappears cleanly. The client reports presentation once. A replay returns the original answer and does not count another offer. Reuse an explicit preview and confirm flow for purging coaching data, adding a dedicated operation if the common deletion route cannot yet do it. Do not substitute the current owner-wide erase endpoint.

**Migration and release path.** Inspect the actual head at implementation. Add the next unused Alembic revision with owner-composite keys, indexes and constraints, then update table inventories, purge ordering, recovery policy, backup manifest, minimum ledger version and exported OpenAPI where affected. Preserve prior backups and Android journal readers. Migrate a populated disposable copy from the released head and create a second clean database from scratch. Compare schemas, test upgrade and restore, and prove stale writers cannot reinsert erased events. Hold scope and item locks only for local checks and writes. On rollback disable capability and enrollment, keep compatible reads, and recover through a tested backup and current deletion ledger. Never edit historical migrations.

## E. Verification and exit

- Extend [work](../tests/test_work.py), [follow-up](../tests/test_work_followup.py), [work failures](../tests/test_work_failures.py), [curiosity](../tests/test_curiosity.py), [recovery](../tests/test_recovery.py), [schema](../tests/test_schema_contract.py) and Android `WorkControllerTest` and `ChatViewModelTest`. Future changes must pass server lint, isolated PostgreSQL concurrency tests, contract fixtures, client unit tests and a real HTTP flow.
- Cover competing submissions, stale goal and policy revisions, withdrawal during generation, event corrections, hostile evidence, reply retries, declined topics, DST gaps and folds, local midnight, travel, muted mode, conflicting devices, lost acknowledgments and old client replay. Confirm no duplicate question, goal edit, task pause or new reminder from coaching. Verify deletion, restore and loss of encryption keys fail safely.
- With a real phone connected to the laptop server, enroll one goal, interrupt and resume a turn, defer, correct, pause, resume and use the original goal view. Test concurrent clients with a second authenticated test session now. Repeat physical client handoff when the Phase 38 Windows client exists. Observe a normal answer without a nudge, an appropriate in-reply offer and a different tactic following negative feedback. Confirm the reminder still works after feedback. During a genuine edit verify the reminder warning and pause. Test offline retry and the next-day reset.
- Run a two-week pilot with a short baseline period and an owner-defined measure such as completed study sessions. Collect eligible moments, offers seen, helpful ratings, bad timing, refusals, changed tactics and directly reported progress. Review the difference with the owner. Never manufacture offers to fill the sample.
- **Technical exit** requires zero overrides of explicit refusals, unauthorized state changes, cross-scope disclosures, duplicate offers or revived deleted records. **Product exit** needs one owner-attributed useful action, a demonstrated tactic change and a willingness to continue. Too few opportunities means inconclusive. If relevance is poor, stop expanding sensors and improve timing or wording first. Disabling the coach always leaves normal chat and goal management available.
