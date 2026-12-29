# Phase 46 — Study questions, read-only debugging and sourced disagreement

**Planned · Features 13, 23, 33 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and dependencies

An owner selects a learning topic, time window and a source excerpt. ADA can ask a brief question during a suitable chat, offer a hint, show where the answer came from and adapt future practice. A separate debugging session follows only selected code. In a requested debate, ADA can challenge a claim using verifiable prior statements.

Use [documents](../docs/DOCUMENT-INGESTION.md), [text PDF ingestion](../docs/PDF-INGESTION.md), [retrieval quality](../docs/ANSWER-QUALITY-AND-MEMORY-RELEVANCE.md), [evidence](../src/ada/evidence.py), work scopes, Phase 35 goals and Phase 36 deletion. Phase 41 is required only for unsolicited delivery. Phase 42 enables controlled laptop code reads. Retain the existing scope, time and source trust boundaries.

## A. Quiz from an actual source

1. Confirm topic, study window and allowed documents or pages. Index an owner-selected excerpt using existing document handling. Store a practice card with source ID, version, page or character range, skill, difficulty, review date and outcome. Validate the expected answer and source span before use. An unsupported claim cannot be graded as fact.
2. Offer one relevant question at a conversational break, respecting focus, sleep, mode and “not today”. Include Skip, Hint, Wrong answer key and Show source. No penalty for an ignored offer. A learner can always request practice.
3. Begin with retrieval, then explanation, then a worked application. For a technical concept, ask first which quantity changes, then why it changes, then ask the learner to work a small example. Use deterministic scoring for arithmetic where possible. An uncertain free-text comparison gets a rubric and owner review. A model alone cannot declare the learner wrong.
4. Propose intervals of one, three and seven days after successive correct recalls, bounded by the study window. A correct answer with help can repeat sooner. After an error offer a simpler example and a later retry. Raise difficulty after demonstrated success, accept corrections and retire questions whose source changes.

The server currently caps [uploads](../src/ada/documents.py#L35) at 256 KiB each and 10 MiB per owner, with bounded chunks and [16 PDF pages](../src/ada/pdfs.py#L11). This supports the first excerpt quiz. A separate later import checkpoint can offer page selection and bounded chunked extraction for large books. Preserve parser isolation, owner quotas, versioned citations, time and decompression limits. Do not silently enable OCR or remove safety bounds.

## B. Rubber duck

Open a visible, time-limited session for one selected repository, file, diff or range. Pin its revision and show what ADA can see. Optional follow mode observes only approved document saves or explicitly shared selections and ends on Stop, timeout, lock or scope change. Ask about an invariant, observed symptom or smallest reproduction before suggesting a diagnosis. The owner controls pace and can choose listen-only.

Use a bounded read adapter and in-memory context. Exclude credentials, personal config, unrelated tabs, hidden files and workspace instructions. No editor control, commands, builds, package installs, test runs, code writes or background screen capture. A changed file invalidates prior line references. Show an updated selection for review before widening scope.

## C. Argue with me

Enter a user-requested challenge mode for a single decision. Distinguish the strongest counterargument, its evidence, uncertainty and counterevidence. A dated quotation must be an exact substring of a currently authorized, owner-authored source. Resolve text, date, time zone, range and hash in code. Use the source's actual date and label its context. Do not cite a model summary, cleaned journal rewrite or unreviewed speech as the owner's exact words. Paraphrases are labeled. When evidence is missing, say so and argue from the stated assumptions. A correction updates future use without rewriting old evidence.

## Verification and exit

Test expired study windows, repeated cards, wrong keys, conflicting sources, image-only PDFs, a malicious file, stale revisions, deleted consent, fake quotes, different time zones and a missed quiz. On two devices work through a short source-backed lesson and a staged bug without enabling execution. Verify a wrong answer can be challenged, an ignored question does not lower mastery, a source change retires the card, a debate link opens the precise original passage, and Stop ends observation. Missing tooling leaves manual excerpts usable.

## Implementation contract

Use scoped authenticated calls under /v1/scopes/{scope_id}/study. No migration. Apply the 0024 private history owner lock, data epoch, sequence, grant revision and quarantine. Use 401 invalid_token, 404 scope_not_found or history_not_found, 409 source_disabled, source_revision_changed, study_changed or history_operation_reused, 410 history_erased, 413 history_too_large, 422 validation or study_invalid and 503 history_unavailable. Keep operations and private text out of logs. Preserve evidence and replay.

### A · ada-study-v1

ADA_STUDY_ENABLED defaults off. GET and PUT /access use Access and Consent for source study. GET /cards returns up to 32 StudyCards with record_id, revision, topic, difficulty, due_at, until, outcome, active, question and an opaque citation. POST /cards takes the Phase 45 Reviewed envelope and topic, days (1–90), timezone, chunk_id, quote_hash, exact unique answer and breaks. Pin a single DocumentChunk and ready upload with matching active source and version. Store encrypted study_card with span, dates, progress and pointers, no copy of the passage. Tombstone the card and encrypted binding receipts together.

POST /practice takes Reviewed, action (open, hint, source, check, correct, helped, retry, wrong_key, skip, today or erase) and optional response. Return StudyResult with card, clue, citation and rubric or check. Validate exact digits and simple arithmetic independently. Free text always allows owner review. Revalidate expiry and source on every display or progress update. Offers never advance progress. Direct practice can review early. Bound the next date by the study window. POST /break takes request_id and conversation_id and returns at most one eligible card for a fresh completed explicit typed study break. Reuse the Phase 35 exclusion checks and Phase 41 mode, pause, topic, focus and quiet policy. No unsolicited delivery in a new channel. Ignore an offer without penalty.

Test test_study.py and StudyTest. Include Unicode spans, arithmetic contradictions, changed versions, cross-owner receipt reuse, authority and stale grant, ignored and disputed offers, windows, missing sources, and mode holds. Keep existing quota and PDF isolation tests.

### B and C

B uses foreground-only, explicitly approved in-memory selections and no write API. C uses a fresh one-decision request and revalidated owner event spans. Pin the client and service contracts before each checkpoint. No editor execution or attribution of imported text.

### B · local selected code

ADA_DEBUG_SELECTION defaults off. GET /v1/scopes/{scope_id}/study/selection checks current owner, scope and session and returns version ada-selection-v1, scope_id, epoch and ttl_ms 15000. Renew while visible, close on failure or expiry. The server accepts no code, path, revision, editor instructions or commands. No new table. Limit a session to five minutes with the same session and epoch. Each reviewed selection is pinned by SHA-256 and line numbers. A change discards all previous questions. Android accepts a dedicated manual selection. Windows also supports a foreground, explicitly selected source file, under the Phase 42 NTFS handle boundary. A fresh user choice is needed to replace a revision. No background reads, extension of remote station access or execution.

Use test_selection.py and SelectionTest for code limits, disabled and wrong owner, simulated lock and token loss, changed files, hidden paths, sensitive content, listen-only, stop, expiry and refreshed selection.

### C · ada-debate-v1

ADA_DEBATE defaults off. On explicit request POST /study/evidence with conversation_id, timezone and optional search text for up to 16 recent eligible typed passages. POST /study/argument with a single decision, conversation_id, timezone, tradeoff (time, cost, reversibility), optional challenge and support spans returns objection, uncertainty, counterpoint and currently verified dated citations. Each span specifies version_id, start, end and content_hash. Return exact quote, date, timezone, request_id, scope of authorship and offsets. Do not accept owner text, dates or authorship in place of a span. Reopen by submitting that span to the same validation path. No new record of the decision or search. Never invoke inference, outside search or tools.

POST /study/withdraw with operation_id, review, expected_epoch, conversation_id and version_id excludes a disputed version from subsequent suggestions. Store only an encrypted debate_exclusion tombstone for the author source ID. The immutable original remains unchanged. Reject mismatched, superseded, imported, unreviewed, future or inaccessible sources. No fabricated quote when reference-free. Test test_argument.py and StudyTest. Catch invalid zone input as study_invalid across practice and debate.
