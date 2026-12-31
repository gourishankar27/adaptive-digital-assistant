# Private reviews

ADA_LIFE_ENABLED and ADA_PRIVATE_HISTORY_ENABLED are off by default. Enable both only on an isolated installation. In Settings → My history and people choose a scope and turn on private reviews. Each source still requires its own permission. The Windows owner client’s Review window uses the current chat scope. These views are private foreground tools. The chat transcript never receives their contents. The model receives records only when you tap to [write a recap](#a-written-recap).

## Before a meeting

1. In Private history enable People I named, add an explicit name and context, and check aliases before saving. Enable Reviewed notes separately.
2. In My history and people enter a name or alias. Choose the correct initial record by date and short ID. Even one match needs a selection. The Windows Review window limits its choice list to eight. Use the validation app for more matches.
3. Record confirmed conversations or unresolved commitments from that profile. Review before saving or marking a commitment resolved. A resolution links to the exact commitment and cannot refer to another person. This view shows one latest dated conversation and at most 24 open commitments. It makes no guess from an event, a song, an appointment or a message. It never creates a task.
4. Reopen for current data. Use Private history for the [reviewed erasure process](JOURNAL.md). A linked resolution is included when its parent goes. Deleting a resolution by itself reveals the previous commitment. Unlinked plain text can need manual review, including ambiguous aliases. No embeddings, automatically matched people, person reminders, contact-linked recordings or retained meeting cards are created. For an unrelated recording, check [Future you](PERSONAL.md) separately. A due invitation cannot play audio.

Private results already on another screen may remain visible until cleared. Close before sharing a display. Windows closes on lock and times out in two minutes. Android clears controller state when leaving this screen or losing the foreground. Review all dependent records and use a fresh ledger for recovery.

## Look back

Use My history and people → Report how I feel for an explicit 1–5 rating and your own words. Keep your scale consistent. Review personal reports under Private history → Reviewed notes. Erase a mistaken report with its dependencies, then submit a correction. In Look back select inclusive dates and a named IANA timezone, up to 366 days. Windows Review uses the same fields and comma-separated source names.

- Select notes, people, objects, projects or journal_index for reviewed personal records. Journal references require a reviewed index and a matching current file revision. Project figures represent overlapping windows. Never sum these into a productivity score.
- Select energy for unexpired direct energy reports and corrections. These are separate from the 1–5 feeling scale. Acoustic estimates have no vote. Select sleep, steps, heart or listening only after enabling those sources. A sensor interval belongs to its end day, with its reported offset preserved. The listening input is the local test player only. A recorded sleep interval does not establish a wake time.
- Select work for current unpinned, directly entered items dated by last update, and schedules for delivered current-generation reminders with active consent. These count records, not effort or attendance. Separate permission to view these records is the explicit selection on each query. There is no automatic background scan.

A search applies literal case-insensitive matching to the displayed label and first 480 characters. A matching day includes the other chosen sources for that day. Narrow the selections when needed. Compare by an exact self-rating. Conflicting reports remain visible in a normal search and those dates are omitted from rating comparisons. The date, class, record ID and revision identify each source. Shared timing is not a causal claim. Coverage describes the entire selected period before matching. Disabled sources are listed separately. The next page rechecks the snapshot. A stale page, invalid dates or excessive scope needs a fresh query. Bounds are 1,024 notes per source, 8,192 sensor rows per source and 4,096 eligible facts per request. No automatic index or secondary chat transcript is created.

## Recaps

Start in Look back. Choose seven consecutive dates for a week, or the first and last calendar dates of a month or year. Draft after selecting sources. Windows Review can read the same views. Source choices and dates drive the report, independently of search terms. A current period can include future days without observations. Partial coverage is explicit. Empty days are unknown.

The report counts dated records, groups the original evidence in blocks of at most seven days and lists missing days. It identifies the first and last recorded interval dates per month for sleep and listening. A sensor row alone cannot establish health, feelings or a life event. This list uses no model. The source snippets are excerpts of untrusted records. Android can show the dated cards, omit up to 64 records, restore an omission, or regenerate after editing the underlying records. Use search to see additional evidence beyond the featured items. Up to 24 records are featured for one week and up to two per week in longer views, starting with distinct sources.

Choose Save encrypted recap for a private definition, version binding and note links in the Phase 36 store. It contains no copied prose, pixels or sensor measurements. Every opening regenerates from the approved selection, checking effective access, dates, omitted IDs, source revisions and report digest. A change can invalidate the entire view. Delete unusable definitions through Saved reports → Review deletion. Removing a linked person or observation includes the report in the dependency review. Subsequent sensor changes invalidate the digest. These summaries never feed chat or read-aloud.

A separate export needs journal access and a safe local folder. Preview the exact text and destination. Confirmation within two minutes creates a new readable text file limited to 64 KiB. A collision fails. After an interrupted confirmation inspect the specified destination before trying again. Exported files, abandoned external copies and old archives require separate review. Use the managed ledger for restoration.

### A written recap

On Android, an open draft offers **Write a recap** when the server uses the ASU or Ollama model. Each tap sends up to 60 of the listed records to that model once, and it returns at most 10 sentences.

- Every sentence names its records. The server drops a sentence that cites a missing record, or that contains a name or number its records do not have. This check cannot catch every wrong statement, so compare each sentence with the records shown under it.
- Health, feelings, conflicts, beliefs, relationships and money are left out unless you turn on **Include health, feelings and other private topics** for that recap. Sensor and energy records and notes with a rating are then never sent. Other notes are sent, the model labels the topic of each sentence, and the server drops the private ones. A wrong label can still let one through.
- The screen counts the records used and the sentences left out. Other people appear only through what you wrote about them.
- The model runs outside any database transaction. Permission, dates and records are checked before and after it.
- Nothing is saved. Saving or exporting a recap still keeps only the list. The Windows app does not offer this.

## What works for me

Choose a date range, timezone, weekday or weekend group and a duration in minutes. The separate Compare sleep and ratings action uses only the sleep and reviewed note sources. Windows Experiments uses 420 minutes and weekdays. Neither is a recommended duration. Android can change both. Count only dates with one sleep interval ending on the date and one direct rating at or after its end. Exclude duplicate reports, split nights, unpaired days and any future dates. The window includes today if selected, even if it is still early.

Read the two sample sizes, missing-night count, raw dates and source IDs. A difference across at least three pairs on each side permits a routine suggestion. It cannot establish cause. Workload, time shifts, illness, changes in rating habits and data availability can alter this comparison. Dismiss it freely. No health assessment is made.

In Optional experiment, write a question, one small reversible change, the observable outcome and your stop rule. Set a baseline before the trial, the trial start and end, and a review date. The start must be today or later in the selected zone. The entire range can span up to 180 days between first and last dates. Review the full plan before accepting. You carry out the change. ADA never changes a goal, a service, a schedule, medication or a setting. No reminder is created.

Review a dated outcome as met, missed, unchanged or worse. Entering the same date again previews a correction. Unlogged days remain unknown. The log shows raw observations, denominators and when a review is due. Stop freezes the log immediately and leaves other records alone. Use a separate removal preview to erase it. Up to 32 retained trials per scope. Keep other people's information out of the question and plan. Person erasure can suggest name matches for review but cannot identify all unlinked references.
