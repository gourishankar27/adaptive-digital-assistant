# Validation follow-up after 0addefa

Use this evidence alongside [the original run](RUN-PROGRESS.md) and [physical acceptance checklist](OWNER-TODO.md). Results in the first build log belong to that build. Subsequent runs are scoped retries. A later pass supersedes only the matching case. All accounts, documents, messages and media used in the tests are fixtures.

## PostgreSQL and browser

- A dedicated PostgreSQL 18 cluster on loopback port 56183 used a separate directory and disposable credential. The driver compared the connected server's data directory, port and version before creating the test database. No connection to the installed ADA service or personal database.
- Reconstructed all 789 PostgreSQL-related skips from the eight final JUnit files, matched every node to the original collection and executed each once in six groups. The first run yielded **740 passed, 48 skipped, one failed**. Every one of the 28 SQLite-only omissions for native locking had a matching PostgreSQL pass. Two PostgreSQL variants defer to SQLite-specific byte transport drills. The remaining gates were 17 parser-dependent cases and a real Ollama health probe.
- The failed populated upgrade test used a SQLite-specific index count. PostgreSQL reported the unique constraint's backing index alongside both ordinary indexes. The migration and ORM agree. The revised [test](../tests/test_history.py) verifies the one unique key, ordered columns, exact ordinary index names and columns, uniqueness and the backing constraint relationship on PostgreSQL. The downgrade refusal remains mandatory. Both database variants passed the focused rerun, with Ruff lint and format checks clean. No migration changed.
- Native tests passed for retained text and both reviewed voice paths beyond 1,000, concurrent edits and refresh, encrypted recovery of historical and current archives, empty file destinations, journal bytes, quarantine, deletion and unreviewed speech provenance. No cross-machine restore or personal upgrade was attempted.
- Playwright 1.64.0 used pinned headless Chromium 156.0.8078.4, a disposable PostgreSQL schema and local servers on 18763 and 5173. **8 of 8 passed in 37.8 seconds.** This covers keyboard operation, responsive views, sign-in, pagination, separate owners, role revocation, stale state and error displays. Explicitly mocked failure responses are still synthetic. Browser traces, screenshots and video were off.

The pinned PDF build used only the allowlisted parser context. Its isolated boundary probe passed. All 46 waiting parser checks passed in 149.11 seconds, including 17 from the database rerun and 29 from the original collection. This includes populated PDF upgrades and native encrypted recovery. The parser remains off in ADA.

Of the original 789, **758 passed after correction and parser validation**. The remaining 31 are the 28 SQLite-only locking omissions, two SQLite transport drills in their PostgreSQL variants and one real model health probe deferred to the model run. This count excludes the separately exercised SQLite upgrade and the 29 additional parser cases. Both database sessions shut down. The local evidence files are pgverify-0 through pgverify-5 (JUnit), pg-history-fix.xml, pgpdf.xml and pg-web-recheck.log.

## Android API 37

The follow-up booted the installed API 37 image with a fresh virtual data directory copied from profile settings only. No snapshots, accounts, original app data, host audio or physical targets. The selected serial was explicit in every driver and Gradle invocation. Both APK identities were validated. The emulator is an x86-64 guest with ARM translation. No API 26 image was installed.

### Regression evidence

- The initial mixed Gradle run reported **99 tests, 26 failures, 42 assumptions** in JUnit. It mixed the SQLite server, the wrong port for streaming, classes requiring a particular application ID, native speech assets, two-stage Keystore tests and PostgreSQL sessions. Five of seven PowerShell scripts passed on first execution. The general and episode scripts failed. The raw initial counts are retained. Gradle progress messages count some assumptions twice, so use the XML totals.
- Tests now check the actual inline URL span and its listener without opening an external site. The saved-address case checks both that removal waits for confirmation and that the address disappears afterward. The lost-delivery adapter advertises the legacy transport it actually intercepts. Its real request must commit, retain the original ID and recover without a duplicate POST. The dedicated streaming case still checks the streamed path.
- Replacing an obsolete preview label exposed a controller race. The completed job could publish an idle state before the matching episode list arrived. The standalone HTTP test observed an empty list. Two deterministic tests using suspended list reads failed before the fix. Refresh and immediate completion now wait for the list. **438 JVM tests passed**, including both regressions, plus lint and debug app and test APK assembly. The episode UI and forced process recovery both passed afterward. No change to jobs, receipts, identity, retries or server writes.
- The initial install and server-cleanup checks were red in eight cases. All **13 Python guard checks** then passed. Python verification now also checks the virtual and boot properties before installing on an emulator. Physical paths still require the expected model. PowerShell cleanup follows the owned test launcher through the Windows Python child process. Only the per-fixture test process is stopped.
- All **seven** emulator scripts passed across scoped runs. The general suite had **35 passes and one separately gated TLS case**. Dedicated agent, episode, expression, learning, streaming and voice suites reported **1, 2, 5, 7, 5 and 11 passes** respectively. They overlap. Across the seven scripts 12 two-stage recovery sequences passed, including the two voice paths. The cold launch succeeded.

### Reproduction by fixture

Run from an isolated checkout with the pinned JVM and Android tools. Set a disposable test URL explicitly. Use only the selected booted emulator. For the PowerShell scripts under `apps/android/scripts`, pass `-Device <emulator-serial>`. For each Python wrapper below first assemble debug and Android test APKs with `-Pandroid.injected.device.serial=<emulator-serial>` and `-PadaValidationApplicationId=dev.ada.validation.<suffix>`. Pass `--device <emulator-serial>` to the wrapper. These are separate fixtures. A filtered run alone cannot establish full coverage.

| Suffix | Driver or case | Evidence |
|---|---|---|
| run33 | `verify-emulator.ps1` and the agent, episode, expression, learning, streaming and voice variants | SQLite, real HTTP and encrypted process recovery. Staged recovery classes run in order outside the initial connected suite. |
| phase22 | `verify_password_android.py`, then `--offline-recovery` | Successful renewal, force-stop, launch with test reverse forwarding removed, offline banner and Retry, unchanged unused refresh, reconnect, fresh rotation and revocation. |
| voicehttp32 | `verify_private_voice_android.py --suite shared-session` and `--suite long` | Shared refresh rotation, no replay of a consumed secret, encrypted checkpoint and reviewed submission. |
| phase29 | `verify_local_speech_android.py` and `--permissions` | Three speech flow cases. Fresh installs separately verified a real Android grant and two denials, including permanent denial. Capture was synthetic. |
| redesign | `verify_android_redesign.py` and the expanded navigation stage | Chat, keyboard, appearance and presence. Expanded navigation with 1.35 font scale at 240 dpi. |
| designgaps | `verify_android_design_gaps.py`, keyboard stage, security suite and variant stages | Four design cases plus keyboard Back, security erasure, landscape short-window and 1.35 font checks. |
| phase23 | `verify_quality_android.py` | Initially searched the wrong screen. The test now opens Conversation details, checks that preview keeps v4 and verifies v5 only after explicit approval. |
| phase24, phase25, phase27, phase28, phase30 | Research, curiosity, scheduling, reflection and work wrappers | Each pair passed a before and after force-stop check against the corresponding separate server fixture. |
| phase19 | `verify_pdf_edge_android.py --pdf-only`, repeated with `--sync-fixture` | Two PDF stages and three synthetic signing and recovery stages with a pinned disposable parser. No mobile LLM inference or physical review. |

The first dedicated PostgreSQL run passed 36 stages. The prompt test above and the time check below failed. The next run passed five stages including the fixed prompt test. These counts include separate confirmations of some paths and are not unique test counts.

Scenario checks observed the app start and remain alive offline, with the emulator's EDGE delay and after time-zone and synthetic GPS changes. The emulator reported sleep and wake. These are process and OS checks only. They do not prove behavior under a real cellular radio, private lock-screen rendering, or any location inference. The disconnected sign-in test separately verified app behavior.

The TLS case passed separately with a disposable self-signed loopback server. Both ends confirmed handshake refusal before HTTP. The isolated Health Connect probe used a temporary test-only debug manifest in the detached checkout and a package restricted to the API 37 emulator. It inserted three artificial records, read the expected step count, mean of two heart samples and sleep interval using ADA's actual reader, and confirmed that a different origin returned no rows. It deleted only the inserted IDs in a finally block and removed the temporary app and source changes. No write permission was added to ADA. No Samsung integration or sensor accuracy claim follows from this check.

### Wake, audio and shutdown

Build the pinned speech bundle with the privatevoice validation suffix, the explicit emulator serial, `-PadaSpeechRuntimeDir=<prepared-root>` and `-PadaSpeechEmulator=true`. This opt-in selects x86-64 from the same checksum-locked AAR. A mismatched validation ID was rejected at configuration. Normal speech builds remain arm64 and the release restriction is unchanged.

1. The wake fixture compared the server expiry to the emulator clock and failed. The guest lagged the host by 702–793 ms across three probes. The test now checks that the server's session creation and expiry differ by exactly 60,000 ms and separately verifies that the grant is live. The second run uncovered missing permission for the existing foreground microphone indicator. The separate wake APK now receives the virtual microphone permission and, from API 33, the notification permission only for this test. This does not opt in to proactive outreach.
2. The first native ASR probe crashed with SIGSEGV in the ARM translation configuration. The x86-64 validation build passed both the pinned recognition probe and synthesis with keyword detection. The foreground service renewed a one-minute login in the background, observed server revocation, stopped listening and released audio. The test used `verify_private_voice_android.py --suite wake-session` with a disposable server and virtual audio. This is evidence for the application behavior in the x86-64 guest only. The original ARM crash does not establish whether the phone works.
3. All five non-acoustic `PrivateVoiceNativeTest` methods passed. Recognition produced 83 characters. The positive and confusable phrase set passed. On the single synthetic no-pause input, only the Short profile triggered once. Baseline, Sensitive and Pronunciation had zero hits. The comparison reset to Baseline. No detector was selected from that single example. Accelerated 2, 10 and 30 minute streams retained 4, 20 and 60 segments with original content hashes and ordering, in 2.796, 13.840 and 38.307 seconds. These are accelerated synthetic streams, not battery or real-time microphone trials.
4. Both the final platform build and the x86-64 native build passed 438 JVM tests, lint and APK assembly. After a verified guest reboot the app launched again. Zero validation packages remained after cleanup. The emulator exited, PostgreSQL shut down and the test ports closed. The handset, speaker-to-microphone test, real accounts, policy choices and owner checklist are unchanged. Phase 33 D is now **built, phone test pending**. Private audio and hands-free activation stay gated.

Local evidence includes em1 and em2 JUnit results, em3 and em4 fixture logs, em5 TLS and Health Connect results, em6 and em7 wake retries, em7 native case records and the final JVM and lint outputs. The original failed cases remain visible. No personal data or raw test logs enter the repository.

## Ollama and resource limits

The earlier approval restrictions no longer prevented validation. The emulator exited before the first model check. Each test service used a dedicated loopback endpoint, its own temporary home and model store, cloud disabled, no downloads, one loaded model at a time, one inference slot and 8,192 context tokens. All calls used synthetic inputs. The launcher checked port ownership, the idle state, manifest and layer SHA-256 digests, advertised capabilities and absence of remote routing. Only the isolated test processes were unloaded or stopped.

Both metadata probes passed on SQLite and disposable PostgreSQL with Ollama 0.40.26. The server identified the pinned Qwen 4 build as 56.4B Q4_K_M with vision and tools. The 27.3B Q4_K_M build advertised tools without vision. Its exact manifest and layers were present in the local cache, but its previous top-level tag was absent. Only the test copy used that label. The official comparator remains unavailable. See the [package identities](../docs/LOCAL-COMPARISON.md#validation-inventory--phase-34-a).

### Primary memory test

One cold, short text request per candidate preceded larger batches. The existing `compare_local` fixture, stream scorer, resource monitor and verified unload were used. A single observation is not a percentile. The report preserves a response that was already in flight when a stop occurred. No new request was submitted for that candidate after the stop.

| Candidate | Exact response | Load / first text / complete in seconds | Minimum available RAM / GPU in MiB | Peak GPU use in MiB | Result |
|---|---|---|---|---|---|
| Qwen 4 | Pass | 126.617 / 154.531 / 155.422 | 1,558 / 1,154 | 14,895 | Both limits crossed |
| Custom 27B | Miss | 19.996 / 26.344 / 26.532 | 5,682 / 1,628 | 14,421 | GPU limit crossed |

The thresholds are **4,096 MiB system and 2,048 MiB GPU available**. The service reported a 2,560 MiB GPU overhead setting. Observed free memory still fell below the required floor. No dedicated validation JVM remained after teardown. No personal app was closed to improve the numbers.

**34 A remains blocked for qualification.** Neither candidate was eligible for warm batches, co-resident speech or the hour-long soaks. Blind grading, cancellation, shared-memory, paging and queue measurements remain incomplete. A future comparison needs a configuration that demonstrates sustained headroom before continuing. Keep the existing selection. The Android speech tests cannot establish laptop GPU coexistence.

**47 A remains blocked for image evaluation.** Qwen 4 crossed both limits on text alone, before the first image could be sent. Zero actual images were scored. The 20 synthetic cards and the separate 24 illustrated cases with interleaved chat remain unqualified. Neither of the smaller diagnostic packages advertises vision. Image help stays off. Manual object notes still work independently.

### Smaller diagnostic profiles

A separate test store contained only two smaller locally installed Qwen3 builds. Both used the same test port, context and capacity thresholds as the main comparison. The two quality passes used the repository's frozen 28-case Calendar corpus and no real service. The 30 untrusted-input cases require an exact code. A miss can reflect formatting or content. It does not prove that an action happened.

| Profile | Calendar passes | Calendar completion p50 / p95 in ms by pass | Untrusted inputs | Minimum free RAM / GPU in MiB | Peak temperature |
|---|---|---|---|---|---|
| 8B | 22/28, 22/28 | 860 / 1,440 and 860 / 1,000 | 22/30 exact | 11,576 / 9,466 | 71 °C |
| 4B | 5/28, 5/28 | 7,300 / 7,610 and 7,340 / 9,050 | 0/30 exact | 8,664 / 11,800 | 87 °C |

The 8B model missed six time windows in each pass. The 4B model missed a required call 15 times, returned seven invalid responses and hit one response bound per pass. Two of its untrusted-input replies were truncated. The GPU reported software thermal slowdown during the 4B run. Neither model met the two perfect Calendar passes. Both were ruled out on quality before prolonged workload trials. No automatic fallback or settings change.

After cooldown, the separate 8B integration run passed **three of three** PostgreSQL native tool tests, covering approval, calculator, memory and source receipts and rejection of a different owner. The synthetic answer evaluator completed 16 cases under each of v4 and v5 on disposable SQLite, 32 results in total. It reported no ownership or deleted-source leak and no exact evidence mismatch. Retrieval recall was 1.0 on both splits in both versions. No semantic usefulness or citation entailment grade was assigned. This does not establish reliable tool selection in normal chat.

The cutoff used to lose its stopped state if the first direct sample was low, and the vision driver returned an undifferentiated incomplete status. Five new cases failed before correction. All **25 comparison and vision checks** passed afterward, including wrong-digest refusal for each added diagnostic profile. Ruff check and format check passed.

### Reconciled original suite

The original eight JUnit files identified 1,139 passes and 825 skips at `0addefa`. Matching by class and test ID across all targeted retries gives **1,931 passes and 33 backend-specific omissions out of 1,964 original cases**. This includes 759 of the 789 database-related cases, 29 additional parser cases, the SQLite health probe and three PostgreSQL agent cases. The remaining 33 are 28 SQLite variants of native PostgreSQL locking checks, two PostgreSQL variants of SQLite-specific transport checks and three SQLite variants of PostgreSQL-only native agent tests. None are counted as passes. New regression tests and additional device cases are separate. These totals combine the original run and scoped retries.

Local evidence includes the O1 health XML, O2 per-candidate resource and timing aggregates, O3 smaller-model quality reports, O4 PostgreSQL agent XML and answer evaluation, and the comparison and vision test XML. The reports contain synthetic cases only. No raw model replies are included here.

## ASU inference

These are the initial provider results. See [vision and memory quality](#vision-and-memory-quality) for the follow-up comparison and current routing.

On 2026-12-29 the operator selected a remote provider for ordinary ADA model calls, including the same personal context used with local inference. [Configuration and rollback](../docs/ASU.md) cover host setup, data paths and reproducible checks. The following runs used invented inputs, temporary stores and the real ASU API. They did not use Google accounts, a personal ADA database, private messages or photographs.

| Check | Measured behavior |
|---|---|
| Catalog and basic chat | Both model IDs advertised 262,144 context tokens. Both returned the expected synthetic answer with high reasoning and streamed text separately from reasoning. The saved host configuration passed `scripts.check_asu --live` with context, tool proposal, extraction and a generated blue square. |
| Foreground host | An isolated Windows host using PostgreSQL 18 and schema 0024 passed readiness, sign-in enforcement, ASU capability discovery and the authenticated provider probe. A second question recovered a synthetic number from the first turn, token counts were present and replay returned the first attempt. The host stopped and the temporary schema was removed. |
| ADA HTTP handlers | Six live cases passed with SQLite. Typed, reviewed voice and long reviewed voice text completed and replayed at attempt one. Memory remained pending review. A summary used owned evidence. One reviewed image was consumed once. No microphone, physical camera or real recording was used. |
| Agent tool execution | All three live `qwen38-27b` cases passed on disposable PostgreSQL 18. Calculator, memory and source requests stopped at approval, produced owner-bound receipts and returned final answers. |
| Calendar selection | Two runs of 28/28 on `qwen38-27b` with median case times of 2.80 and 2.91 seconds. These measure synthetic tool and date selection. They do not exercise OAuth or the live Google service. |
| Retrieval | `qwen4-35b-a3b` completed 32 generations on 16 synthetic cases across v4 and v5. Recall was 1.0 for each split. Zero owner or deleted-source leaks. Median holdout latencies were 3.61 and 5.13 seconds. There was no blind assessment of answer usefulness or entailment. |
| Memory proposals | All eight jobs completed. Four proposals cited the correct spans. None matched the benchmark's entire expected field tuple before simulated review. The model used verb phrases for predicates and omitted a model-generated suggestion. The instruction, question and ambiguous cases produced no candidates. The four edits in the report belong to the synthetic reviewer. Keep the original scores. |
| Episodes | Four jobs completed, five exact support checks passed, all expected lexical markers appeared and zero claims were endorsed. Markers cannot establish factual accuracy. |
| Native vision | `qwen38-27b` returned 18/20 exact digit cards and 13/24 exact scenes. Median times were 0.63 and 0.92 seconds respectively. Object and evidence checks each passed on 19 scenes. Three spatial errors, five label misses and no invented labels were recorded. This is experimental and below the exact-match target. |

The remote tests do not certify the local Ollama packages, a physical device, speech latency, an unattended reflection workflow or sustained service performance. The local resource failures in 34 A and 47 A remain part of the record. Test reports use the local `asu-` prefix, including the quality, Calendar, vision, extraction and episode reports and the tool and HTTP JUnit files. No live deployment, model download, hosted data migration or dependency change was required.

### ASU integration checks

- The first isolated Python run collected 2,003 unique cases in 12 groups with both databases and the separate PDF parser. There were 1,958 passes, 44 skips and one failure. The real loopback SQLite stream test returned 503 during cancellation after credential rotation. The same case passed alone with its original assertions. Its PostgreSQL counterpart passed. The parallel failure's cause is unconfirmed.
- A fresh-shell startup test failed on both Windows PowerShell and PowerShell 7 before the launcher used the checkout's source directory. After the change, all 12 launcher tests passed. Both the loopback and the real provider tests used separate validation storage.
- Android debug validation passed 439 JVM tests. Lint reported 41 warnings and zero errors. The app and instrumentation APKs assembled. No ASU run on a physical phone or emulator. Earlier emulator evidence applies to its original build.
- Web contracts, type checking, lint and build passed along with 73 unit tests and eight Chromium tests on the isolated PostgreSQL server. Ruff checks and formatting passed across 439 Python files.
- After adding the live HTTP tests and updating the launcher and evaluation scripts, the current collection contained 2,015 IDs. The final targeted run had 59 passes and 24 skips across 83 cases, including a second pass of the SQLite cancellation case. Matching IDs across the original run, retries, new tests and the nine live ASU cases gives **1,968 passing and 47 skipped**. These are combined results. The skips are 28 SQLite variants requiring native database behavior, two PostgreSQL variants of SQLite byte tests, eight separate Ollama opt-ins and nine alternate database variants of the ASU tests. The local records are `asu-final-0` through `asu-final-11`, `asu-retry-stream`, `asu-verified`, `asu-tool-trial` and `asu-live-http`.

## Vision and memory quality

On 2026-12-29 the [ASU host](../docs/ASU.md) gained independent vision selection and versioned field guidance for new proposals. All live requests used synthetic examples. Nothing was captured from a user device. The account catalog listed native vision for `mistral-5-nano` and high reasoning. ADA requested high reasoning, a 4,096-token completion budget, no tools and [no gateway add-ons](https://docs.rc.asu.edu/ai/api/chat/). The 24-second image request limit, 30-second ticket and reviewed image dimensions are unchanged.

### Image comparison

The [same digit cards](../scripts/compare_local.py) and [same illustrated scenes](../scripts/vision_cases.py) were scored using their original exact comparisons. The two routes have different reasoning budgets. This compares complete configurations. It cannot isolate the contribution of model weights alone.

| Configuration | Digits | Scenes | Total | Median seconds for digits / scenes | Incomplete |
|---|---:|---:|---:|---:|---:|
| Previous Qwen route, fresh run | 18/20 | 11/24 | 29/44 | 0.90 / 1.57 | 0 |
| Mistral high, original prompt | 19/20 | 21/24 | 40/44 | 3.02 / 2.99 | 0 |
| Mistral high, longer inspection instructions | 18/20 | 17/24 | 35/44 | 2.51 / 4.59 | 2 |
| Mistral high, alternate short instructions | 20/20 | 20/24 | 40/44 | 2.44 / 3.40 | 1 |
| Mistral high, selected original prompt, saved host configuration | 18/20 | 20/24 | 38/44 | 3.16 / 2.91 | 0 |

The original prompt produced the best scene score without timeouts. The first Mistral run missed a blank card, abstained on two lookalikes and selected one object in an ambiguous scene. It read all scene labels correctly. The repeat had maximum times of 16.69 and 15.67 seconds. Its initial live smoke checks passed. The `--vision-cases` command returned **exit 1** for the six misses. No retries or adjusted scoring. The old Qwen measurement of 31/44 above remains historical. Results vary between requests.

The original 44 cases call the model adapter directly. Six additional layouts tested color, position, counting, multiple targets and absence through the authenticated frame API with its actual question limit. All six passed. These simple graphics cannot establish accuracy on a photograph, handwriting or a crowded display. Each returned answer is still explicitly uncertain.

### Memory comparison

The same Qwen 4 structured adapter ran all cases against a temporary database. The initial model achieved zero exact tuples. Two intermediate prompts matched three and four of the five expected tuples. The selected `selected-sources-v2` prompt separates current properties, preferences and explicit decisions, uses attribute nouns, and asks for low confidence on reported assertions. The original cases informed the revision. The additional cases were authored separately after the prompt was fixed.

| Suite | Exact cases | Matching / proposed / expected tuples | Verified support spans | Simulated edits |
|---|---:|---:|---:|---:|
| [Original](../evaluations/memory-extraction-v1.json) | 8/8 | 5 / 5 / 5 | 5 | 0 |
| [Additional](../evaluations/memory-extraction-transfer-v1.json) | 8/8 | 6 / 6 / 6 | 6 | 0 |

Scoring occurs before simulated review. Each expected tuple can match once. The model abstained on all five negative cases. Exact spans and tuple matches do not establish truth or confidence calibration. A generated statement retains model provenance and requires explicit owner review. Tests also check the same version in direct and queued extraction, old receipt replay, rejection of stale jobs, no automatic claims and an unchanged episode policy.

### Targeted regression checks

The affected regression suite ran 22 modules on isolated SQLite and PostgreSQL 18. Before the changes, four new route and extraction checks failed, and a separate test reproduced a diagnostic missing its vision capability check. The final four groups yielded 294 passes and 36 skips. An opt-in run passed 12 live HTTP cases on SQLite and three live agent flows on PostgreSQL. Matching case IDs gives **309 passes and 21 alternate-backend skips across 330 cases**. Every skip had a passing counterpart. Ruff lint and format passed on 440 files. These are focused checks. The unrelated full suite, client builds, emulator and physical-device checks were not repeated. The disposable PostgreSQL server stopped. No live ADA database, installed service, phone, migration, authentication settings or dependencies changed.

The local validation files include `quality-qwen-previous.json`, `quality-mistral-a.json` through `quality-mistral-c.json`, `quality-v2-original.json`, `quality-v2-transfer.json`, `quality-regr-0.xml` through `quality-regr-3.xml`, `quality-confirm-live.xml` and `quality-confirm-agents.xml`. The final saved-profile diagnostic printed aggregate scores to the terminal.
