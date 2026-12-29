# Phase 48 — People, life search, recaps and experiments

**Planned · Features 18, 22, 23, 25, 26, 27 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and inputs

Before a meeting, review a short private note about the last conversation. Ask when a similar period occurred. Read a weekly, monthly or yearly account that distinguishes measured events, reported feelings and possible connections. Choose one thing to test. Every substantive claim should lead to a source that is still available.

Require Phase 36 linked erasure, versioned eligible records, Phase 41 for proactive delivery, and only the source adapters actually used. [Entities](../src/ada/entities.py), [episodes](../src/ada/consolidation.py), [reflection](../src/ada/reflection.py), [work briefs](../src/ada/work.py#L440) and [authorized retrieval](../src/ada/retrieval.py) provide starting points. Release the following checkpoints independently, without waiting a full year.

## A. People and private playback

Create people from explicit owner input or reviewed proposals. Preserve separate identities for similar names. Show source dates, relationship context approved for use, unresolved commitments and the last confirmed conversation. Never infer a relationship, breakup, intent or emotion from listening, location, scheduling or messaging metadata.

A pre-meeting view may temporarily use a freshly authorized calendar query to find a local person selected by the owner. Where unsolicited lookup is not separately permitted, use a local schedule or an owner request. Ambiguous matches stay hidden until resolved. No provider details become person notes. Send at most a generic private-card invitation through Phase 41.

Deleting a person previews aliases, source entries, reminders, snippets, summaries, clips, embeddings and mixed records requiring review. Apply the entire Phase 36 deletion drill. Future-you playback uses the encrypted recording and privacy gate from Phase 45. The trigger opens a private invitation. It must not automatically play personal audio in a shared room.

## B. Life search with sources

Propose a date-range and topic query, explicit source set, evidence drawer and coverage report. Authorize before candidate generation. Normalize local day boundaries and preserve original time zones. First search confirmed data and dated, approved records. Use lexical search where adequate. Permit an encrypted local semantic index only if it improves measured relevance and supports complete removal. Search results cannot activate tools.

For a request about the last similarly happy period, ask what “similar” means when unclear. Prefer an owner rating or first-person report, show the closest dated periods and the matched criteria. Present sleep, project activity or permitted listening records alongside them. Separate the owner's own interpretation from a model hypothesis. Avoid comparing uncalibrated scores across model changes. Explain sparse history. Provide a source card with stable ID, version, timestamp and evidence class. Exact quotations follow Phase 46.

## C. Weekly first, then longer stories

1. Compute time ranges, observed days, coverage, changes, counts, timing and excluded sources in deterministic code. Deduplicate versions and distinguish missing measurements from zero. Include self-authored records, local work and schedules, journal, music, sleep, mood, personal notes and project activity only under current permissions. Google event and mail details never appear in the stored history.
2. Build a bounded evidence set per week. A local model may turn selected facts into readable paragraphs. Reject unsupported names, dates, quantities, direct quotes, cross-person links or causal claims. On failure show the verified timeline. A source reference should explain each claim and which days are missing.
3. For monthly and annual views, aggregate verified underlying records. Revalidate against current sources instead of treating generated weekly prose as evidence. A change in music around a reported life event can be described as coincident. It cannot establish what caused a feeling or change. Identify partial months, missing sources and unverified interpretations.
4. Present an editable private draft. Include, exclude or correct records and regenerate. Save an encrypted report only on request. An export uses an exact destination and disclosure preview. Retain dependency links so a corrected or removed source invalidates saved derivatives. A stale report cannot be displayed or read aloud.

## D. What works for me

Make a proposal from a recurring pattern with sample counts, coverage and plausible confounders. For example, earlier preparation might accompany more on-time starts on weekdays. Compare similar days, show missing nights and let the owner reject the explanation. No medical, relationship or productivity diagnosis.

A proposed experiment has an owner-defined question, baseline period, one reversible change, start and end, outcome, stop rule and review time. Require acceptance. Do not change goals, medication, services or account settings to run it. Report raw observations and uncertainty, including null or adverse outcomes. Stopping a trial leaves the original goal untouched.

## Verification and exit

Use synthetic weeks, a partial year, DST, leap day, two people with the same name, missing data, conflicting ratings, deleted sources and misleading correlations. Check the numeric totals against the fixtures and every citation against its active source. Test malicious journal instructions, a stale snapshot, corrected mood, a revoked music grant and restore of an archive from before a person was deleted.

On laptop and phone inspect one pre-meeting card, a source-linked comparison and a real weekly report. Remove one person, regenerate and verify every relevant managed surface. Run longer recaps on a synthetic year before allowing real annual claims. A usable result answers what happened, identifies the evidence and makes uncertainty visible. A failed narrative leaves the verified timeline and editable experiment log available.

## Implementation contracts

### A · ada-life-v1

Require ADA_LIFE_ENABLED and ADA_PRIVATE_HISTORY_ENABLED, separate owner consent and each source's existing grant. No new tables. Use the encrypted source_grant and history_note envelopes in the current scope. GET and PUT /v1/scopes/{scope_id}/life/access use Access and Consent for life. Extend reviewed notes (POST history/notes) with optional meeting_event equal to conversation, open or resolved for one explicit subject. The latter requires one linked open commitment for that subject. Older receipts remain replayable. POST life/meeting accepts query and optional person_id. Return identity choices (record_id, title, observed_at only) until explicit selection. Then return the selected reviewed profile, last confirmed conversation, open commitments and notes_enabled. Exclude mixed, unsupported or ambiguous links. Never infer from another source. No proactive lookup, new clip association or audio. Reuse the generic invitation and foreground-only protected playback from 45 C. No separate cache to delete.

Exercise 401 invalid_token, 404 scope_not_found or history_not_found, 409 source_disabled, history_dependency_changed, history_operation_reused or history_limit, 410 history_erased and 422 validation. Cover same names, linked and mixed records, resolved commitment, independent revocation, deletion and playback gates in test_meeting.py, test_history_erase.py, test_clips.py and LifeTest. Use the Windows owner window and Android foreground screen. Define B–D additions individually before building them.

### B · scoped evidence

POST /v1/scopes/{scope_id}/life/search with start, end (inclusive ISO dates, at most 366 days), timezone (pinned IANA), explicit unique sources, optional query, rating, similar, offset and expected_snapshot. Return per-source record and day counts, missing days, excluded sources, clarifier, matching and conflicting local dates and up to 32 paged evidence items. Include stable source ID and revision, timestamp, source offset or zone when known, local date, evidence class, label and bounded display text. A snapshot covers current selection and evidence. A changed page requires a new search. No new table or semantic index.

Use history/notes optional feeling 1 to 5 only for a reviewed owner note. Compare this owner scale separately from energy and omit acoustic estimates. Look up current permitted notes, reviewed journal summaries, people, objects, projects, energy reports, sleep, steps, heart, invented local listening, owner Work status and local schedule deliveries. No provider data, URLs or tool output. Only user-selected sources. No import from chat. Limit scans and fail explicitly on overflow. Test test_life_search.py and LifeTest for missing grants, wrong scope, malicious text, dated reports, ambiguous similarity, contradictory ratings, boundaries, revocation and stale pages. Additional errors 409 life_changed or history_limit and 422 life_dates or validation.

### C · verified drafts

Under life, POST /recap with period fields, kind week (7 days), month or year (calendar-aligned), omit (at most 64 evidence IDs). Return snapshot, deterministic timeline text, per-source coverage, exclusions, supported date references, monthly counts, unseen days, featured items and bounded week groups. Edit inputs and omitted records then regenerate. No model, person linkage by inference or freeform claims. Use the weekly builder first. Longer views require a partial-year fixture and leap checks before use.

POST /reports with SourceWrite, record_id, selection, snapshot and review confirm. GET /reports lists IDs only. GET /reports/{record_id} rebuilds only against matching scope, sources, grants, versions, period and snapshot. Seal a reproducible report definition and digest in history_note (reports group under life consent, no copied source text), link to reviewed note IDs. Reuse history/erase-preview and /erase with source reports. Invalidate other derivatives by rechecking the digest on every view. No new table. POST /export-preview with selection and snapshot plus SourceWrite and POST /export with the same change, issued_at, preview_hash and review confirm. Exact file and text preview under the authorized local journal export directory. Fresh operation, two-minute binding, no overwrite or user path. Additional failures 409 life_changed or journal_conflict, 404 history_not_found, 422 life_dates or validation, 503 history_unavailable. Test test_recap.py and LifeTest for numeric agreement, DST, leap day, hostile journal, omitted evidence, revoked sources, stale confirmation, dependency deletion, protected export and immutable replay.

### D · exploratory comparisons and voluntary trials

POST life/pattern with Period restricted to explicit notes and sleep, a minutes threshold and weekdays or weekends. Return paired day, minutes, rating and both source IDs and revisions, eligible-day count, absent nights, excluded dates, raw group counts and description. No extrapolation to unobserved dates. Offer an optional routine test only with at least three unambiguous pairs in each group. Do not copy source values into a trial.

GET life/trials and POST life/trials. A write carries SourceWrite, record_id, revision, review confirm and exactly one of accept (plan), record (day, result) or stop. Plan fields are question, timezone, baseline, start, end, one reversible change, outcome, stop_rule and review_day. Results are met, missed, unchanged or worse. Allow an explicit replacement on one date. Earlier receipts are not valid against newer revisions. Return raw log, baseline and trial denominators and review status. Owner chooses whether to try or stop, with no ADA actions, schedule or goal mutation. Encrypted trial_record and history_receipt under the existing life grant. Include trials in name-match review and use history/erase-preview and erase for removal. No new table. Test test_trials.py, LifeTest and real HTTP, including confounded and incomplete data, missing and revoked sources, conflicting days, review mismatch, expiry, concurrency, duplication and early stop. Errors 401, 404 history_not_found or scope_not_found, 409 source_disabled, life_changed or history_limit, 410 history_erased and 422 life_dates or validation.
