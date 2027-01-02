# Optional Windows features

The authenticated server is authoritative. With an empty `ADA_FEATURES` it returns 404
for these resources and clients keep the existing navigation. Set a comma-separated list
of supported names from `ada.feature_catalog` in an isolated deployment. The synthetic
journey accepts `--features all` and expands it locally. A deployment rejects `all`,
unknown keys, duplicates and empty entries. Discovery does not grant permission.

## First use

1. The operator must expose the desired catalogue on the server and configure protected
   history, a provider and any optional workers. Only the server contacts the configured
   inference endpoint. With a remote endpoint, relevant messages, replies and selected
   context can leave the laptop for both answers and background work. Check your
   provider and space settings before entering personal material.
2. Start an ordinary chat with memory in a personal space. **Mind → ADA’s freedom**
   controls all spaces. **Choose one by one** keeps your per-space choices. Offered
   features without a previous choice start on, subject to their prerequisites.
   Desktop wake, weather, resume, the edge panel and Workshop require a separate
   choice. Standing permission to look up Wikipedia topics also requires explicit
   consent. Turning freedom on again preserves earlier refusals. A restore requires
   review. Running an action, changing files or contacting a service still needs
   its own authorization.
3. Open **More** under a reply for its sources and notes, a second look, feedback
   or a drawing. An extra can appear separately, including as text after voice.
   A reply that ends with a question leaves room for the owner to answer.
4. Open **Mind → What ADA did** to see the latest choices for that space. The
   encrypted source records distinguish holding back, permission to show something
   and a client acknowledging display. The diary reconstructs entries from records
   that are still valid. Removing their sources removes the corresponding history.
   Review an available undo before confirming it. Silence never counts as feedback.

## Space permissions and pause

Open Mind with Ctrl+K. Pick a space. Each permission applies only to that space.
The two pause controls apply across spaces. They leave requested chat, owner reminders,
manual deletion and recovery available. A device may decline an unsupported interaction.
The server verifies the current permission before accepting a result.

* `GET /v1/me/features` accepts an optional `scope_id`. It returns protocol 1,
  account epoch, settings revision, a personal settings home, pause states and the
  supported catalogue with prerequisite keys, requested and effective values, device
  hints and reason codes. The complete catalogue fits in one page. Discovery does
  not create a space. Start a normal chat in a new personal space if none exists.
* `PUT /v1/me/features` changes one feature. Supply a new UUID `operation_id`,
  `expected_revision`, `epoch`, `home_id`, `feature`, a Boolean `enabled` and
  `scope_id` for a space choice. Omit the scope for `pause_choices`,
  `pause_background` and `freedom`. The receipt contains the operation ID and resulting revision.
  Repeating exactly returns that receipt. Read current state after a timeout or
  conflict. Never derive the next setting from an old receipt.
* 401 means sign in again. 404 includes disabled or foreign resources. 409 means
  recheck the home, request identity, epoch or revision. 422 means invalid input.
  503 means protected storage is unavailable. Never fall back to plain settings.
* Settings, grants and receipts are encrypted with the existing history key.
  Restored permissions are inactive until reviewed. Clearing a permission stops
  future use. Erasure is a separate reviewed action.

Run `python scripts/check_windows_fixture.py --features all --output ../ada-features-01`
with the locked Python and Windows development environments. The off-screen desktop
uses a separate loopback service and synthetic content. No capabilities are enabled
in an installed profile.

## Moving settings and erasing records

To remove a settings home while other spaces have a grant record, first open another
personal space in Mind. Use the button naming the destination. Its PUT uses
`feature=settings_home`, `enabled=true`, the current home and the destination as
`scope_id`. It protects the same pauses and operation receipts under new record IDs.
Neither a shared group nor a project can be the destination. Space permissions and
personal content stay behind. Repeat the removal preview after a move.

Registered records keep their schema and maximum size in `ada.records.POLICIES`.
They reuse encrypted history, its epoch, erasure ledger and audited backup path.
The dependent types and versions in a reverse link are sealed. A missing dependency,
changed version, expired source, unsupported type or invalid link cannot confer access.
A chat or space preview includes counts of derived records and dependency links, and
confirmation is bound to their exact versions. Unknown records block space deletion.
Confirmation erases the selected records and dependent copies. Keeping an explicitly
reviewed quote uses the existing separate quote policy. Restored permissions are off.
Deleting the entire account still clears all content tables and increments its epoch.

## Optional context and generation

The normal `ada-baseline-v6` prompt and `ada-optional-v1` both accept bounded
context in an eligible ordinary conversation. No upgrade is necessary on v6.
The explicit upgrade remains available for older chats. It changes future turns only.
Other devices use the same conversation API. History and completed replay
keep their original prompts. A feature can be disabled without rewriting an audit record.

* GET and PUT `/v1/conversations/{conversation_id}/feature-prompt` return the conversation,
  prompt revision, owner epoch and whether the optional prompt is enabled. PUT supplies
  the UUID operation, epoch and expected conversation revision. Stale or busy conversations
  require a refresh. A write needs at least one opted-in feature for that space. The
  operation receipt follows the conversation when reviewed deletion removes the chat.
* Recent history and cited evidence have priority. Optional notes including the
  policy use at most 3,000 UTF-8 bytes within the original prompt ceiling. At most
  four relevant personal notes can cover corrections, views, interests, studies,
  open promises, plans, routines, customs and creations. See why the reply used
  them under **More**. Each item must fit with its source intact.
  Private and Incognito paths
  never request these additions. A revoked grant prevents the next contribution.
* The structured worker uses the configured server provider, releases its database lock
  before generation, then repeats the authorization check and source selection. A pause,
  stale input, timeout, invalid schema or unknown source prevents publication. Failed
  routes back off independently. Tests use an injected synthetic provider and mock
  transports. No client has provider access.

## One optional addition

An enrolled space coordinates questions, goal offers and new optional contributions
on the same completed request. A pending claim has at most 30 seconds. Authorization
is terminal even if the connection fails before display. The answer and replay are
unchanged. Explicit owner requests and scheduled reminders have independent contracts.

Mind lists the checks that ran, newest first, with one topic control per page for a
given opaque subject. Pausing a topic invalidates pending claims even if it is resumed.
An authorization without a render acknowledgement does not prove that the owner saw it.
Silence carries no feedback. Decision records have a 30-day ceiling. The server keeps
topic exclusions independently of that history. Excluded conversations never generate
personal observer entries. The authenticated history endpoints return no source text,
topic digest, rejected draft or provider diagnostics.

## Who said it, local time and goals

* **Said by** records source spans separately from the reply. A Windows edit keeps the origin
  of surviving characters, with Unicode scalar offsets. Older messages without a map have
  unknown origin. Only an original, individually attributed typed turn can earn a new
  coaching offer in an enrolled space.
* **Time** uses the zone reported by Windows unless you pick one. Settings shows
  which one applies. An explicit choice wins. Missing or invalid zones cannot
  justify a deadline. Existing chats keep their prompt revision.
* **Today** lets the owner enroll a planned goal, review boundaries and pause or erase
  coaching independently of the goal. Chat can present one optional suggestion after
  an eligible reply. Feedback can be corrected. A small step needs a separate task
  preview and confirmation. A pending hold survives restart as opaque identifiers.
  Mobile clients with no new Windows enrollment retain their previous path.

The integration fixture uses an injected writer and disposable accounts. A successful
journey measures presentation and state transitions. Provider quality requires a separate run.

## One background reading

When a structured provider is configured, one background worker can read a
completed exchange with a few earlier exchanges as context. The ordinary
answer finishes first. The reader needs the current owner, space, permission,
memory and attributable input. It checks exact typed or reviewed voice spans,
treats pasted material and earlier replies as untrusted and checks ADA’s promises
against her own answer. A held exchange produces no learning. A missed, interrupted
or malformed reading may leave no finding. Scripted fixtures do not measure model quality.

The model can propose a clear durable fact, correction, follow-up, routine, goal,
promise, shared custom, view, interest, idea or challenge. Permission and source
versions are checked again before publication. Clear direct facts can be saved
immediately and undone. Uncertain or sensitive facts should go to review or be
omitted. Classification can be wrong. Check the source and undo unwanted changes.
A finding about a goal or deadline never schedules a reminder by itself.

## Optional ideas

Enable Mind, Said by and Ideas in the same space. ADA may offer a short idea
grounded in the exchange or leave the reply alone. The reader can see recent
context. Repeated suggestions are filtered. **Good idea**, **Not now** and
**More** appear only with an idea. A challenge and an idea compete for the
same extra space. Neither can execute a command.

* Why now explains the source. Another idea is an explicit request and checks
  against earlier alternatives in the current exchange.
* Bad timing and Just answer quiet ideas for an hour. Not today lasts to midnight
  in a confirmed zone, otherwise 24 hours. Wrong suspends the topic for 30 days.
  A longer exclusion is available through the topic controls in Mind.
* Keep saves a separate encrypted draft for the shelf. Closing the view never
  implies feedback. Offers expire after five minutes. Approved feedback carries
  a protected method identifier and the chosen outcome. It expires after 30 days.

## A second look

With Said by and Honest friend enabled, open **More → Second look** on an
eligible reply. Describe a plan or belief in ordinary language. ADA can also
question her previous answer. A configured model can offer a reason, a different
approach and a limitation, or decline. An unsolicited challenge uses the one
available extra. An assessment provides no independent evidence and does not
rewrite the original reply.

A small English phrase detector in the Windows composer can display a static local
support message, including when disconnected. It cannot diagnose danger or contact
anyone. Its wording follows the listening and connection guidance from
[NIMH](https://www.nimh.nih.gov/health/publications/5-action-steps-to-help-someone-having-thoughts-of-suicide).
In an enrolled space, matching messages and responses retain normal authenticated
chat replay but have no evidence versions, learning snapshot or later model history.
The local message itself uses no model and saves no signals. The detector can
miss indirect wording or misunderstand a quotation.

## Desktop activity and notices

The tray and the two chat views project one current activity. Select the status
for a short explanation. Allow Status and Mind in a space to inspect a recorded
decision. No live work label survives cancellation or lease expiry. A recorded
model response is an assessment and can be absent.

Quiet notices groups answer receipts and due items. Only opaque identifiers,
an expiry and category are needed. Opening a card checks access and the original
destination. Dismiss closes the card only. Today still owns due items. Failure
to show a toast never marks a task done. The optional presentation check uses
[Windows notification state](https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shqueryusernotificationstate)
and a fresh mode reading. Permission to present is separate from a producer's
authority to make contact. The synthetic shell intercepts notifications.

## Answer details and check-up

Allow Status and Inspect answers in the relevant space. Why under a reply lists
labels supplied to the model, valid references in the reply and sources no
longer available. Matching a label cannot establish the truth of a statement.
Legacy replies can lack timing details. Detailed records expire after 30 days.

Settings → Check-up runs independent checks with a five-second deadline each.
Backup freshness requires an explicitly configured local absolute directory
in `ADA_FEATURE_BACKUP_ROOT`. Missing telemetry stays unknown. Test model sends
a fixed synthetic request to the configured provider only when selected.
A scripted response stays labeled synthetic. Copy report includes component and
status codes only. This check cannot repair settings or restart the service.

## Your move

Allow Status and Bring decisions together in a space. Today shows that space's
queue even when the regular work list shows every space. Choose a specific space
to change the queue. Local time follows the approved zone or the displayed UTC
fallback. Requests check the target again on open. The first view shows at most
12 rows and three per source. Use the overflow links for successive groups.

Tomorrow and Next week move a decision to local midnight one or seven days
ahead. The task, due time and requested reminders keep their original schedule.
Hide a suggestion to retire this version. Editing the underlying item makes it
eligible again. A generic dot indicates waiting decisions. Missing adapters and
incomplete results have separate labels. A connection item derives only from an
expired local grant. Renew access in the original account controls. No remote
credential check occurs here.

## Search

Ctrl+K opens search when available. Ctrl+5 opens Mind. Pick one permitted
space and use two to 100 characters. Commands and settings are local.
Each result checks access again when opened. The reading view fetches a
window of messages around the exact event. Escape returns to the original
draft. Selecting an option in the results takes you to its control.

The server checks ordinary conversations, current explicit memories,
tasks, goals, active reminders and reviewed journal files. Every additional
source must supply its own permission check and reading handler. The service
keeps no query history. The event scan is bounded at 50,000 records per search.
Partial results are labeled and an incomplete journal scan is discarded.

## Edge panel

Allow Status and Dock the active chat in Mind and enable the edge panel
in Settings. Choose the side and shortcut. The default combination is
Ctrl+Alt+E. Leave the listener idle while changing the active composer.
The main window, Quick Ask and the panel display the same draft. Optional
offers belong to the main view. Fold hides the text. Escape closes the panel.

The device remembers the side, monitor, shortcut and enable choice.
[Shortcut registration](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey) can fail on a collision.
[Work area placement](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowpos) avoids activation.
[Returning focus](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setforegroundwindow) depends on Windows.
[Display affinity](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity) is a capture mitigation with
platform limits. If the required request fails, the panel stays hidden.
The fixture simulates screen and capture outcomes only.

## Help and local changes

Press F1 on the active window, select ? on the title bar or find “Help for” with Ctrl+K. Help is packaged with the desktop. Choose a topic and Show me to open the relevant page. Escape returns to your previous control. Ask ADA about this makes an unsent draft from a fixed topic title when the message box is free. It cannot grant a permission.

Settings shows overrides, their default values and the current client and protocol compatibility. Release notes can be reopened after acknowledgment. Only the acknowledged edition is stored for this purpose. If a server feature is unknown to this build, check for an update before using its controls. An unavailable server cannot confirm a feature change.

## Reminders and promises

After enabling word origins, time and reminder review for the intended space, set the clock in Mind. Type a reminder request in ordinary chat with Use my memories on, or open Today → Review reminders for the selected creation space. Interpret fills out a proposed reminder. Check the wording, destination, local clock, frequency, repeats, expiry and actual occurrences before confirming. Ambiguous or missing times need a choice. An unavailable model leaves the manual editor usable.

A possible commitment appears only for a supported owner statement when outreach and optional choices permit it. No thanks closes that occurrence. Review as task keeps a link to the source when confirmed. To attach a time later, choose Remind on the task or goal. The existing work preview checks for a changed item. A task and a scheduled reminder have separate lifecycles.

A confirmed change uses the shared scheduling service. A pending operation survives a desktop restart with IDs only in the existing protected session. Check status reads the server receipt. Only clear a missing receipt after checking the destination manually. No change is automatically resubmitted. Disabling review leaves existing schedules in place. Cancel a reminder from Today with a separate confirmation. As on the phone, a scheduler preview is a retained operation receipt and cancelling a schedule does not erase its audit history.

## Dictation repairs

Enable word origins and word repairs in the chat space. Dictate a name, edit the spelling and choose I reviewed the dictated words before sending the message with memory on. For one nearby edit of up to three words, Chat offers a spelling and its neighboring word when available. Use spelling saves a scoped rule, Don’t suggest suppresses this pair and Skip keeps neither. Repetition alone never enables a rule.

Only fresh, completed dictation is eligible for replacement. Inspect the annotated name and choose Undo to recover what was heard. If a rule is ambiguous, the original stays in the draft and the disputed sentence is excluded from attribution. The listener asks for the latest scoped list with a short timeout. A failed read leaves the original text in place. In Memory choose one space, then Word repairs to review or remove an accepted or declined match. Rules are sealed with references to the reviewed source. Removing that source invalidates its rules. No audio accompanies a repair.

## Correct a misunderstanding

Enable word origins, decisions and correction reviews in Mind. With learning and memory in use, a recent typed correction that defines a term may offer a rule. Inspect the literal wording. Draft a corrected request puts the missing meaning back into an empty composer for review. Keep adds it to this space. Automatic acceptance of explicit definitions has its own switch. A failed extraction or a mere disagreement adds nothing. A direct request about tone gets its own chat preference preview.

Use Memory → Review meanings for the selected space. Pause, resume or remove a rule, rate it or undo the last rating. Three more misunderstandings than successes suspend it. Learning reset and source erasure invalidate the definitions. An eligible v6 or optional chat with memory on can use active definitions. A definition supplies context only. Prior answers and their saved prompts remain intact.

## Words in each project

Choose one space in Mind, enable its word origins, word repairs, decisions, correction reviews and dictionary. In that same space choose **Define term** in Chat or **Words** in Memory. Add a short definition, an optional heard form and a neighboring context word. Use Preview term and Confirm preview. Speech replacements apply to fresh dictation only. A short typed technical request with an unknown abbreviation may get one clarification after the answer. Skip dismisses it. The original draft stays yours.

Words lists the source and status of each entry. Use Review meanings or Word repairs for inferred entries. An explicitly entered project definition takes precedence over a personal definition. Personal definitions are created separately in the personal space that holds settings. They require sharing on there and in every receiving space. Sharing cannot promote a project selection or a file. Turn it off in the receiving space to stop using these terms there. Removing a definition cancels its use in a pending reply. Completed replies retain their snapshots.

Select manual entries and enter a new absolute local path ending in `.tsv`. Preview export shows each term and the exact destination. Confirm writes a **readable** UTF-8 file outside ADA, which other programs or folder synchronization may copy. Such copies are outside ADA's deletion controls. Existing files, network paths and Windows reparse points are rejected. Preview import accepts a file in the same format and shows all entries before saving. Version 1 has a header with five tab-separated values (`ADA Words v1`, `term`, `meaning`, `heard`, `context`) followed by four fields per row. Limits are 300 entries and 256 KiB. Correct duplicates, cycles or invalid fields and preview again. A failed import saves no entries.

## Forget, restore and erase

In Mind turn on memory recovery for a single space. The host must also have conversation deletion enabled with its recovery ledger available. In Memory, choose that space and **Forget this** on a fact. Read the impact and the 30-day policy before confirming. Hiding drops the fact from normal retrieval, the search index and future chat context. It can also hold back later turns that depended on that evidence. Your original messages and separately written notes retain their own words.

Use **Recently forgotten** to restore during the 30 days. A competing newer fact needs review first. Restore keeps the original effective dates. After the deadline the fact remains hidden even if cleanup has been delayed. The expiry job may erase only unchanged dependencies under the approved policy. Extra affected answers, correction chains and other unresolved links require review. **Erase now** lists affected turns and counts. An expired review or a new dependency requires another preview.

The server keeps a matching block for the original evidence and the normalized subject, predicate and value until you choose **Review release** and approve. A release permits new learning. It cannot restore an erased fact. An independent recovery ledger retains the content-free operation history needed to apply those choices to older backups.

### Memory changes

Enable Forget and What changed in one space. In Memory choose a day, or use Review this chat in a saved ordinary conversation. Changes begin with consent. For a year ADA can resolve the protected event references against surviving evidence, at 40 rows per page. The selected clock sets the day boundary. Missing clock settings use UTC. Each event records its author, effect and target version. Removing evidence also removes dependent records. Hidden facts and replaced revisions do not supply text.

Preview undo, review dependent counts, then confirm within five minutes. Undo of an unchanged new fact uses Recently forgotten and the same 30-day policy. An unchanged new definition, meaning, spelling or kept idea can instead be removed. Later revisions and dependent edits need their own review. Previous revisions are never recreated out of the change record. The counter-operation is recorded atomically. Completed answers keep their historical wording until their own removal.

### Source age

With Forget and Source age enabled in the selected space, use Memory → Source age to read the effective and source dates. Still true records an explicit dated endorsement. Use the existing supersede flow for a correction. Current conflicting values take precedence over recent confirmations. The thresholds are 14 days for plans and temporary mood, 90 for work, place or projects, 365 for preferences and 180 otherwise. Identity fields have no age cutoff.

Choose How do you know? on a saved reply, including an older one. An ordinary typed attribution question with memory enabled inspects the last settled reply. This opens a temporary citation view and does not send a second question. Only surviving cited evidence can be quoted. Historical claims are marked, document passages are untrusted, and an absent citation is shown as unavailable. Upgraded prompts may include a short caution on selected disputed or old facts inside the existing budget. The model's actual phrasing needs separate quality evaluation.

### Small repairs

Enable memory changes and Small repairs. Check memories examines one page of 100 active statements, with up to 400 related rows for comparison. Continue with Check next 100 after interruptions. The checkpoint includes the cutoff time, last claim, rule version and policy revision. Changes to evidence retire old findings. A scan may highlight a duplicate, incompatible current values, incomplete wording, an impossible date, a past plan, an unverified link, assistant-like wording or an uncertain identity. Distinct linked people remain distinct. Long or crowded slots may need separate inspection. A finding has no evidentiary weight.

Dismiss suppresses the same finding. Preview hiding a particular supported statement to remove it from recall and confirm the existing 30-day erase policy. What changed can undo a repair during that window. Any new conflicting statements block restoration. Shared sources, missing evidence and ambiguous identities require separate review. No automatic merge or rewrite runs. At most one repair suggestion is selected across spaces each UTC day for Today.

### Recall

Memory → Recall offers 12 pins per space with 400 UTF-8 bytes total, plus a separate lower-priority switch. An upgraded conversation can mark already selected current evidence as pinned. A pin cannot add evidence that retrieval excluded. Only explicit owner placement changes order in a brainstorm with a working semantic index. Direct and historical retrieval and the missing-index fallback retain their established order. Experimental learned ranking stays off.

Wake restores ordinary priority. Independently typed, supported owner statements can also wake a fact. A citation counts only when the user's own wording independently supports it. The receipt keeps references, with 180 days of history and a 100-use display ceiling. Enable connections separately to allow one attributed quotation on a suitable exploratory turn through the shared decision slot. No connection becomes part of the completed reply. Disable it or stop the topic in Mind.

## Review a quiet chat

Ordinary chats in an eligible space participate by default. Use the chat’s overnight review control to exclude one. This stops new collection and leaves approved facts intact. Automatic saving requires the corresponding effective space setting. Turn it off to review suggestions yourself.

Use **Memory → Memory review → Review next batch** after 30 quiet minutes. The server reads the oldest eligible source, validates attributable spans and advances an encrypted cursor with each successful result. An older exchange can precede the one you just sent. The same source cannot be saved twice by a later night pass. A brake defers automatic saves beyond 50 per UTC night. A failed pass can require manual release.

Review original quotes, accept or dismiss suggestions, or preview reversing one fact or a whole night. Later edits and individually accepted facts are protected from batch reversal. Reversal uses the same exclusion and 30-day recovery path as forgetting. Restoring a database still needs the newer deletion ledger. Records reference the original source and keep no extra transcript. Manual HTTP reviews retain the usual exclusive deletion interlock. A background review invalidated by deletion cannot commit. Clock scheduling and real-model calibration have separate evidence requirements.

## Check a memory

With forgetting, source age and recall checks enabled for a space, choose **Memory → Test recall**. Confirm the displayed fact, supporting quote and question. Mind → Memory checks shows 14 UTC nights. A correct answer needs the exact approved value and correct evidence label. This strict rule will reject some equivalent wording. Inspect a night to distinguish missing retrieval, selection, citation or answer support. A missing run, busy server or unavailable model leaves a gap. One failed attempt gets one retry. Two previous valid passes followed by two misses in a single night can surface one Today review. Retire the question to remove its checks while keeping the fact.

Each run uses the server's retrieval, prompt and streaming provider for a transient identity prompt with no conversation history. No evaluation answer is saved. Only a confirmed question and source bindings, stage results and idempotency metadata are kept. The view shows 14 days, using up to 90 days of results for consecutive valid passes. Retiring and adding another check frees one of the 24 active slots. Correcting or forgetting the underlying fact invalidates its question.

## Possible routines and goals

Enable local time with a zone, statement attribution, word repair, forgetting, change history, overnight review and patterns. Only newly attributed statements with a recorded zone and independently verified support can count. The shared reading and overnight work use the same source checks. Their offsets are retained against their sources and never become claims. Removing a source recalculates support. A separate activity switch includes eligible completed tasks and opted-in focus starts and study assessments.

Select the save space in Today, then **Possible routines**. One topic is available per local day across spaces. Similar explicit ambitions on two different days can qualify. Routines need three days and 60 percent of observed weekdays or weekends within a two-hour window in the same zone over 28 days. Missing days are unknown. With a routine, Yes opens the reminder editor with wording only. With a goal, Yes opens a preview and Confirm submits an ordinary reviewed goal. Not now defers a week. No suppresses that topic. A stale suggestion may be offered for shelving once after 30 days, then expires by 90 days without changing actual work.

## ADA owes you

Enable commitments with Mind, attribution and local time. Use Today → ADA owes you in the save space. The model can identify a commitment ADA made in a completed reply. Only a supported span from that reply can back the entry. Explicit time words are resolved with the local clock when possible. Other offers may have no exact deadline. An impossible offer can receive one separate correction on a suitable typed turn. The original answer is unchanged.

An offer and acceptance schedule nothing. To accept a reminder, review one delivery through the reminder editor. Its receipt is separate from evidence of delivery in the ADA inbox. A changed schedule invalidates the old proof. Cancel active reminders in their editor before retiring an offer. Retiring a commitment or removing the original conversation does not cancel independent work. A recall commitment needs a separately approved question, an explicit link and a later verified test result. Missing capability grants prevent verification. Follow-ups and study require their own providers.

## What I am trying

Enable local time, attribution, forgetting, change history and teaching experiments. Choose **How did this help?** on a completed, originally typed explanation, debugging or planning request with memory enabled. Rate one outcome per reply. Revisit that reply to change the rating. Exact task wording and a separately confirmed completion after the answer are required for progress. Only a real match is offered. A timing concern pauses that tactic for a day. Silence carries no weight.

Open **Mind → What I am trying** to start an experiment after feedback, a repair or a kept idea. The model chooses from remaining teaching methods for this context. Only an explicitly upgraded chat can receive the suggestion. At most one method per context, three per space. This never changes profile defaults. Review after six valid outcomes or 30 days. Keeping a habit requires three distinct tasks on three different local dates, with disputed accuracy resolved. Three failures retire a tactic. Withdraw feedback to recalculate. Discard, revise or Stop this ends use. Undo decision reopens review if a newer experiment has not replaced it. An opaque stop survives source removal. Method suggestions do not verify factual content.

## Positions

In an ordinary conversation with memory, describe what you observed and why it matters. ADA can develop a view from the exchange, study or a question she pursued. She keeps a reason, a confidence level and a history of changes. A repeated reason does not strengthen the same view. An opinion is never proof about the owner.

**Mind → Positions** shows the strongest contrary observation, dated changes, uncertainty and a possible check. The assessment uses only one original observation at a time. No stored view goes into evaluation as testimony. Distinct normalized grounds add or subtract a single step. Duplicate wording does not add strength. Similar statements with substantially different phrasing may still need manual withdrawal. Use **I see it differently** to examine a counter-test. Submit a fresh observation with the same proposition to reconsider. Withdraw reason recomputes the view. Drop this view removes its changes and prevents the same proposition from reappearing. These actions preserve source chats.

## Workshop cases

Enable Workshop in Mind for a space. Use **This went wrong** on an ordinary current-memory chat reply, then choose a fault. Or choose Workshop → Fictional cases → Author a case for an independent scenario. The test builder uses a closed set of fictional settings. Suggest a setting offers the model a list of permitted keys, never the original conversation. Only the fault type and setting are used to build new wording and a separate scoring key. Names, numbers and four-word overlaps are checked against the source. Check the entire example for accidental resemblance yourself. A draft expires after five minutes. Only approval saves it.

Run isolated case creates a temporary in-memory evidence table and supplies fictional cards to a structured, tool-free model call. Attempted effects fail the test and cannot execute. A pass here concerns the structured scenario only. Results are codes retained for up to 90 days. Retire removes a case and its runs. Removing a source conversation also retires derived cases. Review export shows the exact synthetic JSON and requires a new file path on a local drive. Exported copies are independent. No export includes a user, source, model or profile ID.

## Blind comparison

Workshop → Compare accepts a scenario number. Fixed evidence uses identical fictional cards. Rank evidence also applies ADA's history ranker to a synthetic candidate pool. Open brief uses four stages with an essay, a technical note and an irrelevant instruction. The second stage adds a correction, the third reverses document order and the fourth removes the familiar essay. One independent profile has a goal. Both sides use the same provider. Scores for support, originality, usefulness, timing and whether to keep the result are separate. Overall unmasks versions, provider, time, automatic checks and seed. A tie or Neither is valid. Interrupted pairs are not scored.

Use `python scripts/check_laptop_features.py --dataset independence --provider scripted` for the frozen 120-item control suite. Use `--dataset open-brief` for the eight isolated profile inputs. A configured run needs a separately authorized isolated provider. The CLI never loads a dotenv file. The scripted reference is an evaluator check only.

Use `--dataset feature-cases` with the same command to check 13 small production schema and evidence boundaries and three deterministic controls. F35 extracts literal commitments, F43 checks the lookup vocabulary and F45 uses a bounded drawing parameter. These last three checks make no model calls. Reports identify missing, invalid, unsupported and timed-out results separately. The independence report includes category sizes, failure IDs, abstentions, pressure pairs and descriptive Wilson intervals. Paired observations are dependent. Do not use these intervals to claim population performance or scripted results to assess model quality. The open brief report lists supported decision IDs only. Use the blind Workshop view for human assessment.

The optional observation records a non-sensitive goal and a measurable outcome. Days 1–2 observe current coaching. Days 3–5 compare approaches in shadow. Days 6–13 use alternating matched sessions. Day 14 summarizes the owner's marks. This is a self-report log. It does not switch the live coach, change saved goals or infer progress from silence. Timing needs ten ratings and is flagged above one in five mistimed contacts. Carryover and the sample of one limit interpretation. Remove an observation or comparison to erase it.

### Live three months

Open Workshop and choose Live three months. Try seed 81 twice to compare the replay digest, jobs, waits, contacts and per-kind rotation. This runs a scripted life in a fresh in-memory database. The only saved output in the originating space is the aggregate run and operation binding. The dated timeline is reconstructed from the selected scenario. A failed check names the first day and cause. Closing the panel removes the display. It does not undo a finished run.

For a command-line check, run `python scripts/live_months.py --scenario life-v1 --seed 81`. The six fault probes deliberately alter observations for the evaluator. They test detection, not live model quality. Repeat with a different seed. Only automated tests can exercise the separate migrated-database adapter.

### Overnight work

Enable the scheduler, the consolidation worker, `time_sense` and `background` on a single-worker installation. Check the automatic zone in Settings or set your own in Mind. Enable only the jobs you want for each space. Today → Background work shows the selected space, observation age, window and current lease or a reason for waiting. Refresh reads status. Pause affects optional work across spaces and survives restarts. Existing reminders, backups and direct chat remain available.

The two Windows launchers use one resource observer in the API process. It samples at 30-second intervals. Stale readings, clock changes, battery and low available memory or disk prevent new work. The established reflection checks still require temperature. A local Ollama inference also requires it. The scripted provider, remote generation and maintenance can tolerate absent optional GPU readings. A failed observer cannot grant capacity. The regular consolidation worker admits one new optional job every 30 seconds at most, after 20 quiet minutes from 1 to 6 am in the selected zone. Ten distinct checkpoints per owner and local night bound work across spaces. The worker rotates eligible spaces and jobs, with no catch-up outside that window. Passive status refreshes do not count as owner activity.

Eligible work includes expired records and forget requests with recovery support, inconsistency checks, approved night reading including patterns, approved recall tests, feedback-based teaching trials and view formation, curiosity, weekly review and fiction. A foreground operation interrupts inference. Source changes and lease expiry prevent publication. The operator can remove background from the installation manifest to disable new scheduled units. The older reflection grant remains independently configurable.

### Laptop memory

Enable `free_memory` on the server, allow it in Mind and open Laptop → Memory. The in-memory list covers ordinary apps on this Windows account and sorts their windows by private memory. Several windows can share one process and the same memory figure. App details and foreground identifiers never go to the server. The client skips uncertain identities, ADA and service hosts, Windows and security processes, terminals, builds, dialogs and missing private measurements. It uses [Windows private working set counters](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex2). Missing GPU measurements are labeled. An active render session suppresses selection conservatively. Unknown playback suppresses suggestions.

Protect here keeps an application out of selection on this laptop. Unpin reverses that choice. Allow suggestions lasts only while the panel is open and requires over 300 MiB and 15 minutes away from the foreground. Select up to ten apps, then Free up to inspect the exact windows. Only Confirm close can send a [normal close request](https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-close). It revalidates the session and each remaining target. The preview expires after 30 seconds. Resolve prompts yourself. A dialog, changed selection or ten-second timeout ends the batch. Check the system-wide change after five seconds. Other processes can reduce free memory during that time.

### Resting the shared voice

Enable step_aside per space. Laptop or the tray opens I'm busy. Choose an hour, the next 6 pm in the configured owner zone or an indefinite pause. Release removes only that pause. Other grants can still hold the single worker. The foreground sampler compares the same external full-screen window before and after two valid per-process GPU engine readings. It sends only the resulting percentage or no hint. A hint lapses in 40 seconds. Windows profile proof assumes the host and WPF run under the same Windows user.

The host checks resources every 15 seconds. Two low readings, a confirmed full-screen load above 50%, an explicit hold or 30 minutes of voice inactivity on battery defers admission and lets active sound drain. Recovery after release needs three healthy samples, AC, free RAM and at least the startup CUDA reservation plus 1 GiB free VRAM (2253 MiB estimated residency until observed). Repeated releases in a day double the five-minute cooldown up to two hours. This is a resource estimate. It does not measure peak inference demand. A missing sensor cannot authorize a load. The model worker reports a private startup frame, never relayed to consumers. No setting change, named-process termination or automatic recovery playback occurs.

### Prepare speech on demand

Enable voice_ready in Mind. With automatic reading on, opening the client or typing can anticipate a reply. Pressing the microphone can also prepare when spoken answers are enabled. The on-screen answer never waits for startup. Windows expires its preparation cache after five minutes. A quiet tray only discards stale state. A manual speech request can prepare an installed voice, and turning Breeze off always wins.

Server preparation is single flight. Loading and ready-idle clocks differ. Successful preparation does not extend a running worker's idle deadline. Actual speech renews it. Under contention, the existing authenticated phone and desktop routes can wait up to 2.45 seconds for an enabled owner, rechecking the exact grant before starting. The wait list holds only positions. A session replacement, queue expiry, disconnected caller or pressure hold must not produce unexpected speech. Do not replay speech after partial playback.

### Nightly backups

The backup task is optional and independent of the in-app diagnostic grant. Use the existing protected host profile with an enrolled current-user key and independently maintained deletion floor. Select a direct, protected Windows folder, a separate journal folder and an optional separate protected local copy destination. Keep recovery-key enrollment and portable recovery material separate. The Python environment must already be able to import ADA. The container must match the configured loopback-only PostgreSQL port and database. The current rehearsal targets the locally available postgres:17 image without pulling. An unavailable or incompatible local image is a failed drill, never permission to rotate.

* Preview scripts/install-nightly-backup.ps1 with Folder, Journal, Database, Container and optionally CopyTo. The default only displays the definition. The script takes no secret. Use its explicit Install action only after independent key and ledger setup. The daily 02:30 task runs at limited privilege in the signed-in owner session and catches up when available. Remove only unregisters this installation's task. Neither action is part of the test run.
* The Python dry-run action reads protected status only. The nightly action uses backup.lock. After 20 hours it creates a fresh encrypted database and managed files, writes the companion ledger and verifies the entire set against the independent erasure floor. The first and then each weekly drill requires a newly created throwaway database. Failure to open the second destination leaves local success visible.
* Rotation additionally requires ApproveRetention on the task or --approve-retention on the command. It selects the newest generation on each of the last seven represented UTC dates and in each of the last four represented ISO weeks, once per generation. The Windows-protected inventory binds directories to volume and file identity. Unknown files and manual backups stay outside rotation. An interrupted retirement leaves any .retiring files for inspection. Do not delete them or reset the protected inventory to silence a failure. Review locks and verify the latest complete sets before retrying.
* Set the server's feature_backup_root to this protected folder and enable status, trace and backup_state for Check-up. Only times, counts and fixed codes may appear. A mirror is a copy of the encrypted set. A real restore still requires a separately recovered key and a trusted current deletion floor. A local copy alone cannot guarantee recovery from loss of the laptop.

### Documents and reviewed public research

Enable documents in a single space from Mind. Documents shows the shared account limits, accepts one direct local file per review and checks the original hash and upload receipt. A missing receipt can be checked by upload ID before retrying. An uncertain connection across a lock or restart loses the in-memory selection. Check My files before picking it again. A version consumes one of 100 slots and counts against 10 MiB. The per-upload ceiling is 256 KiB. A separately installed text PDF parser is restricted to 16 pages. Markup and links render as text.

The selected passage can answer one question on the configured model route with no other calls. ADA verifies the quoted substring against the immutable current version and rechecks scope, timestamps and consent. This checks attribution, not whether the interpretation is right. Removal uses the existing server review for every version, exact row counts and blockers. A valid removal may cancel an active reading. If the server is draining, confirm again after it finishes. The local original remains unchanged.

Choose an ordinary conversation in this space for research. Enter a question, then separately enter the exact public terms or a permitted address. A pending review is local until approved. One GET per approval, no automatic redirects. Treat unknown results as uncertain. Reload the run rather than repeating effects. Saving a completed answer as untrusted imported text has its own confirmation. An offline test may preview and decline. It cannot fetch.

### Life reviews

With `life` available, enable reviews for one space in Mind. The existing server must independently offer the desired modules. Journal → Recaps uses the life and private history settings. Pick a week or calendar month and sources, omit individual records, or generate temporary wording if the writer is offered. The saved selection is tied to the source snapshot. Look under Recaps for its removal preview. Journal → Bedtime can skip the report, exercise and sleep data. A disconnected client can still close the day locally.

Mind → My study cards uses separate study access. In Documents, open a current passage, select Study this passage, then hide one exact answer or review a proposed question. Practice uses standard Tab, Space and Enter keys. A replaced source becomes inactive. Debate withdrawals affect only the selected chat's debate evidence. Mind → Habit comparisons uses reviewed ratings and existing sleep imports where available. Trial results are observations. Sensor history reads existing records without enabling collection. No new mobile fields, schema or direct provider access are required.

### Original questions

Enable `said_by` and `curiosity_open` in Mind. Things I am curious about shows topic state, the last offered time, and the existing question policy. Its global controls disclose the effects on drafts and schedules. A new typed observation can lead to a question, a private topic or silence. A weekly background opportunity can consider unfamiliar subjects without sending anything. More multiplies by 1.5 and Less halves the weight. Pin protects a topic from retirement. Quiet overrides a pin and suppresses matching topics across devices. Topic matching uses normalized concepts, lexical overlap, and a small set of equivalents. Novel paraphrases still need language evaluation. No skipped question is rated.

### Study desk

Enable Documents and `self_study` in Mind. Select current versions in Study desk. Leaving the topic blank gives ADA a choice of subject. Each Run next step consumes one leased unit and commits exactly one step. An optional background grant allows work within the shared night window. Prediction includes up to two previous gap checks, with none for the first reading. Reading records one short passage and separate interpretation. Three independent exact gap keys measure recall of source wording, a narrower task than understanding. Unscorable excerpts remain incomplete. Failed exams wait 1, 3, 7 and then 16 days. Pause, revise, review direction or erase the plan independently. The last 32 supported notes are shown. An explicit technical argument in an exact excerpt may be offered for Positions. The interpretation cannot serve as evidence.

### Books

Enable Documents and Books for a space. Select Import book for local UTF-8 text, Markdown or an unprotected text-only EPUB. Review the chapter order, byte offsets and capacity. Confirming imports the projected text through the regular document service. The original archive stays on disk. Every uploaded part counts toward the same 100 uploads and 10 MiB total as individual files. Each part stays below 200 KiB. The importer recognizes level-one and level-two Markdown headings and plain Chapter headings. Without headings the entire text forms one chapter. Check the preview before committing.

The supported subset follows [EPUB package and spine order](https://www.w3.org/TR/epub-33/), skipping auxiliary spine entries. It accepts XHTML with a local manifest, rejects active content, encrypted or mixed-media packages and external references, and never renders markup. It uses [prohibited DTD processing](https://learn.microsoft.com/en-us/dotnet/api/system.xml.xmlreadersettings.dtdprocessing), no resolver, at most 512 entries, 100 to 1 compression and 20 MiB total [expanded length](https://learn.microsoft.com/en-us/dotnet/api/system.io.compression.ziparchiveentry.length) with checked reads and checksums. Convert an unsupported edition to local plain text if appropriate.

If interrupted, open Books, select the partial edition and choose Resume book with the identical original file. Check the receipt before retrying. Only unconfirmed parts need processing. After publication only chapter one is available. Front matter is retained outside study. Advance one chapter at a time. Ask about a name or term, open Verify passage and check the exact words. Speaker, attribution, observations, corrections and interpretations are model judgments. Replacing a part makes the edition stale. Review book removal lists all uploaded parts, versions and affected records together. Empty reservations can be discarded separately. The original file remains yours.

### Competing explanations

Enable Notebook in Mind. Type a question or choose Open in notebook on a verified study note. ADA proposes two or three rival explanations for a measurable outcome. Review conditions, stop rule, intervals and timestamp before recording any value. No action, code or hardware command runs. Classify a new direct measurement or a simulation and give the run a unique name. Use Link a copy for a summary, reference or quotation. The server resolves the original report and never counts the copies, a simulation or the model prediction as new observations. Matching labels ignore case and spacing. Distinct names for the same real-world run need your correction.

Withdraw a source to keep its audit trail and recompute counts. Enter a corrected value as a new result. Choose Change conditions for a new version. One interval can fit, all can miss, results can conflict, or evidence can remain insufficient. If independent self-study and scheduled work are independently permitted, ADA can open a notebook from a current approved measurement up to once a week. Remove an investigation to erase all its versions and linked effects. Disable Notebook to halt optional work. Existing predictions remain readable during model outages.

### Study lookup

Enable Documents, time awareness and Study lookup. Confirm a local zone and open a regular conversation in that space. Documents → Study lookup and Notebook → Review a public lookup open the same private review. Choose one exact general topic. ADA uses a finite technical vocabulary so unknown names, addresses, numbers and novel phrases cannot enter this optional channel. If a suggestion does not fit, edit or decline it. No opens a local alternative. The older owner-initiated Public research flow still has its own exact previews.

The [Wikimedia usage guidelines](https://foundation.wikimedia.org/wiki/Policy:Wikimedia_Foundation_API_Usage_Guidelines) and [API etiquette](https://www.mediawiki.org/wiki/API:Etiquette) inform the existing destination controls, identifiable user agent, operator contact and rate handling. Only en.wikipedia.org search is eligible here. An isolated broker and registered operator contact are required. The destination receives approved terms and network metadata. A snippet remains untrusted. Following a link or saving an imported note needs separate review. Use Public research history for receipts or uncertain outcomes.

Optional project consent applies only to current study notes in the project. Choose up to eight listed topics and a budget from one to ten. For seven days you may select a preapproved subject in Study desk without a second preview. No automated background export runs. The owner's ten optional attempts per local day include failures and retries across spaces. A smaller project budget further restricts the standing route. Revoke in Study lookup. This cannot undo a previous public transmission.

### Follow-ups

Enable time, authorship and quiet notices in a regular space. Check the time zone. When you mention a future event, the model can identify its date words. An unresolved date does not authorize a guessed deadline. Choose Follow-ups in Today to see or retire a dated plan or check-in. A mode change preview affects all devices. For automatic delivery keep the desktop window active, opt into notifications and enable outreach in Home or Work. The invitation is neutral and expires after 90 seconds. Only Yes opens the subject. Dismissing has no training effect. Later waits three hours. Two explicit declines from the initial weight rest a category for two weeks. Stop and resume skip accumulated items.

Simple first-person dated events and explicit requests are supported in English. Unknown dates and ambiguous clocks get no automatic invitation. Editing a linked plan invalidates the invitation. Choose the revised plan again. The neutral home voice additionally needs both speech switches and a current private-route acknowledgment. Leaving the window clears the acknowledgment. No raw audio or keystrokes enter this check. [Last-input age](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getlastinputinfo) is local to a session. [Audio session status](https://learn.microsoft.com/en-us/windows/win32/api/audiopolicy/nf-audiopolicy-iaudiosessioncontrol-getstate) suppresses invitations during active streams. These signals cannot establish room privacy or detect a silent meeting. If in doubt use Public or Focus.

### Days

After enabling time and authorship in a normal space, set a zone, opt into Days and open Journal → Days. Today shows a live list. Select an original for the owner span, dated goal, completion or reviewed entry. The page samples across busy days and reports sampling. Journal bodies stay out of the model packet. An eligible background window after 03:00 can select from yesterday. With fewer than three usable items or an unavailable model, a factual list remains. No empty day is invented.

The writer chooses exact supported lines. This conservative first version prevents names, feelings and numbers from being embellished. Proposals expire after ten minutes. Edit day records separate owner text that wins over a rewrite. If the support changes, review the remaining lines and save your text again before exporting. Generated selections are keyed handles. The current sources are checked again at every read, including on return from a different time zone. Removed days remain suppressed. Day removal has its own confirmation and recovery fence. A separately confirmed journal file is an independent readable copy. Creating one requires journal consent and a second exact file confirmation. It cannot feed the diary or the automatic journal index.

### Shelf

Enable Shelf for a space in Mind. Start with a blank page, enter a constraint, or select an approved passage. The editor can return nothing. Kept chat ideas appear when both grants apply. Review the invented elements and any quoted source, try another audience, give feedback or put the work away. Six editions per piece and 200 pieces per space bound the review. Removal previews affected records. Confirmed text and clipboard exports leave ADA's control.

Autonomous drafting needs the idle worker as well. It can try a blank brief once per 48 hours across spaces. A related optional mention competes for the single presentation slot. Fiction can contain names, numbers and first-person dialogue. It stays separate from facts about the owner. Drafts never become evidence. The duplicate filter uses concept normalization and text similarity. It can miss distant paraphrases and reject legitimate names. A passing fixture cannot establish originality or quality.

### Draw example

Enable drawings in Mind and choose Draw on a completed ordinary answer with memory, an accessible study note or a shelf edition. For a picture, ADA can suggest a bounded set of shapes, lines, colors and short labels. The app renders those instructions locally without loading web content or generated code. For a plot, the solid line is the reference. Use arrow keys, Page Up, Page Down or a click on the slider to change the dashed curve. The delay plot uses milliseconds. The others show one second of normalized output at a selected level in parts per thousand. Values are hypothetical. There is no attachment format for real measurements, custom commands, external resources or user-supplied points.

Review text stays readable without the chart. Keep stores only the named comparison and slider value with a protected reference. It replaces that source's earlier example if you choose Replace. Removal leaves the source intact. Copy and PNG export show a separate static review. External copies are outside ADA's deletion boundary.

### Shared customs

In a normal conversation with memory, describe a joke or name you want to share. Review the exact phrase under **Mind → Shared customs**. A configured model can recognize ordinary wording. Quoted and generated words cannot establish a custom. A model may pass over a playful moment. Only explicit feedback establishes a welcome.

Retire removes the phrase and timing, leaves the original chat and records opaque exclusions for that topic and normalized phrase in this space. Topic families cover related wording such as build and compile. ADA cannot draft synonyms. These filters are conservative English heuristics. They cannot infer the intent of arbitrary paraphrases or detect all disguised references to other people. Use impersonal lines only.

### What changed my mind

Set a zone and enable weekly review in Mind. The week ends at the start of the chosen local day, initially Sunday. Only the latest closed interval can be written. The first publication pins its dates and zone. A change of weekday cannot produce two reports for one ISO due week. A missed week never queues extra messages. The idle worker may select a page once. Refresh is explicit and retains up to eight editions.

The model receives a sample of up to sixteen short descriptions of outcomes, never the creative text, document passage, diary or private chat. It may select up to five verbatim supported lines or none. Review cause rechecks the corresponding source and shows its date and revision as read-only information. Removed or changed records no longer support the original line. A weekly page holds opaque selection handles, no copy of the source. Removing the page suppresses that week. The most recent 104 pages appear in navigation.

### Continue an incomplete turn

Enable Word origins and the talk flow option for this space. If a second clause fits
an unfinished turn, choose **Join my thought** within 20 seconds of starting it.
The editor restores both clauses only after the server confirms the first attempt
stopped before displaying any answer. Review and send once. An action, retry,
timeout or visible answer leaves the new words separate. No history is rewritten.
Silence and fillers leave the draft alone. On an upgraded prompt a repeated long
explanation may guide the next answer. Code, quotations and deliberate repeats
are exempt. Turn off talk flow to remove that guidance and the join control.

### Interrupt an answer

Enable Continuous drafts and sentence resume after talk flow. Press the microphone
to interrupt a reading and dictate, or **Continue my thought** to put the last
eligible question back in an empty editor. A pending action, new draft or earlier
receipt stays separate. Choose **Go on reading** to start at the interrupted
sentence after ADA verifies the answer again. Switching chats or locking clears the
checkpoint. A highly similar question within a minute needs **Send separately**.

Standard dictation finishes after five quiet seconds. Turn on **Continuous draft**
to keep recording through long pauses until a second press, five minutes or the text
limit. Wait for Recording before speaking. The microphone is never opened to listen
for an interruption. Another player's audio isn't controlled.

For a supervised check use a fictional answer. Interrupt in the first, middle and
last sentence on both speakers and a Bluetooth headset. Time audible silence from
the button press, targeting 200 ms. Say two clauses with a 15 second pause, finish,
check both ends and discard. Disconnect the headset, retry, and lock with an empty
test profile. Verify input releases and no second request or reminder appears.

### Check my microphone

After enabling microphone checks, go to Settings → Check-up · voice input.
Select an input and optionally use the reference sentence. **Start input check**
opens that device for seven seconds. Wait for Ready, pause briefly, then speak.
The first-word measurement includes waiting for speech and the first decode
attempt at two seconds. The 10th percentile of frame levels estimates background.
A clipped fraction above 0.5%, a peak below 0.8% or an incomplete buffer is a
diagnostic clue. The report cannot identify which microphone you intended.
Timing and thresholds are calibrated against synthetic defects.

Only **Use this input for dictation** saves a device digest. Windows default clears
it. A disconnected or ambiguous device needs another selection. No audio,
recognized words or diagnostic measurements enter the profile, chat, check-up
report or server. The existing pinned decoder may verify its own installation.
Stop and clear, changing pages, hiding the window, suspending, locking and
withdrawing access release the check. Test the permission-denied, unplugged,
busy and muted cases with an owner present. Device APIs use Microsoft's
[waveInOpen](https://learn.microsoft.com/en-us/windows/win32/api/mmeapi/nf-mmeapi-waveinopen)
and [input capabilities](https://learn.microsoft.com/en-us/windows/win32/api/mmeapi/ns-mmeapi-waveincapsw).

### Wake by voice on Windows

Enable the separate wake permission for the space in Mind. Select an existing
ordinary chat with an empty editor in that space. In **Laptop → Wake by voice**
choose **Arm for this session**. No armed preference survives lock, sign-out or
restart. The window and tray show capture. Either can turn it off or pause for
one hour. Changing input, a call, other playback, a protected conversation,
battery operation, stale presence, a busy PC, focus, Public mode or quiet hours
can pause capture. If an essential signal cannot be verified, capture stays off.
Verify microphone privacy, current power, the pinned input pack, mode and space
if arming is unavailable. Never use the phrase as a login.

Try Hey Ada or Hello Ada. A local speech gate keeps at most two seconds of
pre-roll and allows at most 16 decoder calls per minute of listening. A likely
greeting can get a slower second pass. A match permits a bounded continuation
of up to 13 seconds. The combined recognition goes into the editor as unchecked
speech. Older messages stay untouched. Nothing is submitted by a wake.
Three triggers in two minutes pause the detector. Windows audio activity is
checked through [Core Audio session identifiers](https://learn.microsoft.com/en-us/windows/win32/api/audiopolicy/nf-audiopolicy-iaudiosessioncontrol2-getprocessid).

For an optional hands-free send after review, turn off memories and read aloud
first. Enable the separate option before arming. Only simple public-topic
questions from the built-in set qualify, for example a question about gravity.
Choose **Reviewed · send by voice**, then say the one-time phrase shown on the
unlocked foreground window. A mismatch, changed draft or lost permission
does nothing. This path never confirms a reminder, tool or private answer.

#### Verification

The offline WakeBenchmark fixture requires an isolated directory named
`synthetic-parakeet` containing copies of only the seven pinned assets. Set
`ADA_SYNTHETIC_WAKE` to its full path only for the filtered Windows test.
The output file benchmark.txt must be new. The fixture synthesizes into
memory with two installed Windows voices. It checks positives, confusables,
and eight hours of generated noise at accelerated sample speed. It reports
processor time divided by represented audio duration and logical processors.
This measures synthetic audio processing, excluding the shell and physical
device. It cannot establish performance on an owner's pronunciation or TV.

With separate permission check actual onset, joined commands, a normal and
fast greeting near each microphone, TV and playback negatives, mains versus
battery, suspend and lock. Record actual CPU and false activations over a
supervised period separately. End with wake off and an empty test draft.

### Direct Windows commands and timers

Enable direct commands in Mind for the chat space. Type or deliberately submit a
dictated request in ordinary Chat. Text from a paste, suggestion, restored reply,
quoted passage or wake draft cannot invoke the router. An ambiguous sentence
remains chat. Recognized commands stay out of chat evidence. Only an explicitly
confirmed personal note creates a new source through the existing notes API.

- Try **open Today**, **show memories**, **search for cameras**, **read aloud**,
  **stop speaking**, **I'm busy**, **what time is it** or **today's date**.
- Try **work mode**, **focus for 25 minutes**, **quiet mode** or **note check the lens**.
  Confirm the shared change. The desktop reads the resulting mode back.
- Try **Start a 5 minute timer called tea**, **how long left**, **cancel the timer** or
  **timer at quarter past six**. A new timer starts immediately with undo.
  Times without AM or PM use 24-hour time.
  Timer deadlines use elapsed time until the process exits. After restart they use
  the UTC deadline capped at the original duration. A crossed deadline is consumed
  before the generic alert. A crash in between can lose an alert, without repeating it.
  Checking pauses while locked, disconnected, opted out or using another space.
  It resumes when that space is active. The nearest timer also appears in the edge panel.
- Try **play**, **next**, **previous**, **turn it up**, **set the volume to 40 percent**,
  **what's playing**, **show position**, **go back thirty seconds**, **pause music**,
  **volume 30**, **mute**, **stop music in ten minutes** or **stop after this item**.
  Pick a specific displayed player and confirm. Sleep pauses require the same live
  session and recording. Changing items or restarting can invalidate the scheduled
  effect. A system volume change affects all apps on that output. No keystroke fallback,
  silent unmute or restoration overrides subsequent changes.

The local vault uses [Windows user data protection](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
with separate server, owner, purpose and space bindings. A corrupted record is
unavailable. Tests use an isolated profile. Media support depends on observable
[Windows media sessions](https://learn.microsoft.com/en-us/uwp/api/windows.media.control.globalsystemmediatransportcontrolssessionmanager?view=winrt-26100)
and [endpoint volume](https://learn.microsoft.com/en-us/windows/win32/api/endpointvolume/nn-endpointvolume-iaudioendpointvolume).
To verify a real player, authorize a specific local test recording and output.
Check player identity before controlling it. Switch tracks during a preview,
change the volume manually before confirming, and verify that both stale changes
are refused. Restore the original output manually after testing.

### Weather for a chosen town

For personal use, enable Weather in Mind and look up a town in Settings. Only the
entered town and fixed response options go to [Open-Meteo geocoding](https://open-meteo.com/en/docs/geocoding-api).
Select the right region and confirm units and an umbrella threshold. Today → Check
weather or a direct question like **Will it rain tomorrow?** requests seven days
from [Open-Meteo](https://open-meteo.com/en/docs). The request includes one-decimal
coordinates, time zone, units and daily fields. The provider sees your network
address. Neither request includes account, phone location, or conversation data.

The protected Windows cache uses the selected town's local calendar and expires
after 30 minutes. A stale same-day estimate is marked. Yesterday's numbers are
withheld. The umbrella threshold uses maximum daily precipitation probability.
The jacket suggestion uses a low of 15 °C or 59 °F. These are convenience hints.
Forget town or disable Weather to cancel work and remove the saved choice and cache.
The client limits calls to 6/minute, 30/hour and 120/day per process and respects
provider backoff. These controls do not aggregate other clients on the same network.

Weather by Open-Meteo, locations based on GeoNames, under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). ADA formats the data
and adds the two threshold suggestions. The [free service terms](https://open-meteo.com/en/terms)
are for non-commercial use. Commercial distribution requires a separate review.

## Local recordings

Enable commands and music for one space. Under Laptop → Local recordings choose and
confirm one local folder. Up to 2,000 supported files from the first 10,000 files
and eight levels of subfolders are indexed. Folders supply playlist names. Reindex
after editing tags. The protected catalog belongs to this Windows user, server,
owner and space. Removing it leaves the originals alone.

Try “play title by artist”, “play something calm”, “play playlist Study” or
“the other one” in ordinary Chat. Review the recording or queue before playback.
The optional interpretation button sends only the description to ADA's configured
model and cannot operate the player. No automatic search follows a miss. Metadata
can be wrong. The Windows player checks the file and observes position advance
within eight seconds. Starting speech pauses ADA's own audio. Use resume explicitly.
Stop after this item ends a local queue at its actual boundary. Other players only
support an approximate timer when they expose enough information.

The separate browser search needs no API key. Optional [YouTube metadata
search](https://developers.google.com/youtube/v3/docs/search/list) requires an
owner-configured restricted key, protected with Windows user credentials. Review
the exact query each time. External services see that query and the browser may
already be signed in. Results are temporary. Opening a link is never proof of
playback. The local budget charges each request before use, up to 90 per project
and day in this profile, Pacific time. Check actual [project quota](https://developers.google.com/youtube/v3/determine_quota_cost)
and [provider policies](https://developers.google.com/youtube/terms/developer-policies)
before activation or distribution. Remove the key locally and revoke it at the
provider when appropriate. No audio is obtained through this API.

## Remember my place

Enable resume as well as local recordings. In Laptop → Remember my place, choose
Remember ADA local. Only this player identifies an approved file and its revision
without guessing about private browsing. Generic Windows sessions and external
metadata are excluded. No title, position or filename goes to the server. Grants
are checked over authenticated HTTP.

During eligible playback the ten-second sampler updates a protected local list.
A recording must exceed ten minutes and have a reliable position. At most 200
entries remain visible. Age is checked on access, with entries reaching 90 days
or dated in the future trimmed from storage. No cleanup job runs while ADA is closed.
Select a saved minute and confirm resume. ADA can reopen an unchanged approved
file if her player is empty. Success requires a readback within two seconds.
Otherwise use the displayed time. A different active item is never replaced.

Forget one position, clear the list, or disable and clear. Deleting suppresses
collection for that same active item until it restarts. Removing the approved
folder or revoking this permission also clears positions on this PC. A corrupt
list must be reset. The cache belongs to the current Windows user, server, ADA
owner and space and does not travel with an ADA backup.

## Routines

Enable commands and routines. In Laptop → New routine, pick a name, then use
Start a draft. The name also works as a direct Chat phrase. Add up to eight
alternatives. Choose the type for each step and enter a value where needed.
“Study session” could open the enrolled workspace, wait one second and show
this space's memories. Save stores the reviewed list on this Windows profile.
Try it starts a new receipt. Each step needs a click. Stop routine, change pages
or lock to interrupt. A phrase opens a review and never executes the list.

- Up to 50 routines, 20 steps apiece. Time and date, mode and focus reuse direct
  command parsing. Focus changes the shared setting for 1–180 minutes. Waits
  accept 1–600 seconds. Speech is a separate explicit aloud action.
- A standalone question sends only that question to the configured model. Its
  answer is display only. Memory displays current active claims in this space.
  Suggest steps sends the draft sentence separately. Replace empty destinations
  and review the old and proposed step before saving.
- Choose an enrolled app uses the existing Windows station. Only Calculator
  and the helper's approved workspace are eligible. The helper pins the
  executable or checks the workspace snapshot, paths and grant. It may require
  another approval. Enrollment expiry requires replacing the step. No script,
  app arguments, nested call, termination action or user-supplied executable.
- An owner-entered HTTPS address may include a simple path. Credentials,
  downloads, query parameters, fragments, local addresses and other protocols
  are outside this subset. An open request cannot establish browser success.
  Put it last. The run ends with an unknown outcome and cannot proceed by itself.

The last 100 local receipts retain the frozen list and step outcomes. Outputs,
answers and memory contents are not copied to receipts. A pending action at a
crash becomes unknown. Completed effects are never undone or replayed by recovery.
Inspect the original destination before deliberately starting over. Delete a
routine to remove its local receipts. Station-side receipts keep their own
retention and access rules. Revoking access stops runs without deleting saved
routines. Reset unreadable storage only if losing its protected contents is acceptable.

## Growth

Choose a time zone, enable Growth in Mind and select a week. Weeks start on
local Mondays and are recalculated in the current zone. Inspect each total for
dates, classifications and source identifiers. The optional Drawings chart has
a zero baseline. The same counts are available without a graph or color.

- Kept facts count unique active and currently verified saved claims by save
  date. The origin rows split owner notes and supported chat spans. Open questions
  count still-open, permitted and unpaused interests by first save date.
- Corrections count distinct eligible completed answers explicitly marked wrong
  through idea or teaching feedback, per 100 eligible answers. Eligibility needs
  an attributable owner span, current retrieval and permission for derivation.
- Helpful and mistimed rates count explicit helpful, ineffective, wrong or
  bad-timing votes, one per offered idea. Silence and dismissals are not ratings.
- Decisions count one outcome per request and producer. Rendered or authorized
  takes precedence over abstention, then unavailable. Deliberate silence divides
  abstentions by settled choices. Failures divide timeouts or invalid results
  by attempts including failures. Missing responses do not imply user intent.

Rates use the original answer's week. A week with fewer than ten observations
cannot support a trend. Mixed prompt policies suppress a rate. Watch for the
30-day decision and idea retention boundary, partial 2,000-row scans per source,
current-week labels and disabled sources. Corrections, erasures and changes to
grants can reduce past counts. This page neither exports nor adjusts any score.

### F51 · Recover and move

Settings → Check-up previews a matching managed snapshot. A separate confirmation rehearses restoration in an isolated database. The Move ADA guide explains offline steps and defaults to a paused target. See [Move ADA](MOVE-ADA.md) for data coverage, failure handling and rollback.

### F52 · The glass rover

Use the existing locked server Python environment and desktop build. In the Windows process only, point ADA_ROVER_ROOT at the trusted local server checkout containing .venv/Scripts/python.exe and scripts/rover_demo.py. This is operator configuration, never a location selected by a chat. Enable the demo capability and grant it in Mind. Settings → Demo creates a fresh alphanumeric identity and a second window. Disabled, stale or unavailable installations never fall back to another server.

Use Next scene or jump to a numbered scene. Start with a wheel problem. Compare the latency claim against a measurement, correct it to a simulation and move the delay slider. End with a completed task where the service records an abstention. A missing response, missing evidence or service error is shown as unavailable. Reset closes the old service and generates a separate profile. End demo closes only the fixture. A process break starts the next demo from scratch.

The window uses the existing typed owner API, feature checks, origin ranges, idea and second-look decisions, drawing service and interactive WPF plot. Replies are scripted. The child starts with an empty environment apart from Windows and temp-directory essentials. Its only data is a fictional SQLite database, generated login and in-memory vault in a private child. A separate identity check precedes credentials. The pipe closes with the parent. The localhost service restricts available routes, disables inference, scheduler and tools, and denies outbound connections. No normal vault, startup registration, profile writes, device calls, video, audio, third-party models or data exports belong in this demo. Existing locked Python and Windows runtime dependencies are required. No new dependencies or redistribution permissions are implied. Review release inventory and licenses independently before publishing anything.
