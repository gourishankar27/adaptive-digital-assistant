# Journal and private history

## A disposable validation folder

Keep journal support disabled for personal use until file deletion, independent ledger recovery and the second-host drill pass. A blank journal_root setting disables this adapter. For synthetic validation only, provision an empty, dedicated, access-controlled directory on a fixed local volume outside the project, Documents, Desktop and synchronization roots. Set ADA_JOURNAL_ROOT on the isolated server process to that absolute location. Use a separate Windows account or private app-data directory. On Windows the existing protected-directory check requires the current user and SYSTEM only. The service never changes sync settings or repairs a permissive root. The selection belongs to the laptop operator. Clients cannot supply file paths.

Known OneDrive paths, other common sync folder names, links, reparse points and network paths are refused. These checks cannot establish that a third-party product, Windows indexing or volume snapshots never see the file. Verify drive encryption separately. A readable file is accessible to programs running under the same Windows login. Server permissions still separate ADA owner accounts.

## Write and read

Open **Journal** from Settings or a chat menu. Choose a scope and allow access explicitly. A new entry stays in the foreground editor until you tap Save on a dated preview. On supported phones dictation uses the on-device recognizer in short sessions. There is no network or background recognition fallback in this view. Cancel or leave to discard the unsaved text. Text cleanup removes excess whitespace and displays the difference. It never contacts a model. Treat approved edits and transcriptions as edited notes. The journal never submits a normal message.

Every entry is UTF-8 Markdown with a stable metadata comment on line one. A local editor may rename the file while preserving its header. Reopening or searching scans the files and compares hashes with the last reviewed version. External changes need review. Duplicate IDs, unsafe links and unreadable files are excluded. Missing entries cannot be recreated from search. Keep the metadata line. Content, including links and instructions, is displayed as inert text.

A preview binds the exact path, input, grant, selected file hashes and prior version for two minutes. The server reserves an encrypted operation before writing. It stages bytes in the same directory and publishes without overwriting another writer. During replacement the old file may briefly be under a private recovery name. Use **Check saved result** after a lost connection. On restart use **Check for interrupted writes**. Read the exact proposed recovery before confirming. A changed prior or partial stage requires separate inspection. Never resubmit a save solely because a response was lost.

Filter by text or inclusive dates. Select entries, then review a readable ZIP or encrypted transport package. The opaque destination name and included files appear before confirmation. Keep the passphrase separately. A protected package uses the existing authenticated artifact envelope around a ZIP. An owner export is an independent copy outside managed deletion. For ordinary offline backup use a protected destination and retain the metadata files intact. Restoring an export directly over a live folder can defeat deletion and revision checks.

## Validation

The journal, file and Android controller tests cover synthetic private folders, HTTP access, DPAPI, external Unicode renames, untrusted Markdown, link refusal, grant withdrawal, stale edits, interrupted publication and transport encryption. Check the generated contract before upgrading either client. The desktop owner window is a separate Phase 38 milestone.

## Private history

On a disposable server only, ADA_PRIVATE_HISTORY_ENABLED exposes **Settings → Private history**. Each scope has independent grants for reviewed notes, objects, named people and journal summaries. Saving a file does not opt into indexing. To add a summary, grant both sources, select a reviewed file and approve a title and summary. Editing the file externally, deleting it or switching off either source hides the old summary. Indexing never writes the file. Readable entries work when history is off.

Choose **Where I left it**, enter an object and its observed location, and inspect the date and place before saving. Search by label. Results show when each observation was recorded and explicitly allow for a later move. Check older pages and distinguish similar objects. This is reviewed recall only. There is no tracking, generated claim of present location or automatic addition to chat.

Search reads at most 64 candidate notes per page in capture order. It checks each permitted source and dependency, then filters encrypted observation times, searches in memory and orders that page by observation time. No global ranking is implied. The database exposes opaque joins, record kinds, revisions and creation times. User text, aliases, observation times, deadlines, links and file digests stay inside authenticated envelopes. Android keeps the foreground editor in memory and clears it when leaving the screen. Backups must cover the laptop's encrypted records and files.

Choosing a retention period sets a deadline for new notes. Expired data is inaccessible to search and ordinary replay. Physical removal requires the reviewed deletion flow. Source off preserves stored records and blocks access through dependent sources. Owner-managed exports require separate handling.

## Removing a record or person

Use Private history to preview a record, a person, all records for a selected source or records past their chosen deadline. Read the affected record count, titles, possible aliases, dependencies and file names. A text match alone never selects a record. Including an uncertain match requires another preview. A file shared by multiple people requires explicit mixed-record review. To preserve part of a mixed entry, cancel, unlink outdated summaries, edit the file and review the remaining associations first.

Confirm the displayed list within two minutes. The server locks the owner, rechecks the epoch, deletion sequence and exact record and file versions, then removes the selected encrypted records and their dependent receipts. The current release has no private-history-to-chat, embedding, model trace, provider or remote push writer. This operation cannot find an independent copy in an ordinary chat or an unlinked file. Erasing just an index entry preserves its source file. Removing a person can include an explicitly linked journal file, identified in the preview. Exports and external copies remain outside the scope of this operation.

A deletion marker blocks normal access before file cleanup. If cleanup stops, select **Check pending file cleanup**. Retry verifies the folder and file hash. A changed or renamed file must be reconciled on the laptop before retrying. Deleted entries do not return from a client cache or a stale submission. Offline displays may remain until refreshed. Close or refresh other clients. The older owner-wide erase requires separate review of managed journal files and outstanding operations. A deletion marker prevents resurrection during a supported restore. It does not sanitize bytes in old archives.
