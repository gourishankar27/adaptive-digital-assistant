# Implementation work log

Append new entries. Do not replace user-reported evidence with an unperformed
local run. See CODEX-WORKFLOW for the entry format. No secrets or raw private text.

## 2026-10-08 — planning update and Phase 02A fixture fix

Scope: investigate three installer test failures; write backend, Android and
admin phase plans and persistent engineering instructions. No future app/server
features are implemented by this update.

Changed behavior: test manifests serialize relative migration paths with
`.as_posix()`; a regression exercises PureWindowsPath behavior on any host.
Production installer validation, source code and released migrations are unchanged.
Root and plans AGENTS instructions bind future Codex work to the phase boundary
and the current ownership/evidence/retry standards.

Initial checks: targeted installer suite 4 passed; targeted Ruff checks passed.
Final local checks: full Linux suite 61 passed/50 skipped/1 existing warning in
7.07 seconds; Ruff lint passed; Ruff formatting passed for 35 Python files.
PostgreSQL-dependent cases were not executed in this run. All links in the 28
planning Markdown files resolve locally, the catalog contains all 18 phase
documents, and the three released migration files match the original Phase 2
archive byte for byte.

Target evidence: user's pre-fix Windows/PostgreSQL run reported 105 passed,
3 failed, 2 skipped; the three failures share the manifest-key cause. Successful
real Ollama chat and a v3 prompt upgrade were also reported by the user.
Post-fix Windows/PostgreSQL execution remains unverified in this environment.

Next gate: apply this update, rerun the dedicated Windows suite, then select
Phase 03. A phone, Android build and admin dashboard have not been tested yet.

### 2026-10-08 — Phase 03 checkpoints A–C — base 6a6a278 + working tree

Scope: only contracts, Android/web workspaces, transport/state/design and
connection foundations. Verify the existing 02A target prerequisite and stop
before mobile chat, admin policy/monitoring or later feature work. No deployment,
publication, external messages or production database migration was performed.

Changed behavior/files: explicit output and sanitized error schemas in api.py,
contracts.py and retrieval.py; regenerated contracts/openapi.json; 47 captured
synthetic current/legacy payload fixtures with portable provenance manifest and
actual-response/schema/owner tests. apps/android and apps/admin-web now include
pinned toolchains/locks, scoped AGENTS, Windows READMEs, typed injected HTTP
adapters, test-only mocks, safe errors/unknown enums, 64-bit times, code-point
conversion, identity-change fencing and accessible connection/design previews.
Both enabled connection screens call /me and /capabilities. The web token stays
in memory; Android defines SecureTokenStorage without implementing persistence.
scripts/client_test_server.py supplies an explicit disposable loopback HTTP test
backend. Root/current-state/architecture/UI/decision/status documentation was
updated around the implemented boundary.

Data/API/prompt changes: no migration, route, admin role, enrollment scheme,
request fingerprint, prompt version, model context, transaction or Python
dependency change. Output typing retains historical personality keys, optional
candidate/budget fields and additive trace metadata. Released migrations,
requirements.lock, auth/service logic, Compose database bind and start script
remain unchanged. No schema or prompt upgrade is needed for the foundations.

Checks actually run and results:

- Initial native Windows baseline: pytest 61 passed/50 skipped/1 existing warning;
  Ruff lint/format passed for the original 35 files. scripts/test-postgres.ps1
  then ran the dedicated ada_phase2_test fixtures: 109 passed/2 expected SQLite
  row-lock skips/1 existing warning, closing 02A. This supplements the previous
  Linux/user-reported results; it does not replace them.
- After contract implementation, full scripts/test-postgres.ps1 (pytest -q)
  passed 114 tests with 2 expected SQLite row-lock skips and the same warning.
  The final additive-trace schema refinement was followed by the affected
  test_client_contract.py rerun with dedicated PostgreSQL: 5 passed/1 warning.
  Ruff check and format --check across src/tests/migrations/scripts passed for
  38 files; final scoped contract Ruff passed. OpenAPI equality, actual response
  schema validation, all synthetic fixtures, SQLite/PostgreSQL migration/schema
  checks and owner/replay/failure invariants ran in these suites.
- Android: verified wrapper distribution/JAR SHA-256; generated Gradle locks;
  resolveAndLockAll testDebugUnitTest lintDebug assembleDebug assembleRelease
  --write-locks passed. Fifteen unit tests, 0 failures/skips; lint 0 errors and
  14 dependency-version availability notices; debug and unsigned release APKs
  built. The no-write-lock emulator verification build also succeeded.
  verify-emulator.ps1 provisioned an ephemeral test credential without arguments
  or logs and ran 3 instrumented tests: 0 failures/skips, actual authenticated
  HTTP, real 401 UI and input/theme smoke. The installed debug app cold launched
  with Status: ok. Release APK/resources inspected: target 36, backups disabled,
  cleartext base false and no debug host exceptions.
  Final revised helper run at 2026-10-08 22:00:30 UTC also passed all 3 tests in
  landscape with system fontScale 1.5; cold launch took 1409 ms. Device settings
  and caller ANDROID_SERIAL/ADA_WEB_TEST_TOKEN restoration were verified.
  Final testDebugUnitTest lintDebug assembleDebug assembleRelease --console=plain
  passed with committed locks, without --write-locks (31 seconds; unit report
  2026-10-08 22:01:30 UTC still 15 passed/0 skipped). The helper/token file and
  session-created headless emulator were cleaned up after verification.
- Web: npm ci passed (270 locked packages; audit 0 vulnerabilities), then
  contracts:check, typecheck, lint, test -- --run (28 passed), build and test:e2e
  (3 passed). Real Chromium exercised keyboard/validation focus, theme/large text,
  narrow layout, escaped fixture text, sanitized 401 and a non-intercepted HTTP
  account/capability flow against the disposable backend. Desktop light and
  narrow dark/large-text credential-free PNGs were visually inspected. Browser
  traces/video/credentialed screenshots were disabled; test/dev servers stopped.
- Repository review: released migration and sensitive server configuration files
  have no diff; no credentials/private chats/source quotes were added to plans
  or logs, production fixture fallback or database/provider client was introduced.
  New manifest paths use forward slashes and are checked with PureWindowsPath.
  Independent transport/state review covered account-switch races, unknown states
  and numeric precision; git diff --check passed (normal Windows CRLF notices).
  Local Markdown links in 32 root/plan/app/contract files resolved successfully;
  ports 5173, 18763 and 18764 had no remaining test/dev listeners.

Checks failed during implementation and corrected: Android fixture resource
wiring, MockWebServer IPv6 host, ambiguous internal AGP lock resolution, local
Windows properties escaping and PowerShell Gradle-property quoting; old
transitive Espresso 3.5.0 failed reflection on
API 37, fixed with the officially documented compatible 3.7.0 test pin. The web
real-browser run exposed fetch's receiver binding, fixed in the production
adapter. Review caught future fractional optional JSON rejection, corrected
without reducing int64 validation. Relevant tests were rerun after fixes; no
failing check was suppressed or recorded as passing. Existing Python dependency,
web transitive encoding and browser terminal-color warnings are separate notices.

Windows/PostgreSQL/device/model evidence: Windows 11, existing Python 3.12.10,
FastAPI 0.142.4/Pydantic 2.13.5/pytest 9.1.1/Ruff 0.16.10. Android Temurin
21.0.12.1+1, Gradle 8.13, AGP 8.11.1, Kotlin 2.2.21, Compose BOM 2025.10.00,
SDK 36 revision 2/Build-Tools 35.0.0; installed Medium_Phone_API_37.0 reports
Android 17/API 37 using WHPX. User confirmed Samsung S24 FE/Android 16, compatible
with minSdk 26; it was not physically tested. Web Node 24.12.0/npm 11.6.2,
React 19.3.0/TypeScript 5.9.3/Vite 8.3.4/Router 7.18.4/Query 5.104.1,
Vitest 5.0.3/ESLint 10.12.0/Playwright 1.64.0/Chromium 156.0.8078.4 (build 1248).
Both client HTTP flows used migrated disposable SQLite and FakeProvider without
generation; the server suite independently exercised PostgreSQL. No new real
Ollama, GPU, citation-quality or production-chat evidence is claimed.

Checks skipped/remaining target verification: the two SQLite lock variants skip
by design while PostgreSQL versions execute. Physical S24 FE installation and
actual-server USB/private-network flow, release HTTPS, TalkBack/manual screen
reader, target keyboard/display/zoom/landscape and long-content checks remain.
Keystore enrollment, encrypted pending journals, chat/source/memory workflows,
server admin authority and monitoring are later selected phases, not completed
by these foundations. Earlier real-model performance/quality limits remain.

Next eligible checkpoint: select Phase 04 for Android storage/enrollment/chat;
Phase 05 may separately add server admin authorization. Phases 04/05/06 remain
planned. Stop at Phase 03; no deployment is authorized or performed.

## 2026-10-08 — Android appearance follow-up — base 6a6a278 plus Phase 03 working tree

Scope: the user's Android theme-only request; Oxford Blue as the main/default
palette, with Dark Red and Olive Green choices in Settings. No later phase.

Changed behavior/files: Theme.kt defines complete semantic light/dark schemes
around #002147, #350616 and #3C4C24. AppearanceSettings.kt provides accessible
radio choices, color swatches, dark-mode switch and device-local preferences.
MainActivity applies the chosen theme around the entire scaffold and aligns
system-bar icons with the mode. FoundationScreen opens Settings and retains the
larger-text preview. Existing FoundationSmokeTest now verifies palette/mode
selection and reload after activity recreation. Android README and STATUS record
the flow and new evidence; earlier Phase 03 evidence is preserved.

Data/API/prompt changes: none. Appearance preferences store only a stable palette
key and dark-mode boolean; missing/unknown keys default to Oxford Blue. No private
ADA data or credentials are persisted. Existing secure-window/backup controls,
authentication/HTTP, migrations, OpenAPI and dependency locks remain unchanged
by this follow-up. No new dependency, server feature or architectural deviation.

Checks actually run and results:

- Inspected current Android sources, API/OpenAPI baseline, tests and repository
  instructions before edits. Baseline Android testDebugUnitTest/lintDebug/
  assembleDebug passed. Baseline `.venv/Scripts/python.exe -m pytest -q`:
  64 passed, 52 skipped, 1 existing Starlette/httpx deprecation warning. Ruff check
  and format --check over src/tests/migrations/scripts passed, 38 files formatted.
- After implementation, testDebugUnitTest/lintDebug/assembleDebug/assembleRelease
  passed. Lint initially suggested the existing KTX preference editor; changed
  to that extension without adding a dependency. The final same command passed
  with 15 unit tests, 0 failures/skips, lint 0 errors and 14 existing dependency
  availability notices; debug and unsigned release APKs built without rewriting locks.
- `scripts/verify-emulator.ps1 -Device emulator-5554` passed all 3 instrumented
  tests, 0 failures/skips, and cold launched the actual debug activity (Status:
  ok). This included appearance controls and the existing authenticated/rejected
  real HTTP checks against disposable migrated SQLite and FakeProvider.
- Final appearance smoke at 2026-10-08 23:59:20 UTC: connectedDebugAndroidTest
  with the FoundationSmokeTest#launchesLabelsInputsAndThemePreview runner filter
  passed 1 test, 0 failures/skips, in landscape at system font scale 1.5. The test
  exercises all three palettes in both modes and saved preference reload after
  activity recreation. Emulator font scale/rotation and caller serial environment
  were restored.
- Local relative-luminance calculation: checked semantic text pairs exceed
  4.5:1 (minimum blue 6.38, red 6.42, olive 5.59); checked control outlines exceed
  3:1 (minimum 3.77, 3.98, 3.48). This is color calculation evidence, not a full
  manual accessibility or physical-device visual review.
- Final review: git diff --check and affected-file whitespace checks passed.
  The standalone checker initially used Windows' default text encoding; reran
  successfully with explicit UTF-8. The disposable HTTP listener was absent and
  the session-created emulator stopped successfully.

Checks skipped and reason: the baseline's 52 pytest skips reflect unprovisioned
PostgreSQL fixtures/SQLite lock variants. Dedicated PostgreSQL and web checks were
not rerun for this Android appearance-only change; no server/schema/concurrency
or web implementation changed. Physical-phone installation, TalkBack/keyboard,
visual/IME, release HTTPS and real-model checks were not performed.

Windows/PostgreSQL/device/model evidence: Windows 11; existing pinned JDK 21,
Gradle 8.13, AGP 8.11.1, Kotlin 2.2.21, Compose BOM 2025.10.00 and SDK 36.
The session-created emulator was Android 17/API 37 using WHPX. The helper/token
file and emulator were cleaned up. User's Samsung S24 FE/Android 16 remains the
physical target; no new physical-phone, production-database or Ollama evidence.

Remaining issues: target-phone palette appearance and manual accessibility/IME
review. Earlier Phase 03 target limits remain. Next eligible work: only another
explicitly selected task/phase; this theme follow-up stops here with no deployment.

## 2026-10-09 UTC — Phase 04 A–D — base 6a6a278 plus preserved Phase 03/theme working tree

Scope: only `phase-04-android-chat-mvp.md`, followed by the user's explicit
checkpoint verification request. Read root/scoped instructions, README,
architecture, CURRENT-STATE, STANDARDS, CODEX-WORKFLOW, STATUS and Phase 04;
inspected current Kotlin/server source, exported OpenAPI, released migrations
and tests. Existing authenticated routes and Phase 03 foundations satisfied
the prerequisites. Preserved all prior user/theme and Phase 03 edits/evidence.

Changed behavior/files:

- `SecureSessionStore.kt`: bounded atomic Keystore AES-256-GCM credential/exact
  pending record under noBackupFilesDir, identity fencing, UUID-bound cleanup,
  no plaintext fallback and reconnect after key loss/corruption. Store commits
  precede HTTP. Logout cleanup completes before another connection is allowed.
- `ChatViewModel.kt`/`ChatState.kt`: verified enrollment/restore/token replacement;
  owned paginated creation/history and explicit prompt upgrade; separate drafts,
  immutable reservations and server status; bounded same-ID GET polling, explicit
  original-payload retry/missing submission; owner/switch/revocation fences and
  stale-history choices. Unicode/historical options follow existing server limits.
- `ChatApp.kt`/`ChatSourceCard.kt`/`SafeChatText.kt`: real conversation/chat/settings,
  accessible request progress/actions, exact original source cards and separate
  retrieval details; selectable literal content and explicit safe HTTP(S) links.
  Short viewports scroll context/recovery with history; typing frees space for
  the composer. MainActivity consumes system insets and uses adjustResize while
  retaining FLAG_SECURE. Oxford Blue/Dark Red/Olive palettes remain intact.
- `AdaApi.kt`: fixed allowlist of sanitized error codes, numeric/HTTP-date
  Retry-After and one-shot POST bodies. Explicit retries preserve exact bytes;
  OkHttp cannot silently repeat creation/chat POSTs on immediate 503 follow-up.
- Added JVM/Keystore/Compose invariants and real HTTP smoke/recovery tests.
  The explicit test-only Android helper flag seeds synthetic owned evidence;
  the default web helper behavior is unchanged. The emulator script privately
  provisions a temporary credential, runs the full HTTP flow, then performs two
  distinct instrumentation stages with actual adb force-stop between them.
- App label is ADA, version `0.4.0-chat-mvp`/code 2. README, architecture/mobile
  boundary, plans and decisions describe implemented behavior and target limits.

Data/API/prompt changes: no backend source, schema, migration, API/capability,
provider, request-fingerprint or prompt-snapshot change. Eight server/OpenAPI/
released-migration SHA-256 hashes matched the phase-start values. No native
database/provider connection or new dependency/lock refresh. The only private
client persistence is encrypted credential/pending intent; appearance preferences
remain nonprivate. No memory writer, streaming, cancellation, voice, tools, admin
authority or device inference was added.

Checks actually run and results:

- Baseline Android testDebugUnitTest/lintDebug/assembleDebug passed with 15 unit
  tests. Baseline `.venv/Scripts/python.exe -m pytest -q`: 64 passed/52 skipped/
  1 existing Starlette/httpx warning; Ruff lint/format passed for 38 files.
- Added-helper regression: one SQLite case passed/one PostgreSQL case skipped
  before provisioning fixtures. Full `scripts/test-postgres.ps1` then passed
  116 tests with 2 expected SQLite-only row-lock skips and the existing warning.
  Ruff check/format --check over src/tests/migrations/scripts passed for 39 files.
- Android full build/check runs passed first 49 and then 51 unit tests. The
  pinned OkHttp creation regression failed before the one-shot fix; the scoped
  HTTP suite then passed all 12 tests. Full suite later passed 55 tests.
  Final checkpoint audit added two explicit prompt-update tests: the scoped
  28-case ViewModel suite initially failed those two because refresh erased the
  result notice; preserving feedback after refresh fixed both. Final
  `testDebugUnitTest lintDebug assembleDebug assembleRelease --console=plain`
  passed all 57 tests (4 contract/12 transport/9 storage/28 chat/4 foundation),
  no failures/skips; lint 0 errors/14 existing dependency notices; both APKs built.
- Initial compile checks failed on a nonpublic directory-open constant and an
  invalid test import; corrected both without suppressions. Initial emulator
  run: 8/10 passed, 2 UI assertions failed and were corrected. A complete normal
  run then passed 11 ordinary tests and both actual force-stop stages/cold launch.
- Smallest-width 320dp landscape/font1.5 run initially passed 6/11, exposing
  lazy-scroll and keyboard viewport gaps. Actual layout/inset fixes and explicit
  IME/composition waits yielded 9/11, then 10/11, then all 11/11 plus both staged
  force-stop checks with no skips. Font/density/rotation were restored. A normal
  rerun initially passed 10/11 because a navigation action raced keyboard
  dismissal; corrected the wait instead of bypassing real UI submission.
  Final restored normal-layout helper run at 2026-10-09 09:04:54 UTC passed all
  11 ordinary tests/0 failures/0 skips, both actual force-stop stages and cold launch.
- aapt2 inspected release manifest/resources: code 2/version 0.4.0-chat-mvp,
  SDK 36, disabled backup/cleartext and full backup/transfer exclusions. Debug
  had exactly the three documented local HTTP hosts. Release optimization renamed
  XML entries, so the first resource-path query failed; the resource map resolved
  the actual entries and their inspections passed. PowerShell script syntax,
  git diff --check and UTF-8/whitespace/local Markdown link checks passed.
- Final cleanup verified removal of the temporary credential and synthetic
  encrypted session/journal, absence of the helper listener, restored emulator
  font/density/rotation and successful shutdown of the session-created emulator.

Checks skipped/blocked and reason: baseline's 52 pytest skips reflected missing
PostgreSQL/SQLite lock variants; final dedicated fixtures left only the two expected
SQLite skips. No physical device was attached. S24 FE/Android 16 install, real
network interruption, release HTTPS, real Ollama/known-memory demonstration,
TalkBack/hardware keyboard/manual visual/IME/copy selection and API 26 testing
remain unperformed. Web checks were skipped because web behavior was unchanged.
No unavailable check is recorded as passing.

Windows/PostgreSQL/device/model evidence: Windows 11, Python 3.12.10, pinned JDK
21.0.12.1+1, Gradle 8.13, AGP 8.11.1, Kotlin 2.2.21, Compose BOM 2025.10.00,
SDK 36/minimum 26. PostgreSQL fixtures were real dedicated test schemas. Emulator
was Android 17/API 37/WHPX; landscape density 540 on 1080×2400 gives smallest
width 320dp. HTTP was the actual migrated ADA server with disposable SQLite,
ephemeral synthetic owner, explicit test evidence and FakeProvider. Delivery loss
was simulated after a real commit; process death between stages was real. No
production data, real Ollama generation, latency/GPU/battery measurement or
physical-phone outcome is claimed.

Remaining issues: target verification listed above; this is an implemented,
locally checked MVP, not a completed signed/distributed release. Prior validation
evidence remains historical. Next eligible checkpoint: only separately selected
work, such as Phase 07 memory forms or Phase 05 admin authorization. Stop at
Phase 04; no later implementation, commit, deployment or external message.

### 2026-10-09 UTC — Phase 05 checkpoints A–C — base b828192 + working tree

Scope: only plans/phase-05-admin-monitoring-api.md. Read root/scoped instructions,
README/architecture/current-state/standards/workflow/status and actual source,
OpenAPI and tests first. Phase 03 prerequisite was present; starting Git tree was
clean. No delegation, later phase, deployment, application DB migration or actual
user grant was performed. Earlier work-log entries remain historical.

Changed behavior/files: add explicit server admin grants, fixed-field rolling audit
and serializing state row, six typed metadata GETs, bounded indexed filters/window/
pagination, SQL JSON scalar retrieval summaries, rate-limited/no-store monitoring,
pre-response audit/current-role recheck, sanitized DB/provider/audit failures and
cached generation-free Ollama health. Preserve private owner APIs, request IDs,
frozen prompts, evidence/replay and one-worker semaphore. Safe tag/error allowlists,
null/zero distinction and explicit unknown GPU/throughput are documented. Add
operator/API guide; update current docs/plans and export OpenAPI/web DTOs only.

Data/API/prompt changes: new migration 0004 after immutable 0003; no implicit grants
and no edits to released 0001–0003 (baseline/final SHA-256 matches). Local grant-admin/
revoke-admin take UUIDs and audit atomically. Audit uses real HTTP principal IDs
or a reserved trusted local-operator ID; no individual human attribution is claimed.
Audit is bounded to 10,000 logical rows/30 days, lazily pruned on audited operations;
queries hide expired rows. Monitoring allows 60/principal and 600/global calls per
sliding minute, with bounded/suppressed throttle audit volume. Existing 21 paths
remain identical in OpenAPI; existing schema comparison shows only an additive
admin_monitoring capability. No input fingerprint/prompt upgrade/auth-token change.
FastAPI minimum is now 0.121 for function-scope dependencies; pinned 0.142.4 and all
lockfiles remain unchanged. The old upgrade-smoke expected target head is now 0004.

Checks actually run and results:
- Baseline pytest -q: 65 passed/53 skipped/1 existing warning. Dedicated baseline
  scripts/test-postgres.ps1: 116 passed/2 expected SQLite lock skips. Ruff lint and
  format clean for 39 files.
- Final ordinary pytest -q: 80 passed/69 skipped/1 existing warning. Final dedicated
  scripts/test-postgres.ps1 with process-local ADA_TEST_OLLAMA_HEALTH=1: 147 passed/
  2 expected SQLite lock skips/1 existing warning (38.06 s). Initial implementation
  dedicated run was 137 passed/4 skipped; later interim real-probe run was 143 passed/
  2 skipped. These are separate actual runs, not reused baseline evidence.
- After the final bare-model-name/latest matching refinement, the affected mocked
  cached/failure probes and actual local Ollama cases reran: 4 passed/25 deselected
  on SQLite/PostgreSQL. Final Ruff lint/format: passed for 46 files.
- Tests cover populated 0001/0003 upgrades and alembic check, immutable replay/prompt/
  token snapshots, composite duplicate IDs, owner-only access, every admin route's
  unauthenticated/ordinary/granted/revoked cases, forged claims and model expression,
  atomic audit failure, parallel grants/revocation during network I/O, index EXPLAIN,
  filters/pagination, aggregation/null/zero values, actual evidence-summary leakage,
  legacy traces, retention/rates, unavailable DB/audit/provider and bounded probes.
- Actual socket HTTP/CLI subprocess flow passed on disposable SQLite and PostgreSQL:
  one-worker loopback server, actual grant/revoke commands, fake-model request,
  cross-owner metadata, private owner-only 404 and immediate revocation. Synthetic
  body/token/digest scans of runtime output passed. Actual local Ollama GET /api/tags
  probes passed; ADA request counts unchanged and no generation invoked. Connection
  pool assertions in mocked probes verify no open DB transaction during network I/O.
- OpenAPI regenerated, all existing paths/schemas compared against pre-change export,
  closed admin response schemas validated against HTTP responses, released migration
  hashes checked, git diff --check passed. Temporary schemas cleanup checked.
- Retrieval evaluation scripts ran on disposable SQLite and PostgreSQL: recall@5
  0.8667 both, MRR@5 0.8667/0.8333, exact-evidence coverage 1.0 and zero scope/negative
  failures. Ignored reports under .pytest_cache retain this run's synthetic evidence.
- Web: npm ci installed 270 locked packages (audit 0 vulnerabilities); generated DTO
  check, typecheck, lint, 28 unit tests, production build and 3 Chromium tests passed.
  Browser tests include keyboard/narrow foundation and actual migrated SQLite HTTP.
  Final regenerated int64 DTOs passed contracts:check/typecheck/lint. No dashboard
  transport, screen or workflow was implemented. Package lock remained unchanged.
- Early collection failed on an omitted Boolean import; it was fixed. A streamed
  probe test initially used an already-consumed MockTransport response; the fixture
  was corrected to a byte stream and tests passed. Interim Ruff format failures were
  corrected and final checks passed. Standalone PostgreSQL evaluation initially
  lacked ADA_TEST_DATABASE_URL; a process-local dedicated URL rerun passed. A shell
  quote error in DB-version inspection was corrected with a single-quoted Python
  here-string; the actual metadata read then passed. No credentials were printed.

Checks skipped/blocked and reason: ordinary-run PostgreSQL/SQLite-lock/opt-in skips
are distinct from the final dedicated run's two expected SQLite exclusions. The
legacy standalone smoke script needs an old Phase 1 tree and was not run; populated
upgrade/replay tests plus the new socket/CLI test ran instead. Android/emulator/
physical-phone checks were skipped because Android source/themes were unchanged.
No production migration/grant, release/private HTTPS, actual inference/citation,
GPU/throughput, sustained monitoring load or backup/retention measurement ran.

Windows/PostgreSQL/device/model evidence: Windows workspace, Python 3.12.10,
PostgreSQL 17.11 (dedicated ada_phase2_test with disposable schemas), existing pinned
Python/Node/npm/browser tools. PostgreSQL server reports Debian 17.11, not a native
Windows database build. Backend fixtures separately exercise SQLite. Actual local
Ollama metadata was read only; fake model used for socket/browser generation tests.
Synthetic timings and null performance fields are not real-model performance data.
All subprocess servers were stopped and temporary schemas disposed. Environment
probe flags/test URLs were scoped/restored; production configuration was unchanged.

Remaining issues: install migration 0004 into the intended backed-up application DB
and intentionally grant the chosen account when installation is requested. Verify
HTTPS/target operations, sustained polling/audit contention and real performance
separately. Preserve prior physical S24 FE/Android 16/release/accessibility limits.
See STATUS and docs/ADMIN-MONITORING.md for operational role/retention boundaries.
Next eligible checkpoint: separately selected Phase 06 admin web dashboard; stop
at Phase 05 now. No deployment or later implementation is authorized/performed.

Final record review at 2026-10-09 10:01:10 UTC: UTF-8/NUL checks passed for all
29 changed/new files; relative links passed for 13 Markdown documents. Final
git diff --check passed and disposable test/evaluation schema cleanup was rechecked.

### 2026-10-09 — Phase 06 checkpoints 0/A–D — base b828192 + preserved Phase 05 working tree

Scope: implement only phase-06-admin-web-ui.md, including its user-added palette
checkpoint. Read root/plans/web instructions, README/architecture/current state,
standards/workflow/status/UI-SPEC/phase and current source/OpenAPI/tests. Verified
Phase 03 scaffold, six implemented Phase 05 admin routes and migration head 0004.
Preserved all pre-existing Phase 05 and user plan edits. No subagents or later
phase work, application DB migration, real account grant, deployment or messages.

Changed behavior/files: HttpAdminApi projects safe typed metadata only; AdminSession
verifies admin-me, holds credentials outside caches and fences/clears/aborts state
on identity change or 401/403. `/admin` sign-in/overview/provider/request/detail/
audit/Settings routes now call actual APIs. Query keys include server/principal/
epoch/filters and composite owner/request identity. Views use server pagination,
bounded UTC filters, actual counts/coverage/timeline/retrieval budgets and explicit
legacy/unknown/zero/unavailable/degraded/stale states. Polling is 30-second visible
only, without automatic retries, with a session Retry-After cooldown. Text stays
escaped; no private chat/prompts/quotes/retrieval endpoint or production fixture.

Settings defaults to Oxford Blue #002147, with Dark Red #350616 and Olive Green
#3c4c24; each has light/dark/system brightness and standard/large text. Only those
enum preferences use localStorage. Native labelled controls, skip link, captions/
column headers/scrollable table regions and stable focus support keyboard/zoom.
Configuration/audit are read-only; no operational write controls or invented charts.
Updated web/root READMEs, architecture/current state/status/phase and references.

Data/API/prompt changes: none. SHA-256 comparison matched all **10** Phase 06
baseline files (server API/monitoring/admin/models, exported OpenAPI, Python lock
and migrations 0001–0004). Web package lock/pins stayed unchanged. Phase 05
uncommitted additions remain present; they are not new Phase 06 server changes.
No capability/schema/prompt/replay/provider contract changed. New browser helper
and seven guard tests operate only on dedicated PostgreSQL disposable schemas;
existing Android/SQLite helper behavior is unchanged.

Checks actually run and results:

- Baseline ordinary pytest: **80 passed/69 skipped/1 existing warning** (17.68 s).
  Ruff lint/format passed for 46 files. Web contracts:check/typecheck/lint/unit/
  build/e2e passed: **28 unit**, **3 Chromium** foundation tests.
- Clean npm ci installed **270 locked packages**, audit **0 vulnerabilities**.
  Contracts check, typecheck/lint, **43 interim unit tests** and build passed. Unit
  invariants cover current/late revoked auth, switch/abort/cache cleanup, Retry-After
  including sign-in/navigation, hidden polling, stable focus, composite detail keys/
  response identity, allowed-field projection, int64 precision, filters/back/empty
  states, literal model text, null/zero/unknown/legacy metadata and preferences.
- Actual development-browser intermediate run: **4/4 passed**, followed by a
  **5/5** run (15.4 s) after the escaping test was scoped to rendered main. Built-SPA
  same-origin preview (`ADA_WEB_BUILD_SMOKE=1 npm run test:e2e`) passed **5/5**
  Chromium tests, **14.2 s** initially. `/admin` deep-route fallback/assets and fixed `/v1`
  proxy use real one-worker ADA HTTP plus migrated dedicated PostgreSQL schema.
  Actual sign-in, ordinary denial, local grant/revoke, second operator switch,
  stale-state removal, two owners sharing UUID, pagination, legacy/known summaries,
  recorded zero tokens, failed request and audit are server/DB evidence. 401/429/
  503 and unknown/degraded tags are explicitly intercepted UI fixtures.
- Successful test chat seeds use FakeProvider through owned APIs. A real local TCP
  refusal produces a recorded provider_unavailable failed request and unhealthy
  provider metadata; it does not exercise successful inference. Separate opt-in
  local Ollama **GET-only** health tests passed **2/27 deselected** on SQLite and
  PostgreSQL, unchanged request counts. No real inference/GPU/throughput test ran.
- Keyboard skip link/form feedback/main focus/table traversal, refresh focus,
  390px layout, 200% CSS zoom and system-media preference checks passed. All six
  palette/brightness combinations passed checked semantic text/muted/button 4.5:1
  and focus/boundary 3:1 thresholds. Wide blue/light, wide red/dark and narrow
  olive/light signed-out Settings captures were visually inspected. No credentials
  or monitoring identities appeared in them; no credentialed capture/trace/video.
- Final ordinary pytest: **87 passed/69 skipped/1 warning**, **20.15 s**. Targeted
  browser-fixture safety: **7 passed**. Dedicated scripts/test-postgres.ps1:
  **152 passed/4 skipped/1 warning**, **44.21 s**. Skips: two expected SQLite row
  locks and two opt-in real-health cases, the latter checked separately as above.
  The full suite exercises schema/populated upgrade/drift/replay/ownership,
  monitoring role/rate/concurrency/audit failures and real socket/CLI boundaries.
  Ruff lint/format passed for **48 files**.
- Corrected interim failures: mock literal types and an ambiguous unknown label;
  helper .env resolution from the web cwd caused DB authentication failure (fixed
  root resolution, sanitized errors); audit selector matched a hidden option;
  production contrast parser omitted 3-digit minified hex; final dev escaping
  assertion matched Vite's own inline script (scoped to rendered dashboard main).
  None of these failures or required assertions were suppressed. Existing
  Starlette/httpx, whatwg-encoding and NO_COLOR notices remain separate warnings.

Checks skipped/blocked and reason: Android/emulator/physical S24 FE tests because
Android is unchanged. Manual screen-reader/full assistive review, Firefox/Edge/
other browsers, real HTTPS hosting, target-network/offline recovery, production
data sizes, sustained polling/audit/performance are pending. CSS zoom/semantic
tests are automated evidence, not manual assistive-device certification.

Windows/PostgreSQL/device/model evidence: Windows/Python 3.12.10, PostgreSQL
17.11 (Debian server on this host) using dedicated ada_phase2_test and disposable
schemas; pinned Node 24.12.0/npm 11.6.2 and Playwright Chromium. Fixture successes
are fake-model; connection-refusal failures and local metadata probes are actual
network evidence. No synthetic timings imply real-model or production performance.

Remaining issues: intended Phase 05 application-DB install and real UUID role grant
remain a separately requested installation step. Release HTTPS and manual/browser/
load checks remain visible in STATUS. Preserve prior physical-phone/Android limits.
Next eligible checkpoint: only a separately selected later phase. Stop at Phase 06;
no deployment or operational write controls were performed.

Final review follow-up at 2026-10-09 20:09:58 UTC: two new regression tests failed
before fixing millisecond loss when reapplying a returned pagination window and
chat-submission wording inherited by monitoring errors. Date inputs now preserve
seconds/milliseconds and the admin adapter uses fixed read-only error messages.
Malformed non-string provider health states are rejected at decoding. After these
refinements, typecheck/lint, **45 unit tests**, build and **5/5** production-build
Chromium tests passed (**14.3 s**). Server/OpenAPI/schema/locks remain unchanged.

Final verification/cleanup at **2026-10-09 20:13:52 UTC**: added actual-browser
reapplication of frozen millisecond filter bounds; final dev **5/5** (**15.4 s**)
and preview **5/5** (**14.6 s**) passed. Measured Oxford Blue input-background
border contrast was **2.9601:1**; a small border-color adjustment raises it to
**3.1998:1**. Typecheck/lint/build and the final **5/5** built-SPA browser run passed
(**14.5 s**) with input-background boundary coverage for all six palette/mode
combinations. Unit suite remains **45 passed**; CSS/test-only follow-up did not
change Python/server behavior. UTF-8/NUL checked **53 changed/new files** across
preserved Phase 05 + Phase 06; **53 relative links/14 documents**, git diff --check,
all **10** baseline SHA-256 values and unchanged web lock passed. Final disposable
browser/suite schema count was zero; all task API/Vite/preview listeners stopped.
Appearance artifacts are ignored signed-out local captures; no credentialed
recording was retained. No production data/grant/deployment or later phase changed.

### 2026-10-09 — Phase 07 checkpoints A–D — base b828192 + working tree

Scope: only Android memory/evidence/correction and static personality screens.
Preserved all prior Phase 05/06/user working-tree changes. Read requested/scoped
instructions, current source/OpenAPI/migration head and test baseline first;
Phase 04 and existing memory/personality endpoints met prerequisites. Stop here;
no later feature, deployment, production migration or real-account grant.

Changed behavior/files: MemoryController/MemoryState/MemoryScreens and ChatApp/
ChatViewModel navigation, owned scope/claim/source pagination, current/as-of/
history, exact source detail and replacement links. Remember/correction forms
preview annotation/value/time/evidence before explicit Save. Read-only UTF-16
selection converts to code points without altering source bytes. User trust,
scope, SHA-256 and quote checks reject model-source promotion. Effective intervals
and future superseded rows follow server semantics; competing assertions are
advisory and loaded slot grouping avoids unrelated pairwise comparisons.

PendingMemory/SecureSessionStore add immutable owner/scope reservations and a
durable returned-note stage, preserving original IDs/input across interruptions.
401 halts writes and clears private state, including a late same-session read
from an old view. Conflicts/validation retain input for checking/identical replay;
explicit recovery discard deletes no remote evidence. Failed secure commit stops
POST; failed cleanup blocks a new write. Original chat citation maps never change
after correction. Settings exposes all current static enums/name, creates new
profiles for new conversations and keeps verified selection beyond page one.
Existing personality/prompt snapshots and explicit supported upgrade remain frozen.

Data/API/prompt changes: only additive encrypted local record v2; reads v1
credential/chat recovery with unchanged file/key/AAD and a bounded 128 KiB record
for two concurrent journals. Token rotation retains both only for verified same
server/owner; switch/logout/401 clears them. Form drafts stay in ViewModel memory
through rotation, not plaintext saved state. Android versionCode 3/name
0.7.0-memory. No server/OpenAPI/migration/prompt/dependency changes; all 31 captured
baseline hashes match, including released migrations and current locks/catalog.

Checks actually run/results:

- Baseline pytest 87 passed/69 skipped/one existing warning. Android unit/lint/
  debug tasks succeeded with cached unit/lint tasks identified as up-to-date.
  Ruff lint/format passed for 48 files at baseline and final review.
- Invariants added before write expansion: 1 expected transport-code red test,
  9 expected journal red tests, then 26 contract/HTTP and 22 storage focused tests
  passed. Later regression checks failed before fixes for changed-after-commit
  recovery, late 401 and off-page profile selection. Updated an old creation test
  to select an actually owned profile under the strengthened guard.
- Final Android unit/lint/debug/unsigned release/test-APK build passed: 98 unit
  tests, zero failures/skips; lint zero errors/14 existing dependency notices.
  Repeated after a real emulator selection defect; final full build passed again.
  A transient Windows R.jar lock was resolved by stopping Gradle/rebuilding.
- scripts/test-postgres.ps1: 152 passed/4 skips/one existing Starlette/httpx warning,
  41.08 seconds. Two SQLite row-lock and two opt-in provider-health skips remain;
  no skipped case was presented as executed. No production data/schema change.
- First emulator: 19 passed/2 failed. Pinned Compose collapses readonly selection
  on focus loss: Preview now reserves the reviewed span before clearing focus.
  The other failure was a test IME/navigation race; explicit keyboard dismissal/
  nav wait resolves it. No failing check was disabled or suppressed.
- Final emulator script: 21 passed/zero skips, followed by 2 original chat and 2
  new memory actual force-stop stages passed. Four new synthetic Compose flows
  use injected fixtures; four new memory tests exercise real authenticated HTTP
  and migrated disposable SQLite. Unicode/replay/conflict/denied IDs/model trust,
  future history, correction end boundary, frozen personality and original saved
  fake-chat citations passed. Long evidence/validation focus passed through the
  production restored memory UI. Note-success/claim-failure recovery retains exact
  source/claim IDs/input and verifies one note/claim after explicit Resume.
- APK policy/version inspection and PowerShell script parse passed. Release is
  unsigned; no cleartext host exception or backup. Debug has only its three
  documented hosts. Markdown/link and diff/encoding review are recorded in STATUS.

Windows/PostgreSQL/device/model evidence: pinned JDK21/Gradle8.13/SDK36, Android
17/API37 WHPX emulator, 480×320 dp landscape with 1.5× system text. This is local
emulator verification, not the user's Samsung S24 FE/Android16. Test server is
one-worker loopback with explicit FakeProvider; no actual Ollama generation was
performed for this phase. Prior actual-model evidence remains historical above.

Final cleanup at 2026-10-09 22:30:46 UTC: temporary app-private credential absent,
disposable HTTP listener stopped, display/font settings reset, task emulator
shut down. Debug cold launch passed. No private screenshot/recording retained.

Checks skipped/remaining issues: physical phone is not attached; trusted release
HTTPS, TalkBack/hardware keyboard/manual visual/selection review, API26 behavior,
actual-server token/network interruption and real Ollama/source-quality smoke
remain target checks. Admin web checks were not rerun because web code is unchanged
in this phase. Intended application migration/HTTPS setup remains outside this
client implementation. Optional retrieval preview/search was omitted; no document
upload, extraction/proposals, mood/relationship learning, tools or deployment.

Next eligible checkpoint: Phase 08 only if separately selected; all later phases
remain planned. Phase 07 target verification remains visible in STATUS.

Final documentation/encoding review: 43 Markdown files/59 local links all resolve;
79 combined preserved Phase 05/06 + Phase 07 changed/new text files are UTF-8/NUL
clean, 31 baseline hashes still match and later phase files are unchanged.
Repository-configured git diff --check passed. A preliminary override disabling
autocrlf treated existing CRLF endings as trailing whitespace; the correct check
used the repository's normalization, without rewriting preserved files.

## 2026-10-10 UTC — admin login repair and Phase 08 — base `1ca228a` plus working tree

Scope: fix the reported admin login failure, then implement only Phase 08
text/Markdown checkpoints 1–4. Required/root/scoped instructions, current source,
OpenAPI, migration state and test baselines were read before changes. Phase 2 and
Android Phase 03/04/07 prerequisites existed. No later phase or Phase 08 deployment.

Changed behavior/files: safe fixed admin readiness guidance, without displaying
raw error bodies; new document service/API/contracts and migration 0005; exact
chunks and native lexical projection; typed imported document retrieval/cards;
Android Documents, exact preview, explicit upload/version/excerpt reads and
encrypted same-ID recovery; OpenAPI/web DTO export and related tests/corpus/docs.
Server/Android/web dependencies, locks, wrappers and catalog remain unchanged.

Data/API/prompt changes:

- Owner-bound raw blobs and upload fingerprints retain exact UTF-8 content,
  metadata, availability and stable source/new version identities. Reserve, parse
  outside transactions, validate then atomically publish all version/chunk/index
  rows. Failed/processing receipts remain private with no partial searchable text.
  Quotas count failures; 30-second leases and three attempts fence explicit replay.
- Migration 0005 follows byte-preserved released 0001–0004. Imported/untrusted
  evidence cannot support the existing user-claim writer. Dedicated authenticated
  raw/status/version/chunk routes preserve legacy source DTO trust enums.
- `use_documents` defaults false and requires memory enabled. Original hashes,
  claim arrays, exact v3 prompts and completed replay survive. v3 claim retrieval
  remains supported; v4 document context requires explicit audited upgrade for
  old conversations. New conversations freeze v4. D cards/snapshots are separate,
  owner/scope/publication/availability checked before candidates/context, and
  complete excerpts share existing budgets. Model I/O remains outside transactions.
- Android `0.8.0-documents`/versionCode 4 uses a stricter 64 KiB upload bound and
  encrypted record v3/256 KiB. It reads v1/v2, keeps exact pending chat/memory/document
  IDs/bytes, verifies identity and never automatically writes after restoration.
  Current capabilities gate controls; old request cards retain original versions.
- PDF checkpoint explicitly deferred. No OCR, archives, remote fetch, embeddings,
  extraction/promotion, new dependencies or automatic retention/deletion service.

Admin repair evidence and authorized application change:

- Read-only configured-database diagnosis found head 0003. In-process liveness
  200/readiness 503 reproduced `database_not_ready`; admin policy requires migration
  0004 and an explicit existing-account grant. Browser origin is the documented
  same-origin Vite proxy. No active 8000/5173 listener was available to verify the
  user's actual browser session.
- User explicitly selected account `gourishankar`. Unique existing-name lookup
  resolved its exact UUID; the server grant used that UUID, not name-based authority.
  A private custom-format pg_dump backup was validated with pg_restore listing
  before mutation. Native Windows path output attempts failed, with no DB mutation;
  Python-owned binary streams produced the verified 69,300-byte archive.
- At 03:51:22 UTC the configured application DB upgraded **0003→0004 only**, with
  the explicit audited admin grant. Existing table row counts were preserved.
  No private chat/source read, token rotation or provider generation was performed.
  The backup stays outside the repository. No secret/DSN is recorded here.
- **0005 is not installed in that application database.** Running this new source
  requires a separate backed-up 0005 installation and one-worker restart. The
  requested login repair and Phase 08 source readiness are distinct. No live
  user-browser success is claimed. Known web readiness errors now explain the
  operator action; unknown/private/HTML/malformed bodies remain generic.

Checks actually run and results:

- Initial pytest: **87 passed/69 skipped**, 17.78 seconds; Ruff **48 files** passed.
  Initial dedicated PostgreSQL suite: **152 passed/4 skipped**, 39.99 seconds.
  Existing web 45-unit/contract/type/lint baseline passed. Android baseline
  **98 unit tests**, no failures/skips, lint/debug build passed with all 53 tasks
  executed; evidence 03:43:30 UTC. Existing warning/notices remain visible.
- Failure tests preceded expansion: new API had three expected failures plus
  unconfigured PostgreSQL skips; storage/retrieval initially failed collection
  before models existed. Two synthetic retrieval fixtures were corrected for
  max-chunk size/date eligibility. Seven Windows-name tests and a line-end check
  failed before fixes; a temporarily mismatched evaluator line rule was corrected.
  Web had two expected readiness failures before implementation. Android journal
  initially had five expected failures/one rejection pass. Two later Android
  receipt/content-integrity regressions failed before strengthening validation.
- An early full ordinary run had **1 failed/122 passed/99 skipped** due to a stale
  admin head assertion; it was changed to the actual supported-head invariant.
  Early combined PostgreSQL run: **217 passed/5 skipped** before review additions.
  Storage focused PostgreSQL/SQLite: **71 passed/2 expected SQLite lock skips**;
  retrieval/compatibility/evaluation: **50 passed/2 expected SQLite shared-lock
  skips**. Portable corpus-provenance test: **1 passed**.
- Final ordinary `pytest -q`: **137 passed/114 skipped**, 33.96 seconds. Final
  `scripts/test-postgres.ps1`: **244 passed/7 skipped**, 69.46 seconds. Seven skips:
  five SQLite concurrency variants that require PostgreSQL row/shared locks and
  two opt-in real-provider health cases. Full PostgreSQL counterparts ran. Ruff
  lint/format: **58 files passed**. Existing Starlette/httpx warning remains.
- After the complete run, stronger response OpenAPI validation and actual HTTP
  upload→D citation→new version→old replay assertions were added; affected API
  rerun on SQLite and dedicated PostgreSQL: **6 passed**, 3.73 seconds. No backend
  runtime change followed the complete suite.
- `scripts/evaluate_documents.py`: nine versions/five positive/six negative
  queries; public repository README first paragraph at `1ca228a` copied for two
  synthetic owners plus seven synthetic inputs. SQLite and PostgreSQL recall@5,
  MRR@5/exact evidence all **1.0**; zero known-excerpt/isolation/negative failures.
  Existing PostgreSQL claim evaluator recall/MRR **0.8667**, exact **1.0**, zero
  isolation/negative failures. Small deterministic lexical measurements are not
  production latency, real inference or answer-entailment evidence.
- Web fresh `npm ci`: **270 packages**, audit **0 vulnerabilities**, existing
  whatwgencoding notice. Contract generation/freshness, typecheck/lint, **51 unit
  tests**, build passed. Dev Chromium initially **5 passed**. Added readiness test
  then final production-build Chromium **6 passed**, 18.2 seconds, 04:01:58 UTC.
  Synthetic 503 precedes real authenticated disposable-PostgreSQL sign-in; focus,
  token cleanup/cooldown/no silent retry and actual grants/revocation are checked.
  A root export command used the web cwd once and failed to locate `.venv`; the
  corrected root command exported successfully. No check was counted from that
  failed invocation. No credentialed screenshot/trace was retained.
- Final Android unit/lint/debug/unsigned release/test-APK builds: **120 unit tests**,
  zero failures/skips, lint zero errors/14 existing dependency availability notices.
  First small-layout emulator run: **21 passed/3 failed**, due to actual safe error
  code mismatch, an emulator/server clock assumption and preview text semantics.
  Second: **22 passed/2 failed**, due to a same-owner cross-scope test expecting 404
  where the declared conflict is 409, and an existing correction UI IME race.
  Corrected expectations/synchronization preserve contract/assertions. Final
  complete emulator/process-stop evidence is appended below. A transient adb
  offline install after daemon restart was retried on the explicit emulator.

Read-only final compatibility review against `1ca228a`: 27 original OpenAPI
paths/31 operations/43 schemas preserve existing parameters, fields, requirements,
enums, security and response definitions. Seven schemas add optional fields;
seven paths are new. Export matches actual routes. Released 0001–0004 have no Git
diff; retained v3 AST prompt string is byte-identical. Four legacy option/hash
cases match, including explicit `use_documents=false`. Ownership, historical
version exclusion, trust rejection, atomic publication and frozen traces were
reviewed without further runtime edits or a blocking defect.

Windows/PostgreSQL/device/model evidence: Windows host, Python 3.12, pinned JDK21/
Gradle8.13/SDK36, Node24.12/npm11.6.2. Dedicated disposable PostgreSQL schemas and
migrated SQLite were used for tests. Emulator is Android17/API37 WHPX, small
480×320 dp landscape and 1.5× text. Explicit FakeProvider HTTP is real API traffic
with synthetic owners/content, not real Ollama generation. A physical device
briefly appeared then disconnected before allowed read-only properties could
verify identity; no phone install/launch/settings/data action was performed.

Checks skipped/remaining issues: physical S24 FE/Android16 install/connect/upload/
cited-source/version/recovery/token checks, release trusted HTTPS, TalkBack/manual
visual/keyboard/IME/file-picker review, API26 behavior and real-model known-source
verification remain. Live-provider health checks were not opted in. Browser HTTPS,
manual accessibility/other browsers and operational load/backup-restore exercises
remain. Application 0005 installation is intentionally unperformed. Raw blobs,
failed receipts and snapshots are retained within quotas without an automatic
cleanup/delete service; PDF and later features are explicitly deferred.

Next eligible checkpoint: Phase 09 only if separately selected. Stop at Phase 08;
do not treat target checks or this implementation as deployment authorization.

### 2026-10-10 UTC — Phase 09 entities and aliases — 1ca228a + preserved Phase 08 tree

Scope: only the separately selected scoped identity milestone. Required planning,
root/client instructions, current source/OpenAPI/migration/test state and actual
Phase 03/current Phase 2 prerequisites inspected before implementation. Existing
uncommitted Phase 08 work was preserved. No later phase or deployment is included.

Changed behavior/files: `entity_models.py`, `entities.py`, typed entity contracts/
router, additive migration 0006, optional explicit memory reference/link history,
authorized alias retrieval/conflict grouping and frozen resolution. Existing
Android Memory hosts EntityController/EntityScreens with duplicate review, aliases,
rename, explicit self, subject link/clear, preview/confirmed merge and undo. Exact
operation/body recovery extends the existing Keystore record to v4/256 KiB and
preserves older journals. Old source cards keep original entity interpretations;
recorded retrieval shows ambiguous alternatives. OpenAPI/generated web types and
current docs/capabilities/gates updated. Dependencies/wrappers remain unchanged.

Data/API/prompt changes: no inferred backfill. Owner/scope composite constraints,
exact NFKC/case/whitespace policy, permitted collisions, explicit candidate/self
selection, retained historical intervals/lineage/receipts and scope row locks.
Every write reserves one operation UUID with frozen 200 replay/201 new receipt;
changed inputs, foreign IDs, stale previews, redirect cycles and quota failures
cannot produce a partial audit/side effect. Merge does not move original evidence.
Missing correction references remain null and preserve legacy fingerprints.
Ambiguous roots are withheld before ranking/context; truncation is conservative.
v4/current and v3 claim prompts, old traces, hashes and completed replay survive.

Checks actually run and results:

- Fresh backend baseline: ordinary **137 passed/114 skipped**, Ruff 58 files.
  Initial PostgreSQL preparation failed on refused local connectivity without
  executing tests. Started the existing compose `db` service and reran against
  the dedicated test database: **244 passed/7 skips**, 198.07 s. No application
  migration was run. Android baseline unit/lint/build succeeded; its 121-unit
  artifact was cached and is recorded as such.
- Full changed ordinary pytest **150 passed/129 skipped**, 185.74 s; full dedicated
  PostgreSQL/SQLite **271 passed/8 skips**, 304.92 s. After two new history/truncation
  tests, the final affected entity/storage/history/corpus/document-upgrade suite
  was **35 passed/1 SQLite lock skip**, 47.21 s. Actual PostgreSQL foreign-key,
  opposite-merge row-lock, populated upgrade/check/downgrade and old replay checks
  passed. Offline PostgreSQL 0005→0006 SQL compiled. Final Ruff lint/format check
  passed **112 files**. Existing Starlette/httpx deprecation warning remains.
- Explicit synthetic alias corpus **11/11 on SQLite and PostgreSQL**, zero false
  resolution, isolation and exact-evidence failures. This is deterministic policy
  verification rather than production relevance, truth or model quality.
- Android pinned JDK21/Gradle8.13/SDK36 final unit/lint/debug/unsigned-release/test-
  APK build passed: **134 unit tests**, zero skips; lint zero errors/14 existing
  dependency notices. APK metadata: `0.9.0-entities`, code 5, minimum 26/target 36.
  Actual-emulator script final **25 ordinary passes**, then **2 chat + 2 memory +
  2 document + 2 entity force-stop stages passed** and successful cold launch.
  Real HTTP and production Compose/Keystore are exercised against disposable
  SQLite with explicit synthetic evidence and FakeProvider; no Ollama call.
- Web generated contract/freshness, typecheck, lint, **51 unit cases**, production
  build and **6 production-build Chromium cases** passed. Browser integration used
  disposable PostgreSQL for current grants/denial/revocation and the existing safe
  readiness flow; synthetic provider failures/health remain clearly labeled.
  Final pinned `npm ci`: **270 packages, audit zero vulnerabilities**, with the
  existing whatwg-encoding deprecation notice; post-install contract/type/lint/
  build checks passed. No web runtime behavior changed in Phase 09 beyond types.
- Compatibility audit: **34 old paths/all operations and 48 schemas** retained;
  original fields/required lists/parameters/security/response references unchanged.
  Optional additions in six schemas and 13 new paths. **76 protected hashes**
  matched the phase-start capture, including prior 0001–0005, original fixtures,
  prompts and pinned dependencies/wrappers/later phases. Diff whitespace check
  passed with Windows autocrlf notices. No old validation evidence was rewritten.

Intermediate failures preserved: missing entity routes and alias expansion were
red before implementation. An optional-reference DB argument was fixed. Empty
0006 rollback required a document-upgrade test to restore head after 0005 correctly
refused data loss. Android journal/interface/UI syntax and test constructor
compilation errors were fixed before successful reruns. Initial emulator **23/25**
passed; lazy scrolling and partial-label assertion were corrected, then **25/25**
passed. Document force-stop resume subsequently reached an off-screen D quote and
failed (including a run compiled before the final source-scroll fix); the final
complete run passed all eight stages. Synthetic history tests corrected a route
and citation-producing provider fixture. Read-only operator-check shell quoting,
schema column and case assumptions were fixed without any database write.

Carryover evidence: preceding Phase 08's 120-unit result remains historical. Its
late 121-case artifact compiled, but its last final document resume/emulator work
was unfinished at the phase boundary. The Phase 09 regression now closes that
automated recovery check on code 5, including late SAF identity/draft fencing and
document source cards. Prior 24 ordinary and four chat/memory staged passes plus
the failed document resume remain recorded separately.

Windows/PostgreSQL/device/model evidence: Windows host/Python3.12, pinned JDK21,
Gradle8.13/SDK36, Node24.12/npm11.6.2. Task-created Android17/API37 WHPX emulator,
480×320 dp landscape and 1.5× text. No physical-phone action or actual-model run.
Final read-only application inspection found schema **0005**, one unambiguous
case-normalized selected account match and one active grant. This phase performed
no application migration or grant; current source needs **0006** separately.
Dedicated test schemas were removed (zero remaining); final cleanup below records
helper/credential/emulator/database state.

Checks skipped/remaining issues: physical S24 FE/Android16 and API26 install/
connect/entity/canonical-source/ambiguity/recovery/token/logout behavior; verified
release HTTPS, TalkBack, hardware keyboard and manual visual/IME accessibility;
actual server/network interruption and Ollama known-source checks. Opt-in provider
health cases were not enabled; SQLite cannot prove PostgreSQL scope locking.
Browser HTTPS/manual accessibility/other browsers, production load and operational
backup/restore remain unverified. Identity histories count toward retained quotas;
no automatic deletion/cleanup, inference, cross-user graph or later feature exists.

Next eligible checkpoint: Phase 10 only after a separate request. Stop at Phase 09;
remaining target verification does not authorize deployment or further milestones.

Final refinement and cleanup, **2026-10-10 10:08:59 UTC**: added a null-character
negative check before encrypted entity reservation. Final build/unit/lint checks
again passed all 134 unit cases; focused real-HTTP entity UI passed one case and
all eight chat/memory/document/entity force-stop stages passed again, with successful
cold launch. This follows the separate full 25-case emulator pass. Clean web
install was followed by successful contract/type/lint/build checks. Expanded audit
matched **85 protected hashes** and verified **57 changed UTF-8/NUL/Markdown-link
files**. A command-local autocrlf override produced CRLF-only whitespace failures;
the repository-configured diff check passed and no line-ending rewrite was made.

Final read-only state: application schema 0005 and selected active grant preserved,
zero disposable PostgreSQL schemas, no helper listener, test credential or encrypted
journal. Emulator display/font reset; task-launched emulator shut down. Existing
compose DB restored to its initially stopped state with its volume/grants retained.
No 0006 application installation or physical-phone/deployment action was performed.

### 2026-10-10 — Phase 10 checkpoints 1–4 — base 13a0cb3 + working tree

Scope: only embeddings and measured hybrid retrieval. Read required/root/plan
documents, actual source/OpenAPI/migrations and fresh baselines. Existing Phase 08
documents and Phase 09 scoped identities met the prerequisites. No new agents,
later phases, model download, application installation or deployment.

Changed behavior/files: new embeddings/provider, derived index models and semantic
service; migration 0007; bounded owned rebuild route; compatible retrieval/chat
integration and capability/trace/candidate fields; new synthetic evaluation corpus/
runner and provider/storage/failure/replay tests. Existing identity downgrade test
now restores newer disposable head before checking schema after a retained-history
refusal. Source/OpenAPI/generated web DTOs, example configuration, current policy,
architecture/plans/contracts and installation docs updated. All prompts, earlier
migrations, Android files, dependency locks/wrappers and later plans are preserved.

Data/API/prompt changes: 0007 adds discardable scope-bound JSON vectors with exact
evidence IDs/hashes and full digest/dimension/index namespace. Bounded history
snapshot/inference/recheck/atomic publication preserves sources and old traces.
`POST /v1/scopes/{scope_id}/semantic-index/rebuild` is owner-only and shares process
generation admission. Exact filtered cosine ranking merges by lexical-first RRF60;
failures use the unchanged baseline. Reserved diagnostics and evidence freeze
across retry/replay. No prompt version, input fingerprint or automatic upgrade.
Semantic is disabled by default because real-model measurements are unavailable.

Checks actually run and results:

- Ordinary baseline 152 passed/131 skipped (215.88 s); dedicated baseline 275
  passed/8 skipped (333.52 s), excluding the two initially added Phase 10 modules.
  Ruff baseline lint/format passed, 67 files. Compose DB was started from stopped.
- Expected missing-module red test; focused 21 passed/4 failed then 23 passed/2
  failed while correcting corpus default binding and entity/document fixture fields;
  all fixed. Affected 32 passed (64.22 s). Full ordinary changed run 171 passed/
  143 skipped/1 old downgrade-head failure (258.16 s), corrected by restoring head.
- Full `scripts/test-postgres.ps1`: **307 passed/8 skipped**, 411.31 s. Final
  affected provider/semantic/storage/evaluation/old-populated-upgrade rerun:
  **37 passed/0 skipped**, 71.85 s. Includes subsequently added connection-pool
  assertions (embedding outside transactions), DB guard, stable evaluation UUID
  ordering and frozen original semantic M/D citations after a new document version.
  Full runtime remains unchanged after that successful full run; final refinements
  affect tests/evaluation. Eight full skips are six SQLite concurrency/lock cases
  and two opt-in health tests, not failures suppressed from the suite.
- Native composite FK rejection, populated 0006→0007/downgrade/re-upgrade/Alembic
  check, historical hashes and completed/failed replay passed. Offline PostgreSQL
  0006→0007 SQL compiled separately. Ruff lint/format passed for 76 files; Python
  compileall and normal repository whitespace check passed.
- Final 13-question fully synthetic comparison on SQLite/PostgreSQL: lexical
  recall@5/MRR@5 0.4286/0.4286; explicit five-component fixture vectors hybrid
  1.0/0.7857; 18/18 exact evidence, zero isolation/negative failures, degraded
  fallback rate 0. Hybrid traced median/max HTTP ms: SQLite 132.229/286.993,
  PostgreSQL 159.884/290.051. Corpus covers historical changes, conflicts,
  ambiguity, imported evidence, foreign owners/scopes and unknown/time negatives.
  No real embedding model, private ADA content or answer entailment was measured.
- Capacity at 256×768: 32 batches, SQLite build/query 2374.736/2493.530 ms and
  10,096,858 peak traced Python bytes; PostgreSQL 2498.062/2366.315 ms and 9,206,837
  bytes. Item 257 falls back/rejects; model vectors are synthetic constants and
  tracing excludes DB/GPU. No production throughput/resource claim.
- `evaluate_hybrid.py` fixture and disabled CLI modes ran on disposable SQLite;
  disabled kept the baseline. Unchanged `evaluate_retrieval.py` CLI retained
  recall/MRR 0.8667, exact evidence 1.0, zero isolation/negative failures. Generated
  output was moved into ignored task artifacts. PostgreSQL comparison ran through
  the reproducible benchmark test, not a separate `--postgres` CLI invocation.
- Web pinned clean install 270 packages/audit zero vulnerabilities; contracts
  generation/check/typecheck/lint, 51 unit cases, build and six real disposable
  PostgreSQL/HTTP Chromium cases passed (21.9 s). Final int64 metadata regeneration/
  typecheck passed. No UI/lock changes beyond generated contract DTOs.
- Compatibility audit: 47 prior paths/all operations and 63 schemas preserve old
  shapes/security/required fields; optional additions in four schemas and one new
  path. 276 protected file hashes match. UTF-8/NUL/Markdown links and whitespace
  checks passed; final complete record/cleanup review is appended below.

Windows/PostgreSQL/model evidence: real PostgreSQL 17 fixtures/disposable schemas
on this host; SQLite supplements them. Local runtime 0.40.1, i9-14900HX/31.62 GiB
RAM/RTX 4090 Laptop 16,376 MiB, observed GPU use 552 MiB. Official docs and registry
manifest checked; selected 300M/768 digest fixed to
85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1; layer bytes
621,875,501 are download metadata. Selected model is absent; actual adapter probe
failed safely before inference with embedding_model_changed. No dependency added.
Initial inline shell probe quoting, fixture assumptions, formatting and patch
context errors were corrected; no private data was printed or test disabled.
Existing Starlette/httpx/npm encoding/terminal color warnings remain separate.

Checks skipped and reason: real embedding load/quality/GPU/CPU measurements (model
not installed), ANN/pgvector (bounded exact design selected), standalone legacy
checkout smoke (populated migration/replay tests instead), Android/emulator/phone
(all Android source unchanged). Prior phone/HTTPS/manual accessibility remains
target evidence, not a fresh result. PostgreSQL CLI mode was not separately rerun;
the benchmark function executed on both actual database fixtures.

Remaining issues: intended application stays at observed 0005 with its selected
grant active; installation needs head 0007. Keep semantic disabled until real-model
quality/threshold/resource measurements support activation. Representative
authorized ADA corpus, sustained load and operational install/backup checks remain.
No application migration, grant/token change, phone action or deployment.

Next eligible checkpoint: target verification/installation is separate; Phase 10
stops with its documented disabled exit. Any later implementation needs explicit
selection. Final cleanup follows below; historical logs are retained.

Final review/cleanup — **2026-10-10 18:59:16 UTC**: compatibility still matches
47 paths/63 schemas and 276 protected hashes. Completed records included in
35 UTF-8/NUL file checks and 14 Markdown documents/68 local-link checks; normal
whitespace and Ruff lint/format (76 files) passed. Application head 0005/selected
active grant unchanged, zero disposable schemas, inspected fixture/API/preview
ports stopped. Existing compose DB restored to its original stopped state without
removing volumes or data. Semantic remains off, model absent, no application
migration, later phase, phone action, external message or deployment.

### 2026-10-10 — Phase 11 checkpoints — 13a0cb3 plus preserved Phase 10 working tree

Scope: only selected-source memory proposals and explicit user review; read all
required/current/scoped instructions, source/OpenAPI/test/migration baselines.
Phases 07/08/09 prerequisites exist. Application head 0005 was inspected, not
upgraded. Prior uncommitted Phase 10 source and validation records are preserved.

Changed behavior/files: proposal/extraction/review contracts/service/API/models,
additive migration 0008, support integrity in fresh retrieval, optional reviewed
provenance, Android inbox/edit/confirm/recovery v5 and admin counts only. New
endorsement evidence preserves original generated/imported trust; exact scoped
review receipts and specific corrections commit atomically. No unreviewed factual
retrieval, automatic extraction/approval, dependency or prompt upgrade.

Data/API/prompt changes: seven owned paths; optional proposal/review/review-v1
capabilities, claim/card provenance and closed admin state counts. Old operations,
origin enums, required fields, write/request hashes and frozen request replay
remain intact. Detailed bounds/compatibility in
[MEMORY-PROPOSALS-AND-REVIEW](../docs/MEMORY-PROPOSALS-AND-REVIEW.md).

Checks actually run: unchanged ordinary 174 passed/144 skipped (268.39 s), real
PostgreSQL/SQLite baseline 310 passed/8 skipped (432.35 s), baseline Ruff 76 files,
cached Android baseline build. Test-first missing service/storage red checks.
Canonical date failures fixed; affected progression 21/1 (24.41 s), 29/1 (39.43 s),
59/1 (72.21 s). Full changed PostgreSQL suite **349 passed/9 skipped** (559.23 s),
then late publication/admin/FK/rollback checks **45 passed/1 skip** (57.96 s).
Populated upgrade/downgrade refusal, Alembic check, owner FK and concurrent
approval passed. Offline 0007→0008 PostgreSQL SQL and compileall passed; Ruff
lint/format 87 files and normal whitespace passed. Web clean locked install
270/audit zero vulnerabilities, contracts/typecheck/lint, **52 unit cases**, build
and **6 real PostgreSQL-backed built Chromium cases** passed (23.7 s).

Android: initial compile and two v5 expectation failures fixed, then **143 unit
cases**, lint 0 errors/14 warnings, debug/test APK build passed (2 m 3 s). Two
further partial-draft/date recovery cases and final gate are pending. Emulator
runs each had **20 passed/6 failed** (5 m 16 s; 5 m 8 s); old chat/document/entity
flows failed, and the new flow first had an incorrect container assertion, fixed,
then failed at empty-claims HTTP check. Diagnostic verification continues; no
recovery-stage pass is inferred after suite failure. Intermediate helper-not-yet-
defined compilation and a Windows-default text-decoding error were corrected;
UTF-8 history was restored, not discarded. Existing runtime/tool warnings remain.

Windows/PostgreSQL/device/model evidence: PostgreSQL 17 dedicated disposable
schemas, SQLite supplement, task-launched headless Android 17/API 37 emulator at
480×320dp landscape/1.5× text. Physical Samsung S24 FE/Android 16 is untouched.
Eight synthetic corpus cases: fixture **5 exact supported proposals/5 explicit
endorsements**, strict-string precision/recall 1 by construction on both DBs.
Real qwen3.8:27b: **4 proposals/4 exact supports/0 failures**, four independent
explicit annotation edits and four endorsements. Strict gold-string precision/
recall 0 because the output field wording differs. It abstained on the tentative
model-output case and the three negatives. First two-case real probe had two
exact proposals/zero endorsements before explicit review edits were implemented.
No representative/private evidence quality or entailment claim.

Checks skipped and reason: standalone older-checkout smoke (populated migration/
replay tests instead), physical phone/HTTPS/manual accessibility and operational
load (separate target environments), deployment/signing/install (unauthorized),
semantic activation/ANN (preserved Phase 10 disabled exact design). Full pytest
skips are seven SQLite locking exclusions and two opt-in provider health probes;
new affected skip is SQLite concurrent review, executed on real PostgreSQL.

Remaining issues: final Android gate, record/compatibility/cleanup review;
application head 0008 installation (observed 0005/grant unchanged), independent
representative model annotation, target phone/HTTPS/TalkBack and sustained load.
Next eligible checkpoint: finish these Phase 11 checks and stop. Later phase,
external messages and deployment require separate explicit selection.

Phase 11 final refinements: strict extraction type tests red (2 failures) before
rejecting boolean confidence/numeric dates; affected 55 passed/1 skip (74.32 s).
PostgreSQL edit-versus-review race passed (1 passed/1 SQLite skip, 0.87 s).
Owner nonce-reuse regression red (1 failure/1 unavailable-PG skip) exposed derived
ID collision; owner namespace was added to proposal/endorsement/claim/link IDs.
Final affected suite **58 passed/2 SQLite race skips**, 74.35 s, includes actual
PostgreSQL and all proposal/extraction/corpus/schema/client contracts. Real-model
corpus run predates these type/namespace refinements; final fixture/DB checks
cover them, and the extraction prompt/transport is unchanged.

Emulator: focused proposal run failed Unreachable (1 failure, 1 m 12 s); the same
synthetic empty list returned loopback 200 in 15 ms. Test helper idle keep-alive
increased from 5 to 90 s; production adapter retry/redirect policy unchanged.
Focused UI flow then **1 passed**, 4 m 17 s, and **ten actual force-stop stages
passed**, zero skips, including lost approval delivery with one claim/endorsement
and original receipt. Temporary safe diagnostics removed; older test files
restored exactly. A separate launch reported timeout despite exit zero, recorded
as a failure; script now requires Status ok after an actual cold launch.
Final Android **145 unit tests**, lint 0 errors/14 old warnings and debug/test APK
build passed (1 m 29 s). Full ordinary emulator/final strict launch still running.

Final contract regeneration/freshness/typecheck passed after schema refinements.
Ruff lint/format 87 files, compileall, 48 old paths/65 schemas and **271 protected
baseline hashes** passed. 62 UTF-8/NUL files, 13 Markdown documents/78 local links
passed. Read-only application 0005/selected active grant unchanged, zero fixture
schemas. Short-idle real-phone/HTTPS reliability joins existing device/manual
quality targets. Final complete record/cleanup remains; no later phase/deployment.

Final publication quota invariant: two concurrent extractions can reserve below
400 before either finishes. The PostgreSQL regression was red (1 failed/1 SQLite
skip, 1.02 s). Publication now rechecks the exact staged batch plus retained rows
under the scope lock, failing the losing batch with zero partial proposals and a
replayable failure receipt. Final affected proposal/extraction/corpus/schema/client
suite: **59 passed/3 expected SQLite concurrency skips**, 78.86 s. The real
PostgreSQL race retained exactly 400 proposals and zero unreviewed claims. This
supersedes 58/2 for the final backend runtime; the earlier full 349/9 run remains
historical evidence. The already-running emulator helper loaded before this last
quota-only guard; its ordinary single-extraction scopes do not hit that guard.
The guard itself ran against actual PostgreSQL. No server contract changed.

Final finished-source ordinary emulator suite: **26 passed, zero failures/skips**,
command duration **21 m 46 s**. Actual HTTP proposal editing, explicit accept/reject
and older chat/memory/document/entity flows passed. The ten separate force-stop
stages and strict cold launch are still running. Android 17 emulator evidence is
separate from the pending S24 FE/Android 16, release HTTPS and real-model targets;
the disposable helper supplies synthetic extraction and 90-second keep-alive.

Phase 11 final result: **ten actual force-stop stages passed**, including the
lost-review-delivery recovery with the original key/receipt and one claim. The
strict cold-launch gate then **failed**; complete emulator script exit **1** is
retained as a failure. The emulator was absent on follow-up, so cold launch has
no successful retry. Final lint/format/compileall/whitespace and old-contract/
baseline-hash/UTF-8/link checks passed. Last read-only application check showed
0005/unchanged selected grant/zero disposable schemas. Application 0008,
S24 FE/Android 16, cold launch, short-idle HTTPS, manual accessibility and
representative model quality remain. The user subsequently selected Phase 12;
this closes Phase 11 implementation without claiming all device gates passed.

Resource follow-up: task emulator/helper ports absent, physical phone left alone,
externally restarted PostgreSQL kept running and application head/grant unchanged.
Automatic approval review blocked removal of five synthetic helper Temp
directories; that cleanup is skipped. Emulator display reset was unavailable.

### 2026-10-11 UTC — Phase 12 baseline/read-only server checkpoint — 13a0cb3 plus preserved Phase 10/11

Scope: selected calculator and owned memory/source tools, separate opted-in
bounded agent mode; no external write integration or later phase. Required
instructions/current source/OpenAPI/prerequisites inspected first. 333 baseline
file hashes and exact actual/exported **55 paths/76 schemas** recorded privately.

Baseline checks: dedicated SQLite/PostgreSQL **361 passed/11 skipped**, 179.90 s;
Ruff lint/format **87 files**; Android unit/lint/build **18 s**, 9/53 tasks
executed, unit/lint cached; web contract freshness/typecheck/**52 unit tests**,
7.56 s. Existing Starlette/httpx warning remains. App read-only head 0005,
selected grant unchanged, zero disposable schemas. PostgreSQL was restarted
externally and remains running; detected physical phone was not operated.

Implementation/tests: constrained exact calculator and native tool adapter,
typed registry/agent inputs, additive migration 0009 and scoped fenced
run/step/approval/receipt service/router. Missing module/service red checks
**1 failed** each (0.13/0.52 s); first SQLite flow plus provider/calculator checks
**3 passed/1 unconfigured-PG skip**, 0.56 s. Expired model lease test red
**1 failed**, 0.65 s; late publication is now fenced. Affected SQLite/real-PG
agent/tool/provider/schema suite: **17 passed**, 5.57 s. Client/monitoring,
broader failure/concurrency/populated migration, real-model read-only flow and
target checks remain. No new full-suite pass, application migration, phone
installation, deployment or external effect claimed.


### 2026-10-11 — Phase 12 expanded verification — 13a0cb3 + working tree

Scope: only selected read-only tools, bounded separate agent runs and relevant
Android/admin controls. No later phase, external write/integration or deployment.
Implemented migration 0009, fixed registry/limits/native protocol, scoped exact
approvals, durable outcome receipts, shared admission and lease/generation fences.
Inference occurs outside transactions. Tool evidence is untrusted and does not
promote claims. Plain chat/v3/v4/replay and all released migrations remain intact.
Android adds capability-gated intent/approval/denial/receipt state and encrypted
journal v6, backward-readable and GET-only restore. Admin adds only closed state
counts. API changes are additive; source needs head 0009, not installed here.

Checks actually run: affected PostgreSQL/SQLite suites expanded to 71 passed/7
documented skips (35.21 s); native privacy/protocol 8 passed; full suite first
423 passed/12 skips/1 SQLite deeper-downgrade failure, then 430 passed/18 skips
(267.11 s) after new-migration preflight. Two additional actual HTTP/OpenAPI checks
passed. Real qwen3.8:27b calculator/memory/source functional probes: 3 passed,
3 deliberate SQLite skips, completed receipts and answers, 38.91/53.28/53.17 s;
updated memory-result probe passed, 54.95 s. No real-model result is inferred from
fixtures. Migration red/green and fixture corrections are detailed in STATUS.

Android build/unit/lint/test APK gate passed (23 s then 35 s); actual disposable
HTTP tool approval/denial, two real force-stop stages and Status:ok cold launch
passed both normal portrait and compact 900×500/240dpi/1.5×text on task-owned
Android 17 emulator-5556. Initial two script staging failures exposed Gradle APK
cleanup; explicit reinstall/private test provisioning fixed the runner lifecycle.
Web clean npm ci, contract/typecheck/lint, 53 units/build and six actual PostgreSQL
Chromium scenarios passed. Known warnings remain; no pinned dependency changes.

Final source availability/tampering review added red invariants and explicit
terminal rejection: future/expired imports cannot enter a preview/context; a
changed immutable pin cannot authorize execution. Actual source suite passed
18 tests; full final regression is in progress. Fresh OpenAPI preserves 55 old
paths/76 old schemas, now 63/85. Ruff/compileall and the 333-file scope/hash audit
passed. Prior validation is preserved rather than relabeled as these runs.

Skipped/remaining: configured application installation (observed 0005), physical
S24 FE/Android 16, release HTTPS, manual TalkBack/screen reader and sustained
target model/resource/network checks. Physical phone untouched; externally
running PostgreSQL remains running. Prior automatic approval review rejected
cleanup of five synthetic helper directories (blocked by policy); that cleanup
remains unperformed, not a phase success. Final regression/resource/doc results
will be appended. Next eligible work requires the user's selection; stop at 12.

### 2026-10-11 — Phase 12 final close-out — 13a0cb3 + working tree

Scope: requested tools/agent phase only; prerequisite 03/04/06 verified from
actual source/contracts/tests. Preserve all pre-existing Phase 10/11 changes and
all later plans. No external write/integration, deployment or application upgrade.

Changed behavior/files: versioned calculator/memory/source registry, constrained
arithmetic parser, separate native ada-agent-v1 adapter/contracts/API/service,
additive scoped run/step/approval/receipt migration 0009, capacity and deterministic
limits, immutable intent/receipt replay, expired lease and late-worker fencing.
Every proposed read-only command requires exact principal/version/hash approval;
denial is durable, recovery never reexecutes. Imported half-open availability and
immutable source integrity are checked before preview/context and approval.
Tool results remain untrusted evidence, not claims. Android adds exact scoped
intent/approval/state/receipt views and backward-readable encrypted v6 journal;
restoration GETs only. Admin only gains closed creation-window state counts.
Policy/docs/OpenAPI updated; existing chat prompts and contract fields unchanged.

Checks actually run: final full dedicated PostgreSQL/SQLite **440 passed/18
documented skips**, **223.69 s**, including new source guards and historical
chat/CLI/migration/schema/permission/concurrency/failure invariants. Ruff lint and
format **103 files** clean; compileall clean. Final Android unit/lint/debug/test
APK build **47 s**; XML **155 passed/zero failures/errors/skips**, 20 suites;
lint zero errors/fatal and 14 existing warnings. Actual focused emulator HTTP
approval/denial, two separate force-stop stages and Status:ok launch passed in
portrait and 900×500/240dpi/1.5×text. The final as-of preview refinement reran the
compact flow (23 s Gradle gate), both stages and cold launch successfully. Earlier
full instrumentation was not relabeled as a new Phase 12 suite.

Web clean npm ci, current generation/freshness/typecheck/lint, **53 units/build**
and **six actual PostgreSQL Chromium scenarios** passed. Real local installed
qwen3.8:27b used only synthetic disposable PostgreSQL: calculator/memory/source
each returned an owned completed receipt and final answer; 38.91/53.28/53.17 s,
with updated memory metadata probe 54.95 s. Functional evidence is distinct from
quality/throughput/GPU placement. Red checks, corrected fixtures, initial deeper
downgrade failure and failed runner setup attempts are preserved in STATUS.

Contract/scope review: source/export **63 paths/85 schemas**, preserving **55
old paths/76 old schemas**, exact required fields and old properties. All 333
baseline files retained; released migrations, old chat/model/prompt/provider,
lockfiles/wrappers and later phase plans unchanged. UTF-8/doc review **12 files/81
local links**, whitespace clean. Android version **0.12.0-tools** / code **7**.

Skips/remaining: SQLite concurrency copies and opt-in provider tests are explicit;
real agent probes were run separately. Intended application migration to 0009
not performed (observed 0005); S24 FE/Android 16, release HTTPS/network/TalkBack,
screen reader/signing and sustained model/resource/concurrent quality checks
remain. Semantic embedding activation is still disabled pending its earlier
target gate. External writes are unselected, so external-effect tests are not an
exit gate. No private transcripts, source quotes or credentials are recorded.

Resource evidence: unchanged selected grant, zero disposable PostgreSQL schemas
and HTTP listeners; owned emulator display settings reset, emulator-5556 stopped.
Physical phone untouched; externally running PostgreSQL left running. Automatic
approval review previously rejected removal of five synthetic helper directories
as blocked by policy; these and five additional stopped Phase 12 helper directories
remain in Windows Temp. No deletion retry or cleanup success is claimed.

Next eligible checkpoint: only a separately requested later phase or target
installation/verification task. Stop at Phase 12.


### 2026-10-11 — Phase 13 baseline — 13a0cb3 + preserved working tree
Scope: only episodes and bounded explicit consolidation, no later phase/deployment.
Changed behavior/files: implementation in progress; source/version, job lease,
generated-map, owner/scope and failure invariants precede new writes.
Data/API/prompt changes: additive 0010; original chat/prompt contracts preserved.
Checks actually run and results: unchanged PG/SQLite 440 passed/18 skipped,
219.11 s; Ruff 103 files clean; Android cached baseline 11 s; web typecheck/53
units 7.37 s. Initial red and corrected fixture/constraint results are in STATUS.
Checks skipped/blocked and reason: target phone, release network/accessibility/
load pending; live summary corpus/client integration and final regression pending.
Windows/PostgreSQL/device/model evidence: Windows actual PostgreSQL baseline;
no application migration or physical device interaction.
Remaining issues: final Phase 13 gates and installation distinction.
Next eligible checkpoint: finish only the selected phase's verification.

### 2026-10-11 — Phase 13 local exit — 13a0cb3 + preserved working tree

Scope: only source-linked generated episodes and bounded durable consolidation;
prerequisite source/contracts/tests inspected first; no later phase or deployment.

Changed behavior/files: new consolidation service/contracts/provider/routes and
four-table static migration 0010; explicit episode/pending-proposal/lexical jobs,
lease/attempt/checkpoint/fenced receipts and one shared-admission lifespan worker.
Exact original source maps, time/trust/policy checks and immutable navigation
snapshots keep generated summaries separate from factual retrieval. Full proposal
batches validate before publication; only Phase 11 explicit review endorses claims.
Android history/source previews and encrypted v7 recovery retain v1–v6 records;
startup navigation and local discard do not lose the reservation or create server
writes. Admin shows bounded counts/job metadata without private inputs/outputs.
Policy, architecture, client contracts, CURRENT-STATE, DECISIONS and phase
checkpoint evidence updated; palettes/ordinary chat remain unchanged.

Data/API/prompt changes: head **0010** only on disposable fixtures, **69 paths/94
schemas**; saved baseline comparison preserves all **63 old paths/85 old schema
shapes**, released/prior migration files, lockfiles/wrappers and normal chat
source/prompts/replay. Additive optional capabilities/metadata only. Navigation
contexts have their own protocol; no implicit prompt upgrade or factual promotion.

Checks actually run and results: full actual PostgreSQL 17/SQLite **516 passed/19
expected skips**, **291.26 s**; Ruff **115 files** lint/format clean; compileall,
OpenAPI export/web generation and compatibility/whitespace checks passed. Android
**164 unit tests, zero failures/skips**, lint **0 errors/14 old dependency
advisories**, debug/test build **13 s**. Current task-owned emulator API37/Android17
runs passed **two actual HTTP UI cases plus two staged lost-response/force-stop
recovery checks** in both standard portrait (**20 s** connected) and compact
900×500/240dpi/font1.5 (**21 s** connected), plus strict cold-launch Status ok.
Focused prior tool approval/denial verifies changed navigation. Web clean install,
contracts/typecheck/lint/**54 units** (27.56 s)/production build passed; actual
PostgreSQL production-preview Chromium **six cases** passed, final **20.1 s**,
including private-input exclusion, grant revocation, table focus/narrow/200% zoom.
Native qwen3.8:27b evaluation: **4/4 synthetic cases completed at attempt 1**,
**5 exact support checks**, **13/13 lexical markers**, **0 endorsed claims**.
Manual synthetic review preserved uncertainty and disagreement attribution;
small-corpus mapping/marker coverage does not establish broad semantic quality.

Corrected failures remain recorded in STATUS: initial missing implementations,
JSON-null constraint, fixture import/source-route/downgrade-message issues, old
hardcoded head, invalid inferred interval with a partial batch, Unicode tags,
thread-insensitive connection observer, stale export (506 pass/19 skip/2 fail),
lower imported-source downgrade preflight red, size fixture mistakes (47 pass/
1 skip/4 fail), wrong Android trust-label assertion, offscreen lazy test target,
startup journal-navigation and post-discard selection reds. No failing test was
disabled. Final full/client checks supersede those intermediate failures.

Checks skipped/blocked and reason: **11 SQLite row-lock variants** are checked by
actual PostgreSQL counterparts; **6 opt-in prior native tool probes** and **2
opt-in generation-free health cases** not repeated for this phase. Entire old
Android instrumented suite/release variant not freshly run; changed HTTP/recovery
and navigation flows selected. Physical Samsung S24 FE/Android16, minimum API26,
release HTTPS/short-idle and real-provider Android UI, manual TalkBack/accessibility,
sustained concurrent worker/model resource/load and representative summary quality
remain target checks. Application head-0010 installation was not performed.

Windows/PostgreSQL/device/model evidence: read-only configured application remains
**0005**, exact selected admin grant active; dedicated disposable PG schemas **0**.
Fixture HTTP listeners are stopped; task-owned emulator settings restored/emulator
stopped. External PG/Ollama left available, no physical device interaction.
Automatic approval review rejected deletion of six new ignored workspace fixture
directories under `.pytest_cache/client-fixtures` as **blocked by policy**; retained
without retry. Prior blocked Windows Temp directories remain untouched.

Remaining issues: explicit installation and target checks above; retained synthetic
fixture storage. No automatic approval/deletion, external effect, semantic
activation, prompt upgrade, later phase, publication or deployment.

Next eligible checkpoint: only a separately requested target verification,
installation or later phase. Stop at Phase 13.

Final audit 09:17 UTC: 14 changed/new Markdown files have valid UTF-8/local links; repository-configured whitespace check and web contract/type/lint checks passed. An extra autocrlf-disabled check flagged existing CRLF as whitespace; no mass newline rewrite. Owned emulator stopped, no attached devices or fixture HTTP listeners; six blocked synthetic workspace directories retained.


### 2026-10-11 20:38 UTC (13:38 Phoenix) — Phase 14 — base 4df9a72 + working tree

Scope: only explicit interaction preferences and bounded session expression.
Phase 07 prerequisite verified from current source/contracts/tests; its physical
phone checks remain target work. Initial working tree clean.

Changed behavior/files: owner-target typed settings, frozen precedence/source
receipts, audited future-reply conversation updates, opt-in native-bounded sessions,
reviewed signal clamps/decay/expiry/reset and exact request expression snapshots.
Android Settings, encrypted journal v8/v1–v7 recovery, HTTP/force-stop tests,
OpenAPI/56 synthetic fixtures and policy/current-state/architecture documentation.
Admin remains metadata-only; dependencies/locks/wrappers unchanged.

Data/API/prompt changes: additive 0011; six new private paths and three optional
capabilities; 75 paths/105 schemas preserve 69 old paths/94 old shapes. Independent
ada-expression-v1 overlay uses fixed 800 bytes; saved v3/v4 personality/system
prompts and chat fingerprints unchanged. Model signals are proposals until explicit
review; normal model text never updates state. No classifier or learning pipeline.

Checks actually run: SQLite baseline 290/245 skips, isolated native PostgreSQL 18.6
baseline 516/19 skips; baseline Ruff and fresh Android units/web 54 units. New
invariant failed before wiring. Full changed PostgreSQL/SQLite 562 passed/21 skips
(508.94 s), followed by final affected 74/3 (76.71 s) for late clock/provenance/HTTP
fixture refinements. Ruff lint/format 121 files, compileall, populated upgrades,
Alembic check/native constraints/concurrency/rollback and old replay; contract/hash/
whitespace audit. Android final XML 174/0/0, lint zero errors/14 old advisories,
debug/test builds; emulator five HTTP UI cases, two force-stop stages and strict
cold launch in portrait and compact 1.5x text. Web clean install (zero reported
vulnerabilities), generated contracts/type/lint/54 units/build and six actual PG
Chromium cases. All exact durations and intermediate failures are retained in the
Phase 14 STATUS section. Obsolete v7 assertions, wrong test adapter/import and
pre-export/old-head test expectations were corrected; no unresolved local failure.

Checks skipped/blocked: configured application PostgreSQL port5433 and Ollama
metadata unavailable, no target DB migration or native inference. Full backend
skips: 13 SQLite locking variants with PG counterparts, six native-tool opt-ins,
two Ollama-health opt-ins. Final affected skips are three SQLite locking variants.
No release build/signing/distribution, whole old instrumented-suite rerun, physical
S24 FE/Android16/minimumAPI26/HTTPS/TalkBack/manual model or sustained load run.

Windows/PostgreSQL/device/model evidence: task-owned PostgreSQL18.6 on loopback
55414/dedicated test DB, separate from application and existing port5432 server.
API37 Android17 emulator; actual fake-provider HTTP is explicitly distinct from
native-model wording evidence. Earlier observed application0005 is historical;
current source needs0011. No real account/role changes or deployment.

Remaining issues: backed-up intended installation and target checks above. Prior
blocked fixture cleanup is untouched; new synthetic test artifacts remain ignored.

Next eligible checkpoint: separately requested target verification, installation
or Phase15. No later phase implemented. Stop at Phase14.


Final audit — 2026-10-11 20:43 UTC (13:43 Phoenix): 12 changed/new Markdown files
passed UTF-8/local-link checks; Ruff/format 121 files, normal whitespace, web
contract freshness/typecheck and protected history hashes passed. Restored legacy
fixture bytes were rechecked by the final Android unit/lint/debug gate (3 s;
53 tasks, 3 executed/50 up-to-date), XML still 174/0/0. Disposable schemas count
was zero. Task-owned PostgreSQL stopped successfully; emulator stopped and no
fixture HTTP/web/test-PostgreSQL listeners remained. The pre-existing PostgreSQL
service was untouched. New ignored synthetic validation artifacts remain retained;
no prior blocked cleanup was attempted. No local check failure remains. Stop at14.

### 2026-10-11 21:56 UTC (14:56 Phoenix) — Phase 15 — base 4df9a72 + working tree

Scope: only opt-in interaction learning and source-linked continuity. Required
instructions/source/OpenAPI/migration/test baseline inspected first. Prerequisites
11/13/14 present in code; their target gates remain visible. Existing uncommitted
Phase 14 work and earlier evidence were preserved.

Changed behavior/files: owned selected-user-event observations with confidence/
time/version/purpose/provenance, independent-interaction deduplication, weak expiry,
CAS enrollment/pause/off/reset and exact review/edit/reject/account reuse. Reviewed
lineage freezes revision/observation IDs; pending/unreviewed values never affect
chat. Reset deletes live derived learning and disables reuse, retaining minimal
ID audit and historical request/source records for existing replay contracts.
Android Settings and v9 encrypted exact recovery (v1–v8 reads), C source cards,
aggregate-only admin counts and policy/source/contract documentation added.

Data/API/prompt changes: additive **0012**, seven authenticated learning paths,
nullable frozen request selection and optional capabilities/C citations/counts.
OpenAPI 82 paths/118 schemas preserves all 75 prior operations/105 schema shapes;
23 protected migrations/prompt/locks/wrappers/later plans and 53 old fixture bytes
unchanged. There are 68 synthetic fixtures, 12 new learning cases. Fixed 1,024-byte
learning policy fits the whole budget and preserves v3/v4 baselines. Continuity
uses bounded exact authorized original episode sources with uncertainty/trust/
omissions; generated summary text is not recollection context. Explicit settings
and current instructions take precedence; replay freezes selected messages/cards.

Checks actually run/results: baseline PostgreSQL/SQLite **563 passed/1 failed/
21 skips** (428.09 s); pre-existing hybrid recall fluctuation passed unchanged
focused rerun (3/0, 4.23 s). New consent invariant failed before wiring. Initial
nullable JSON/old-head expectations and PostgreSQL JSON GROUP BY binding failure
were corrected; intermediate outcomes retained in STATUS. Full changed suite
**587 passed/22 skips** (500.62 s), followed by final affected **172 passed/6 skips**
(164.77 s) for later lineage/time/C-card refinements. Synthetic threshold comparison
**27 passed/1 skip**, 20 measured eligibility decisions across two thresholds/two
backends, zero automatic promotions; no preference-accuracy/optimal-threshold claim.
Final Ruff lint/format **180 files**, compileall, whitespace and compatibility
audit passed. Actual SQLite HTTP fixture export **1 passed/1 unavailable-PG skip**.

Android **186 units/0 failures/0 skips**, lint zero errors/14 existing advisories,
debug/test APK builds. Actual portrait and compact **900x500/240 dpi/1.5x text**:
**seven focused HTTP UI cases**, **two force-stop receipt-recovery stages**, cold
launch **Status ok**; reviewed instrumentation gates 53 s/51 s. Compact initially
failed because the test asserted an offscreen LazyColumn quote before scrolling;
its first child-scroll attempt could not find an uncomposed item. Scrolling the
Sources list to the quote then the child passed; no product layout workaround.
Geometry/font settings restored. Web clean install reported zero vulnerabilities,
contracts/type/lint/**54 units** (23.92 s)/build and **six PostgreSQL HTTP Chromium
cases** (22.2 s) passed; final schema freshness/type/lint passed again.

Checks skipped/blocked: full backend 14 SQLite locking variants with executed
PostgreSQL counterparts, six prior opt-in native agent probes, two Ollama-health
opt-ins. Final affected four SQLite locking variants/two health opt-ins. Configured
application database and Ollama metadata unavailable; no application migration or
Phase 15 native inference. Whole old instrumentation suite, release signing/build/
distribution, standalone old-checkout smoke, physical S24 FE/Android16/HTTPS/network/
manual TalkBack/model resource-load/representative consented accuracy not run.

Windows/PostgreSQL/device/model evidence: migrated disposable native PostgreSQL
18.6 on task-owned loopback 55414, plus SQLite; actual Android API37/Android17
emulator and deterministic HTTP provider, production-build Chromium with isolated
PG/HTTP. Existing port5432 PostgreSQL untouched. Application0005 is only earlier
historical evidence; source now requires0012. No credentials/private transcripts
were recorded; validation inputs are synthetic.

Remaining issues: intended backed-up installation; physical/HTTPS/accessibility/
native-model quality/resource and representative learning/continuity evaluation;
explicit final account/backup/historical-snapshot retention policy. Reset is not
complete account erasure and the UI discloses that. Prior blocked synthetic
Phase11–13 cleanup untouched; new ignored artifacts retained.

Next eligible checkpoint: separately requested target verification/installation or
Phase16. No automatic extraction/factual promotion, diagnosis, semantic activation,
real account/role change, external message, later phase or deployment. Stop at15.

Final audit — 2026-10-11 21:57 UTC (14:57 Phoenix): 14 changed/new Markdown files
passed UTF-8/local-link checks; final API/protected-history/53-old-fixture-byte and
normal whitespace checks passed. Compact seven HTTP UI cases/two force-stop stages/
cold launch passed and geometry/font settings restored. Disposable PG schemas
count zero; task-owned PG and emulator stopped, no fixture HTTP/web/test-PG
listeners remained. Existing user PG and prior blocked storage untouched. No
unresolved local failure; intended installation and target/retention gates remain.


### 2026-10-12 — Phase 16 durable streaming and Stop — base 4df9a72 + working tree

Evidence at 04:17 UTC (2026-10-11 21:17 Phoenix). Scope: only Phase16, preserving
prior Phase14/15 local work, API/CLI contracts and released migration history.
Required documents, scoped client instructions, source/OpenAPI/migrations/test
baseline inspected first; Phase04/06 source prerequisites present. No deployment,
intended application migration or later phase.

Changed behavior/files: stream_models/contracts/provider/service/API, migration
0013 and existing reservation/API/provider/admin wiring; Android incremental
reply/Stop/checkpoint/reconnect/observer lifecycle plus real HTTP/unit/force-stop
fixtures; closed admin metadata decoding/view; exported OpenAPI/fixtures/generated
DTOs and policy/current-state/phase docs. Android 0.16.0-streaming/code11, encrypted
journal remains v9. Dependency locks/wrappers and migrations0001–0012 untouched.

Data/API/prompt changes: four additive authenticated submit/status/SSE/cancel
operations over exact old ChatInput/RequestOutput. Owned sequenced checkpoints,
immutable same-attempt Stop receipt, defined completion/intent winner and instance/
attempt/revision/deadline fencing. Frozen prompt/retrieval/expression/continuity and
source snapshots retained; final response/source event/revision/event atomic.
Cancelled -> failed/request_cancelled, explicit original-payload retry only.
Provider inference/observer connection outside DB transactions; delayed shutdown
keeps admission until iterator closes. Partial text is provisional, never factual
memory or a completed assistant event. Admin projects five metadata fields only.

Checks actually run/results: baseline **601 passed/2 failures/22 skips** (535.78s);
pre-existing admin503/hybrid recall fluctuation focused **5 passed** (10.70s), no
unrelated fix claim. Ruff129, Android186 baseline, web54 baseline passed. Full
changed PostgreSQL/SQLite **631 passed/23 skips** (539.09s), before final defenses.
Red/green checkpoint, operator-recovery/quota and final-only deadline invariants
caught and fixed defects; one quota assertion used the wrong legacy error shape.
Final affected **92 passed/2 skips** (88.03s), later real TCP unread-observer/final
commit replay **2 passed** (10.08s). Old-file command collected no tests; stale
OpenAPI expectations failed before regeneration. Export **1 passed/1 unavailable-PG
skip**; final PG contract checks passed. OpenAPI86paths/122schemas; old82operations/
118schemas unchanged except three optional fields; eight additional fixture
payloads, 66 old JSON files unchanged except capabilities/readiness/manifest.
Ruff138, compileall, whitespace,22protected hashes and16UTF-8/local-link docs passed.

Android reviewed **194 units/0 failures/0 skips**, lint0errors/14existingadvisories,
debug/test APKs. A conversation-detach invariant failed before transition fixes.
Portrait and compact900x500/240dpi/1.5x actual emulator: **five focused HTTP UI
cases**, **two force-stop GET-only recovery stages**, cold launch **Status ok**;
53s/51s instrumentation gates. Compact label assertion initially missed an
uncomposed offscreen item; scrolling actual list/child passed. Settings restored.

Web root clean install hit a Windows locked DLL owned by pre-existing Vite and
removed some other dependencies. Kept that process running; isolated same-lockfile
npm ci270packages/zero vulnerabilities succeeded, missing workspace dependencies
restored without overwriting the matching locked DLL. Isolated generation/freshness/
type/lint/**55 units** (29.26s)/production build and **six PostgreSQL Chromium
cases** (21.3s, port5174) passed; generated contract copied back and workspace
freshness/type/lint passed. User port5173 process remains active. No credentials,
raw private text, screenshots or browser traces recorded.

Windows/PostgreSQL/device/model evidence: migrated disposable native PostgreSQL
18.6 on task-owned55414 plusSQLite, API37/Android17 emulator, deterministic HTTP
fixtures and production Chromium. Native **Ollama/qwen3.8:27b** separately passed
incremental completion/Stop/original receipt/local admission release and old
nonstreaming follow-up. Final provider review measured firstdelta/total17,281/
18,703ms (691input/14outputtokens), Stop2,125/2,235ms (countsunknown). Earlier
smoke16,547/18,485ms (691/16tokens), Stop2,172/2,265ms retained. Native smoke predates
final finish-time defense; final affected provider/legacy/expiry tests passed.
Local iterator shutdown is measured, remote GPU acknowledgement/quality/load is not.

Checks skipped/blocked: full15SQLitelocking copies with executed PG counterparts,
sixprior nativeagent opt-ins/twoOllama-health opt-ins; finaltwoSQLitelocking copies.
Whole old instrumentation, API26/physical S24FEAndroid16, HTTPS/network/manual
TalkBack/release signing/otherbrowsers/representative native load/quality not run.
Fresh application read observed0005; installing0013 is pending and not performed.
Existing test-client/npm/lint warnings retained, no unrelated dependency upgrade.

Remaining issues: backed-up intended installation and target checks; count-bounded
private stream retention. 24hcursor expiry is not physical erasure; account/backups/
historical snapshot retention requires a separately selected policy. Old blocked
synthetic cleanup artifacts untouched; new ignored verification artifacts retained.

Next eligible checkpoint: separately requested installation/target verification
or Phase17. Stop at16; no voice, autonomous background tasks, external effects,
later phase implementation or deployment.

Final Phase 16 audit — 2026-10-12 04:20 UTC (2026-10-11 21:20 Phoenix):
Ruff lint/format138files,16UTF-8/local-link Markdown checks and whitespace passed
after the final changes. OpenAPI/protected-history/fixture compatibility audit
passed. Disposable PG schemas count zero; only the task-owned PG55414/emulator5556
were stopped. No task fixture HTTP18763–18765 or isolated web5174 listeners remain.
The pre-existing user Vite5173/PID636 and PostgreSQL5432 were retained. Prior blocked
synthetic artifacts and new ignored validation evidence retained. No unresolved
local check failure; intended installation and target/retention gates remain.


## 2026-10-12 — Phase 17 explicit Android voice input/output

Scope: only plans/phase-17-voice-interface.md, no later phase/deployment. Read root
and scoped rules, README/architecture/current state/standards/workflow/status,
plans README and the requested phase. Inspected clean source at 18690f0, migrations,
OpenAPI 86 paths/122 schemas and 76 fixture payloads plus manifest. Final inventory
is 79 payloads plus manifest. Captured protected hashes before editing. Phases 04/16 were
implemented; target installation/device gates from those phases remain distinct.
User confirmed English(en-US); it is the recording default, with selectable,
validated language tags. S24 FE/Android 16 remains the intended physical target.

Decision: Android API 31+ on-device SpeechRecognizer only, API 33+ installed-language
support preflight, no model download/system-network fallback/server audio. Primary
SpeechRecognizer/RecognitionSupport/RecognizerIntent/TTS/Voice/audio-focus/noisy
broadcast documentation informed the choice; links and support/resource/privacy
limits are in [VOICE-INTERFACE.md](../docs/VOICE-INTERFACE.md). SDK/platform version
and elapsed duration are client reported, not an attested binary/audio provenance.
No app audio file/buffer or server hash is manufactured.

Changes: additive0014 typed immutable owner/scope/request/capture lineage with
separate generated original text and exact endorsed user event/source; compatible
review-required POST and owned GET/list routes. A separate fingerprint domain
binds original metadata and old chat options, preserving old completed replay.
Reservations/lineage are atomic and inference remains outside transactions;
quota/foreign keys/duplicate capture/approval/downgrade errors fail closed. No
ASR original is factual memory or model context. Old migrations/prompts unchanged.

Android0.17.0-voice (versionCode 12) adds record/check/transcribe/review states,
runtime denial/permanent-denial/unavailable states, editable original-preserving
review, explicit approval and encrypted v10 atomic pending commit. Old journals
remain readable. Recording is bounded at 60s with 15s setup/final deadlines and
lifecycle/audio fences. Unconfirmed background saves recover on resume; recovery
blocks recording and another conversation's saved draft offers Open/discard.
Normal text composition remains independent. Rejected voice never drops into
plain authored text; old servers cannot enable or fallback the voice write path.
Optional installed offline TTS reads fresh completed safe replies, with bounded
Unicode-safe utterances, voices/speeds and separate Stop/focus/noisy/device/pause
handling. Server generation retains explicit Phase 16 Stop.

Validation actually run (logs/artifacts ignored under .pytest_cache/phase17):

- Baseline SQLite+PG 18.6:639 passed/23 skipped/one existing warning, 579.88s; Ruff 138
  files; Android baseline 194 units/lint/debug build; web contracts/55 units.
- Server initial red:2 missing-route failures. Journal initial red:2 absent-store
  failures. First invariant set 52 passed/2 failures caused by a test using an
  incomplete Request composite key; corrected the assertion. Voice+streaming 79
  passed/1 expected SQLite skip. Populated 0013→0014, Alembic check, old replay,
  native FKs, guarded downgrade, authorization/admin separation, corruption,
  approval/malformed metadata, atomic quota rollback, concurrent differing input,
  cancel/retry and original-vs-reviewed model context are covered.
- Fixture export initially failed for the new test helper call signature, then
  for a synthetic provider branch that intentionally waits on non-completion
  content. Corrected test arguments and bounded completion fixture branch; export
  passed. Preserved old payload bytes except capabilities/readiness; added three
  schema-checked HTTP voice payloads. Final suite checks SQLite and PostgreSQL.
- First full suite 694 passed/23 skips/one failure, 683.92s: PostgreSQL hybrid fixture
  fallback 1/13 rather than its zero-fallback expectation, with integrity/ownership
  passing. No retrieval implementation or expected assertion changed. Focused
  hybrid+voice 59 passed 54.11s, repeated full 695 passed/23 skips 645.99s. Skips15
  SQLite lock copies/6 opt-in native agent copies/2 opt-in native health copies;
  PostgreSQL lock/schema cases ran. Existing Starlette/httpx warning unchanged.
- Final Ruff/format 144 files, compileall and diff whitespace passed. Compatibility
  audit: all 86 old paths identical; only two optional capability properties change
  among 122 old schemas ; 3 new routes/3 new schemas.22 protected hashes unchanged.
- Android compile/test fixes were test-class name collisions, a MockWebServer
  IPv6 credential fixture and an incorrect source API method name. Initial lint
  caught GET_DEVICES_ALL's annotation; used the input/output flag union. Removed
  the new URI/KTX lint warning. Final 211 units passed, 0 skipped; lint 0 errors/14
  existing pinned-dependency warnings; debug/test APKs passed. v9/v10, foreign
  scope, interrupted save and recovered-draft/old-server gates are covered.
- Final normal emulator suite 7 passed, 0 skips; final compact 900×500/240dpi/font1.5
  voice suite 2 passed, 0 skips;4 actual force-stop prepare/resume stages passed.
  Explicit synthetic capture/playback adapters exercise real HTTP/Compose/
  Keystore/review/lineage and independent generation Stop; actual activity pause
  and late callback rejection are asserted. Native factory probe reports
  Available on Android 17/API 37; en-US pack/recognition/audio quality was not tested.
  Final actual cold launch Status:ok/COLD,TotalTime2517 ms. Restored geometry/font.
- Web pinned isolated npm ci passed 13s (270 packages, 0 audit findings); root clean
  install skipped to preserve the existing user Vite installation. DTO freshness,
  typecheck/lint,55 units 18.72s, production build and Chromium installation passed;
  six real PG-backed Chromium checks 27.4s on build preview 5174. Temporary test
  config first failed because Node refuses type stripping under node_modules,
  then because server cwd was the config directory; moved it under ignored build
  and set explicit cwd. Final browser run passed. Locks/wrappers unchanged.
- Updated privacy/user/architecture/current-state/decision/contract documentation,
  requested phase checkpoint record and status; UTF-8/local-link checks passed.

Remaining target work: S24 FE/Android 16 physical mic/speaker/headsets, installed
on-device en-US and speech samples/corrections, airplane-mode ASR/TTS, Android
permission dialogs/revocation, real focus/calls/Bluetooth/noisy-route handling,
latency/resources/battery, older API 26/31/33, release HTTPS/manual accessibility
and retained transcript/account/backup policy. Server audio decoding/malformed
file/provider ASR checks are inapplicable to this no-audio route; forbidden audio
JSON and text/metadata limits are tested. Native real-model opt-ins were skipped;
only a generation-free read confirmed installed configured native model. Fresh
configured application read observed 0005; no application migration was performed.

Cleanup 11:44 UTC: 0 remaining disposable PG schemas. Only own PG 55417/emulator 5556
stopped; own fixture HTTP 18763/18765/web 5174 absent. User PG 5432/PID 8868 untouched;
no user Vite 5173 stop command issued (final inventory found no listener). Prior
records and ignored validation evidence preserved. No unresolved local check
failure after the recorded reruns; target readiness remains pending. Stop at Phase 17.


Final Phase 17 audit — 2026-10-12 11:55 UTC (04:55 America/Phoenix):
The final UI audit made typed Send react to the observed voice phase; a nonempty
independent typed draft stays disabled during recording. Final 211-unit/lint/
debug/test-APK checks passed. Focused real-HTTP voice UI checks passed again:
two normal and two compact/font150% cases, including that reactive control and
actual activity pause. Final snapshot cold launch Status:ok/COLD, 2797 ms. Earlier
checks and timing records above remain evidence of their own runs. Eleven changed
Markdown files passed UTF-8/local-link checks; Ruff 144 files, protected 22 hashes,
old contracts/fixture compatibility and whitespace passed. The last task-owned
emulator was stopped again; PG 55417 remains stopped. No later phase/deployment.


## 2026-10-13 UTC — Phase 17-A S24 FE audit/planned hardening — 2c242d1

Scope: physical target tests and a follow-up plan requested by the user. Session
crossed midnight America/Phoenix. No authorization to implement fixes/later phases
or deploy. Required instructions/docs, current source/migration/contract/test
baseline inspected. User supplied real en-US samples via phone mic; no headset.

Changed behavior/files: product behavior unchanged. Added
`plans/phase-17-a-s24-fe-validation-and-hardening.md` as Planned; indexed it in
plans/README and updated STATUS, CURRENT-STATE, Phase17 audit note and voice
policy. Temporary ignored test-copy package/origins/native diagnostics and a
separate UID focus fixture were used solely for validation. They were removed
from the phone at cleanup; no production test/source fix was committed.

Data/API/prompt changes: none. Protected353 files unchanged. Actual fixture HTTP
OpenAPI equals committed89-path/125-schema contract. Disposable SQLite head0014,
authenticated owner and fake model; no intended application migration or private
account inspection. Historical configured0005 was not refreshed in this audit.

Checks actually run/results:

- Focused backend voice/streaming pytest40 passed/42 skipped/29.19s; one existing
  Starlette/httpx warning.41 absent PostgreSQL fixture copies plus1 SQLite native
  lock copy skipped. Current Android isolated unit XML211/0failures/0skips;
  unit/lint/debug/test-APK build110s; lint0errors/14existing dependency warnings.
- Native inventory1 passed/2.72s: on-device available, installed en-US and15
  eligible offline TTS voices,10en-US. R1 quality invalid because user not ready;
  review/no-send observed. R2 exact quiet8words:0errors,ready386ms/result7625ms,
  capture7238ms; R3 real airplane/Wi-Fi/data-off:0errors,ready504ms/result5825ms,
  capture5276ms.1test each passed19.498/29.953s. User confirmed conditions.
  Review/edit/approval/duplicate-Send/owned lineage assertions ran over real HTTP.
- Offline installed speaker/rates/explicit Stop and owned reply actual activity
  pause/no resume:1passed25.586s; rate durations5589/4664/3758/3157ms. User confirmed
  clarity/rates/stopping. Same-UID focus probe explicitly inconclusive.
- Native capture pause/navigation/missing-language plus layout-adapted streaming
 2passed18.587s. Four true force-stop prepare/resume stages passed1.156/2.120/
  1.194/7.051s. Saved draft and original pending request recover without new POST.
- Selected physical suite16:13passed/1integration-flag skip/2failures61.476s.
  Flag-enabled retry5:4passed/1locator failure19.919s. Voice wait timeout did not
  recur; streaming compact-container assumption reproduced. Correcting only
  temporary test locators passed unchanged production noncompact layout.
  Physical memory4/platform1/Keystore6 passed. Font150% portrait5passed36.277s;
  landscape voice2passed8.442s; palettes and persistence included.
- Verified real first Allow/first Deny failed expected state:Interrupted instead
  of Checking/Recording or Denied. Multiple verified Deny repros. Second/third
  denial attempts without verified clicks/unexpected grants remain inconclusive
  for permanent denial. Do not attribute their results to a proven product defect.
- Separate-UID combined TTS focus probes failed twice. Final isolated focus
  probe1failed6.489s: foreground competitor result=granted/window focus=true;
  adapter interruption callback absent. Root cause and audible behavior unresolved;
  lifecycle stopping passed independently. Native focus remains an open gate.
- Cold debug575ms and final538ms. Foreground post-launch PSS120751KiB,
  RSS217965KiB/swap584KiB; idle app CPU4ticks/~2s without tick-frequency conversion.
  USB charging throughout47→64%, temperature36.2→39.7C; not a drain/energy or
  speech-attributable thermal benchmark. Speech-service CPU/RAM not measured.
- Final Ruff `src tests scripts migrations` lint/format144files passed; broader
  `.` lint/format198files also passed. Final UTF-8/local-link/protected-file and
  whitespace checks are recorded at closeout below.

Harness failures preserved: initial SDK path absence fixed in ignored copy;
initial native interruption test failed to re-expand voice controls after Settings,
then passed; unreliable external dialog synchronization/early manual choice and
synthetic setup timeouts excluded; compact-only streaming locators adapted in
ignored tests. Final product permission/focus failures remain visible, not erased
by successful unit/emulator evidence. No transcript contents/tokens in logs/plans.

Checks skipped/remaining: full PostgreSQL/web/native model reruns (no product/schema
change); noisy/representative speech,60s native cap/setup/final deadlines, reliable
permanent denial/revocation/settings return, real call/headset/Bluetooth/noisy-route,
speech-service resource profile/unplugged battery, API26/31/33, manual TalkBack/
keyboard, release HTTPS, intended installation/retention review. Only phone mic
available; USB charging prevents drain attribution. Server audio decode/upload
checks inapplicable. Old Phase17 full-suite evidence stays historical.

Windows/device evidence/cleanup: SM-S721U1/Android16/API36 primary user0;
1080×2340/450dpi. Protected user's ADA v12/0.17.0-voice and RECORD_AUDIO=false.
Restored airplane0/Wi-Fi1/data1/font1.0/rotation0/auto-rotation0; Bluetooth unchanged1.
Stopped only verified owned fixture18767; removed owned reverse18764/18765 and
uninstalled only validation runner/app/focus fixture for user0. No Secure Folder,
production DB/provider/service or user's app data modification. Ignored safe
artifacts retained. No deployment or later phase work.

Remaining issues:17A-01 confirmed permission-dialog lifecycle defect;17A-02 native
focus callback failure needs investigation/fix;17A-03 physical runner/locator/
dialog verification changes. Full target readiness is not claimed.
Next eligible checkpoint: explicitly select Phase17-A implementation, starting
with permission invariants/failure tests; later phases remain planned.


Audit closeout — 2026-10-13 07:44 UTC (00:44 America/Phoenix):
Seven changed/new Markdown files passed UTF-8 and53 local-link checks;
protected353 files remain byte-identical to the pre-audit baseline at2c242d1.
Git whitespace check passed. Fresh cleanup verification found no validation
packages, owned reverse18764/18765 mappings or fixture18767 listener; all modified
phone settings matched the recorded originals. Prior records remain preserved.
No production fix, intended database migration, later phase or deployment.


## 2026-10-13 — developer HOW-TO-USE-ADA guide — 2c242d1

Scope: user requested a detailed developer walkthrough with concrete commands,
client field values, startup requirements and troubleshooting. Documentation only;
no phase17-A fix or later-phase implementation authorized or performed.

Changed files/behavior: added docs/HOW-TO-USE-ADA.md; linked root/Android/admin
READMEs, corrected current admin readiness requirements in its README and monitoring
policy to0014, appended STATUS/WORKLOG. Guide covers fresh setup versus preserving
existing data, private Docker backup outside Git, account UUID versus token/name,
USB8000 versus emulator10.0.2.2 and admin5173 fixed proxy, source-matched UI labels,
review/retry/provenance boundaries, CLI/demo memory, daily operation, troubleshooting
and optional developer checks. Known S24 FE permission workaround/native focus
failure and pending verification are retained. Earlier audit edits/evidence intact.
Data/API/prompt/dependency changes: none. No real secrets, chats or quotes added.

Checks actually run: pytest memory CLI/upgrade installer/client contract **8passed,
3skipped in3.26s** (3 missing PostgreSQL fixture copies), existing Starlette/httpx
warning. Ruff src/tests/migrations/scripts lint/format144files passed. Eleven CLI
help invocations verified illustrated commands/options; actual Alembic heads0014
matched src/ada/schema.py and current OpenAPI `/v1/me` fields. Native PowerShell AST
parse passed48 fenced examples, no example execution;14contents anchors and135
local links/UTF-8 across12 combined changed/new Markdown files passed. Protected
415implementation/test/contract/wrapper/lock hashes unchanged; Markdown-only diff
and whitespace passed. Official installer/device/provider/Compose documentation
checked via web; repository pins remain unchanged. First validator attempts used
Windows default text encoding and missed indented fences; corrected UTF-8/fence
extraction passed, with no guide command-syntax failure.

Skipped/limits: no complete install/runtime rehearsal, PostgreSQL full suite,
Android/web rebuild/UI/physical audio, model download/inference or release HTTPS.
No application database revision read/migration, account/token/admin mutation,
backup or service launch; such commands are instructions for the developer, not
new execution evidence. Doc-only scope and unchanged implementation do not justify
reinstalling clients/dependencies or repeating prior physical tests. Historical
Phase17 and17-A validation remains evidence of its own sessions.
Windows evidence: PowerShell parser checked examples on this Windows workspace;
portable links use forward slashes and private values stay out of text. Current
machine/client date13October2026, America/Phoenix; machine checks timestamped UTC.
Remaining issues: current17-A permission/focus/physical-runner plan and previously
recorded target installation/older API/accessory/resource/battery/accessibility/TLS
gates. Next eligible work is user-selected; this guide does not authorize it.


Documentation closeout — 2026-10-13 08:42 UTC (01:42 America/Phoenix):
Final UTF-8/local-link check passed12 Markdown files/136 local links (including
preserved prior audit edits);415 protected implementation/contract/test/wrapper/
lock hashes unchanged and whitespace check passed. Guide is linked from the main
and client READMEs. No runtime setup, application migration or deployment performed.

### 2026-10-14 — Phase17-A and Phase18 — working tree based on2c242d1

Scope: authorized17-A hardening followed by18 only. User selected encrypted local
backup directory `%LOCALAPPDATA%/ADA/backups` and retain-until-explicit-deletion.
**User requested testing stop to disconnect the S24 FE and resume tomorrow.**
This checkpoint saves implemented work and actual evidence; final verification
is incomplete. Earlier uncommitted audit/how-to documents are preserved.

Changed behavior/files: Android permission-dialog context/lifecycle fencing,
per-acquisition focus leases, speech/media attributes and isolated native public
probe; selected-device safe runner, OS permission/HTTP/Keystore/force-stop tests,
fixture-origin and layout/IME fixes. Phase18 adds security models/services/gate/API,
explicit45-table erasure inventory/worker and epochs, encrypted PostgreSQL recovery
CLI, Android security contracts/controller/settings/v11 journals, admin privacy
cache fencing, start bounds, contract fixtures and operational runbooks. Device
labels/expiry appear normally; raw IDs/table counts are optional technical details.

Data/API/prompt changes: additive0015 after untouched released0001–0014; legacy
CLI tokens and archived prompts remain compatible. Digest-only device enrollment
is configured off, erasure processing off, one worker retained. Rotation revokes
immediately; replay never reissues a stored secret. Owner-authorized deletion is
an explicit immutable-history exception, with UUID tombstones/410 and cache epochs.
Account/credentials/grants/minimal operation metadata remain. Backups/offline
clients may retain copies. OpenAPI96paths/132schemas versus89/125; defaulted epoch/
capability fields are additive. Nine synthetic fixtures added, no issue secret
captured. Cryptography50.0.2 plus pinned transitives is the scoped dependency change.

Checks actually run and results: baselineSQLite382passed/336skipped; focusedPG18
81passed/1SQLite-lockskip. New permission tests failed3 before fix, then13passed.
New security invariants failed9/9skipped before implementation. Expanded nativePG
and graph/restore tests passed after failures in admin SQL projection, safe lower
migration downgrade preflight, restore public-schema setup/typed ledger binds and
fixture isolation were fixed. FullPG18/SQLite747passed/23skipped/1warning978.20s;
subsequent affected62passed/1skip112.80s; final narrow standalone-inventory fix
covered by closeout **63passed/1skip/1warning130.00s**. Ruff lint/format154files
passed. Existing Starlette/httpx warning remains; skipped cases are deliberate
SQLite/provider/optional fixture limits, not completed PostgreSQL passes.

Android latest unit/lint/debug/instrumentation/unsigned-release/fixture build
passed38s,161tasks27executed; unit report224passed/0failed/0skipped. Earlier lockfile
fixture version expectations, MockWebServer host, Windows concurrent Gradle file
lock and late optional-detail UUID-to-Text compile error were corrected; subsequent
builds passed sequentially. Validation APK IDs were checked before installation.
No normal app was installed or reset. API37 isolated emulator passed8HTTP/Compose
checks,2real OS-dialog cases,4actual force-stop stages and SecurityUI. S24 FE/API36
retry passed8checks43.148s, first OSgrant3.238s, denial/permanent2.607s,4force-stop
stages, SecurityUI6.295s. Initial phone run failed window-focus preconditions;
user unlocked before retry. OS-dialog cases use synthetic capture, not native ASR.

User heard clear public native TTS and explicit Stop. Earlier manual trials had
stale/non-overlapping competitor focus and remain inconclusive. Latest native-start
staged full-focus probe recorded a new granted competitor request, native transient
loss and interruption callback about6.6s after speech start. User said speech
continued in the fixture, then paused testing before confirming whether it stopped
after a delay. **Audible full-focus stop is not passed; transient/duck trials remain
open.** No native microphone quality sample was newly recorded in this session.

Web clean install/typecheck/lint/build/contract generation/check and56units passed.
An initial bad fixture environment variable caused E2E timeout; corrected full
run had5passed/1refresh-focus failure, focused retry passed, final fullPG-backed
Chromium **6passed25.5s**. Python lock audit0known vulnerabilities/41deps; npm audit
0findings/295deps. Audit-time results are not a general security guarantee.

Windows/PostgreSQL/device evidence: nativePG18 populated54-table snapshot/restore
with original replay/citations/source hashes/jobs and credential quarantine,
later deletion reconciliation and rollback tests. Latest completed drill measured
backup0.516s/restore1.25s on small isolated fixture; committed exported snapshot+
latest supplied ledger is the data-loss boundary, not a productionRTO/RPO guarantee.
Physical test device modelSM-S721U1/API36 primaryuser0; no serial in durable records.
Portable paths/forward slashes and historical prompt/replay behavior are preserved
by design; final protected-file byte/newline audit remains pending.

Checks skipped/remaining: native audible focus overlap confirmation, settings-return
and active native microphone revocation, real calls/headsets/noisy routing,
representative speech/native cap/deadlines, app/service resources and real unplugged
battery, olderAPI26–33, manual TalkBack/IME. Caddy template syntax and actual private
HTTPS remain unverified. Final source/contract/protected-history/doc audits and
installation/capacity/live operations remain separate. Do not present prior native
model or historical phone results as new Phase18 passes.

Cleanup at pause: isolated physical app/test/focus packages removed foruser0;
reverse19820 and owned fixture removed. Normal debug versionCode12 unchanged.
Owned read-only emulator stopped. After the already-started final affected run
completed, ownedPG18 loopback55418 was shut down using its checked task data path.
No user PostgreSQL/Ollama/application service, normal Android data/permission or
private profile was changed. No live backup/migration/erasure, deployment,
publication, external message or Phase19 work.

Next eligible checkpoint: resume remaining17-A/18 verification from this saved
state when user is ready. Recreate only disposable fixtures/validation packages;
collect a fresh overlapping granted focus trial and human audible observation.
Do not restart implementation or proceed toPhase19.


### 2026-10-15 — gap audit + future planning (documentation only) — working tree based on2c242d1

Scope: read-only audit of all plans/ documents versus source, tests, contracts,
migrations and clients, plus a user-requested future-planning record.
Documentation only; no implementation, installation or deployment authorized or
performed. Session ran at clean HEAD fa2cbba (child of 2c242d1); the working
tree was left with only the three documentation changes below.

Changed behavior/files: created plans/GAPS-AND-FUTURE-PLANS.md (29 gaps
G-01…G-29, 13 future-plan proposals F-0…F-12, recommended sequencing, log
conventions); appended short pointer sections to plans/STATUS.md and this
WORKLOG entry. No product behavior change.

Data/API/prompt changes: none. No migrations, contracts, fixtures, prompts,
locks, wrappers or dependencies touched; released 0001–0015 and the exported
OpenAPI are unchanged by this session.

Checks actually run and results (all read-only):

- Read all plans/ documents (phase-02a…19, README, CURRENT-STATE, STANDARDS,
  CODEX-WORKFLOW, STATUS, WORKLOG, DECISIONS, SOURCES, UI-SPEC), root README,
  root and plans AGENTS.md, and docs/ARCHITECTURE.md.
- Glob migrations/versions confirmed all 15 files 0001–0015
  (0001_phase_0 … 0015_security_and_operations).
- Glob/read src/ada module inventory confirmed per-phase modules: documents,
  entities, embeddings/semantic, proposals, agents+tools, consolidation,
  expression, learning, streaming, voice, security plus models/contracts/api
  files.
- Read src/ada/api.py capabilities block (lines 394–454): shared_scopes false,
  edge_inference false, automatic_affect_inference false,
  automatic_memory_extraction false, voice_audio_uploads false, tools false,
  agent_registry calculator/memory_lookup/source_lookup,
  document_ingestion text_markdown_v1, semantic_retrieval config-dependent
  (disabled by default), device_credentials ada-device-credentials-v1,
  private_deletion ada-private-deletion-v1.
- Grep "password" in src/ada: matches only in operations.py backup-encryption
  helpers (seal/unseal/scrypt/backup/restore); no account password
  authentication exists.
- Grep scheduler/idle/dream (case-insensitive) in src/ada: no matches except
  IDLE_MS in expression.py (30-minute session-tone expiry constant); no
  scheduler, idle detection or dreaming code.
- Tool registry grep: calculator/memory_lookup/source_lookup only.
- Read scripts/start.ps1: loopback-only bind (ValidateSet 127.0.0.1/::1),
  exactly one Uvicorn worker, no access log.
- Read apps/android/app/build.gradle.kts: versionCode 13 / 0.18.0-security.
- Confirmed OpenAPI 96 paths/132 schemas per the 2026-10-14 entry above (not
  re-exported in this session).
- Citation checks: README.md and docs/PHASE2-RETRIEVAL.md document the "as of
  YYYY-MM-DD" date-parsing contract (G-18); the Phase 19B durable-schedule
  requirement was confirmed verbatim in
  plans/phase-19-edge-and-external-integrations.md (G-25).
- Git: HEAD fa2cbba, parent 2c242d1, working tree clean at session start.

Checks skipped/blocked and reason: no test suite rerun (documentation-only
session, no code changed); no live database query (installation is separately
authorized work, not part of this session); no device, browser or model
evidence collected.

Windows/PostgreSQL/device/model evidence: none new.

Remaining issues: none from this session — all findings are logged in
plans/GAPS-AND-FUTURE-PLANS.md.

Next eligible checkpoint: F-0 (close known gaps, including the authorized
installation) or a user-selected F-xx, upon explicit selection.

### 2026-10-16 — future roadmap review — source fa2cbba — documentation only

Scope: evaluate GAPS-AND-FUTURE-PLANS against actual source and propose future
plans starting at Phase 20. Exclude connected-Android and iOS validation. No
implementation, deployment or live installation. Preserved preexisting STATUS/
WORKLOG edits, the original gap audit and unrelated workspace files.

Changed behavior/files: no product behavior. Added FUTURE-ROADMAP and twelve
phase files 20–31: readiness/evaluation, private HTTPS, password sessions, answer
relevance, approved web research, conversational curiosity, always-on recovery,
durable schedules, idle reflection, local speech study, optional projects and
PDFs. Linked plans/root README; appended sources/decisions/status and this log.
Original 29 gaps mapped, dated corrections added, G-30–G-40 left Open. Phase 19
remains conditional; no old milestone renumbered or retroactively marked complete.

Data/API/prompt changes: none. Proposed password login preserves existing token
compatibility while hiding manual token handling from ordinary clients; admin
grants remain server-controlled. Web research needs exact disclosure approval,
network isolation and private saved citations. Curiosity can begin with generic
questions, with grounded premises for personalized ones; it is not automatic
memory/profile creation. Dreaming reuses explicit jobs behind new consent and
bounded scheduling/foreground priority. Preserve retain-until-owner-deletion and
require every new schema to extend erasure/backup/authority quarantine.

Inspection/checks actually run: read root/plans instructions and requested docs;
inspected phase statuses/checklists/deferrals, actual auth/security middleware,
backup/restore, inventory, tools/agents, consolidation/proposals, config/capabilities,
Android HTTPS-origin parsing/security config and web bearer transport. Parsed
existing OpenAPI: 96 paths/132 schemas; enumerated 15 migrations, head constant
0015. Read representative security/recovery tests and evaluation script inventory;
no test executions or OpenAPI regeneration. Saved 525 tracked-file hashes before
editing for a planning-scope comparison. An initial multi-file documentation patch
failed context verification and applied nothing; corrected patch succeeded.

Primary documentation browsed: Tailscale Serve/HTTPS, OWASP password/auth/session,
SSRF/prompt injection, Windows Task Scheduler and candidate local speech runtime/
model sources. References saved in SOURCES. These support proposed design choices,
not installed functionality or on-device benchmarks. No dependency/model download.

Checks skipped and reason: pytest/Ruff/application builds/PG/browser/model/device
suites not rerun because product source/tests/contracts remain unchanged. No
configured DB, account/secret, VPN, host settings or phone was accessed. Historical
0005 is not a fresh live-state observation. Detailed documentation/protected-file
validation follows in the closeout entry; no old test counts are presented as new.

User choices: laptop kept plugged in/awake initially; all three curiosity channels
(active chat, inbox, occasional initiated conversations/notifications). No automatic
live activation or chosen notification provider. Daily task shortlist, provider
selection/fees, exact topic/hours and deployment window remain future preferences.

Remaining issues: Phase 18 final audits/target gates are still open; this review
adds actionable plans rather than claiming those checks complete. Especially close
legacy backup-before-upgrade, future-head recovery, unattended secret access,
foreground fairness, quotas and pre-auth password throttles before enabling the
corresponding features. Physical speech activation and iOS remain deferred.
Next eligible checkpoint: select Phase 20, or another independent proposed phase
only with its actual prerequisite evidence. No implementation is authorized by
these documents.

Planning closeout — 2026-10-16 America/Phoenix: UTF-8/local-link validation passed
20 changed/new Markdown documents and 122 local links. Twelve proposed phases
20–31 have unique numbering, checkpoints, interfaces, failure tests and exits;
all 29 prior gaps mapped, eleven added risks remain Open. 519 tracked files outside
six intentionally edited tracked documents match their pre-review SHA-256 hashes,
including implementation/tests/contracts/migrations/prompts/dependency locks.
Unrelated preexisting files preserved. Git diff whitespace check passed, with
informational Windows LF→CRLF notices only. First documentation validator identified
an implicit rather than labeled failure-test section in optional Phase 30; heading
clarified and rerun passed. No pytest/Ruff/client/device/model execution, live
installation, account mutation or deployment performed. This closes the planning
request, not any future implementation or historical Phase 18 validation gate.

### 2026-10-16 — Phase20 readiness/recovery/evaluation — base fa2cbba

Scope: only phase-20-release-readiness-and-quality-baseline; read required docs,
source/OpenAPI/tests and preserve prior uncommitted roadmap/unrelated work.
No live installation/deployment, physical Android/iOS or later-phase feature work.

Changed behavior/files: separate ada.legacy_recovery encrypted0005 operator tool;
ada.recovery_policy reviewed0005/0015 table inventories; operations preflight for
matching PG major/known tables and stronger malformed manifest rejection. Existing
0015 format remains supported. Added invariant/failure/native legacy drill tests.
Added evaluate_quality runner, frozen canonical corpus manifest/new8-case heldout
and saved public aggregate scorecard, reusing five existing evaluation programs.
Added actual Caddy-template/CA-verified loopback proxy lab and pinned validation
binary metadata; reproduced/fixed bare `/admin`404 with308redirect to `/admin/`.
Android runtime untouched: safe streaming failure diagnostics and bounded
-RecoveryOnly/stage output added to the isolated runner. Reconciled current docs/
17-A implementation boxes versus dated target evidence, added RELEASE-READINESS,
updated how-to/security references, gap dispositions and open G-41. No new migration,
API/capability/schema/prompt, dependencies/lockfile or installed application version.

Checks actually run: baseline recovery/schema/client-contract11passed33.17s,
Ruff154files and source/export equality96paths/132schemas. Initial Android build
passed13s mostly cached. New recovery failures3failed/2passed/1native skip before
features; quality3failed/1PGskip before runner. Native recovery9passed27.10s.
Expanded native run1failed/21passed exposed non-citing fake seed; corrected to a
public M1-citing fixture (not a runtime change), then22passed66.46s. Added import/
lint issue corrected. Full PG18.6/SQLite760passed/24skipped/1warning1019.24s; final
focused23passed/1warning81.70s after final tests/assertions (the full run preceded
those additions). Skip breakdown16SQLite native-lock/concurrency variants and
8opt-in live-Ollama metadata/tool probes; PG variants ran. Starlette/httpx warning
retained. Ruff160files passed; CLI help and syntax/documentation audit below.

Native PostgreSQL evidence: isolated new cluster loopback55420 only. Populated
legacy19-table source with claim/document/source/cited request; encrypted backup,
new isolated restore and quarantine, injected mid-upgrade transactional failure
rolled back to0005, retry upgraded to0015 with no drift and original cited replay/
source hashes. Wrong passphrase creates no target; unknown table/head/format,
simulated binary-major mismatch/full-disk error, inconsistent encrypted manifest
and existing/unsafe targets refused. Restored tokens remain invalid even on
post-restore hash failure. Original0005 source/credential unchanged. Latest legacy
backup0.594s/restore0.859s (19tables/1request); current populated54-table recovery
backup0.765s/restore1.312s with original replay/revocation/latest deletion ledger.
These are small fixture timings, not production recovery promises.

Quality evidence: ran all5existing adapters plus heldout on disposable stores;
extraction adapter remains SQLite, labeled accurately. Claim recall/MRR@5=.8667,
documents1.0, heldout recall/MRR/exact evidence1.0, zero known isolation/negative
failures. Other fixture gold/vector/marker results are not real-model quality.
Frozen corpus hashes are canonical across Windows CRLF and reject native/traversal
paths. Aggregate reports contain case IDs/counts/metrics/model identity, no private
inputs; semantic usefulness/citation entailment/uncertainty/follow-up remain null
with rubric. Saved scorecard records actual run time/source and resource limits.
No model download/semantic activation/prompt upgrade or private corpus use.

Android/web evidence: fresh rerun224units0failed0skipped55s; final lint/debug/
instrumentation/unsigned release passed64s (123tasks31executed). Owned read-only
API37 emulator strict cold launches3371/2683/2332ms Status:ok/COLD. First2HTTP
attempts failed stream-provisional timeout; diagnostics showedMissing/NotFound.
Instrumented retry8passed55.072s plusOSgrant6.955s and denial/permanent6.379s.
Combined force-stop resume failed without useful stage output; focused recovery
runner then passed4prepare/resume checks across2actual force-stops and SecurityUI
7.812s. Earlier failures retained; G-41Open, no production Android fix claimed.
All audio drivers synthetic except native availability; no physical/device audio
or older-API claim. Web npmci/contracts/typecheck/lint/build passed,56units6.91s,
production Chromium6passed23.3s on PG. No credentialed recordings. Python audit
0known/41deps and npm0findings/295deps, no-deps/hash-lock/deprecation notices kept.

Proxy evidence: official Caddy2.11.7 archive SHA512 verified and pin recorded;
initial SHA256 assumption failed before execution. Actual template validation plus
isolated TLS routing/auth forwarding/JSON404/admin redirect/nested SPA/SSE and
untrusted-CA/wrong-host rejection passed. Tightened negative harness assertions
needed direct TLS instead of HTTP exception-wrapper introspection; corrected.
Test CA trusted per-process only, synthetic upstream, no system trust or live ADA
connection. Real server auth/isolation is separately covered by PG/browser tests.

Skips/limits: no maintained0005 server checkout in history (0004 then0006), so
matching old-server HTTP remains unverified; frozen schema/current forward replay
is demonstrated. Local model endpoint unavailable, no new real-model inference.
Manual screen-reader, actual trusted private HTTPS, intended live installation,
real sizing/capacity and physical/iOS gates remain separate. Preserve selected
retain-until-owner-deletion and 256MiB/retained quotas; no scheduler/pruning/new
runtime features. G-41 emulator intermittency needs controlled-load tracing before
operational release. Do not infer a fixed product from passed retries.

Cleanup: task-owned validation apps/test packages and USB reverse19822 removed;
read-only emulator5582 stopped. Verified owned PG data path/port55420 before stop;
startup controller held by Windows descendant-waiting stopped separately. No own
18420/19420/19822/55420 listener remained. Prior historical synthetic evidence kept;
no broad cleanup. Normal phone/data/profiles, user services/.env/live DB/grants/
credentials/firewall/VPN/trust store unchanged. No deployment/commit/external
message. Next eligible work: selected follow-up release verification or a separately
chosen later phase with its actual prerequisites; no automatic continuation.

Phase20 closeout — 2026-10-16 America/Phoenix: documentation UTF-8/205local links
passed across27Markdown files;66PowerShell examples and runner parsed without
execution.509tracked files outside16intentional tracked edits byte-identical to
the initial working tree, including all released migrations, contracts/fixtures,
prompts, locks and Android production source.12later-phase files (19,21–31) also
byte-identical. Prior planning/unrelated changes preserved. Whitespace passed;
Windows LF→CRLF notices informational. Code contract remains96paths/132schemas,
head0015; no deployment, live query/migration/backup, physical client or later
implementation. Final run artifacts remain ignored under .pytest_cache/phase20;
saved public scorecard is evaluations/quality-baseline-results-v1.json. All owned
services/emulator/resources cleaned up as described above. Phase20 tooling and
baseline delivered with recorded remaining release gates; stop here.

### 2026-10-16 — separately authorized local operation and DB guide — fa2cbba + Phase20 tree

Scope: user explicitly requested database changes/deployment, allowing a reset
if needed, and one step-by-step Windows database guide. Inspection found the
configured Docker PostgreSQL17.11 application database already at0015/54tables
on127.0.0.1:5433. No pending migration or destructive reset was necessary.

Changed behavior/files: started one current-source loopback API8000 worker,
Ollama11434 with installed qwen3.8:27b, and the freshly built admin preview5173.
Existing healthy Compose db remained running; native PostgreSQL5432 untouched.
Added docs/DATABASE-ADMINISTRATION-WINDOWS.md with access, safe queries, account
commands, migrations, matching17 recovery-client prerequisite, encrypted backup/
isolated restore, transaction practice, guarded optional reset and daily operation.
Linked it from README/HOW-TO/architecture/current state; refreshed G-01 with actual
installation evidence while preserving the original audit and Phase20 history.

Data/API/prompt changes: no schema/API/prompt/source-runtime change, `.env` edit,
model pull, existing credential rotation or existing grant change. No-op Alembic
upgrade and no-drift check completed on the verified intended target. Two original
accounts and all existing saved records retained. Device enrollment, erasure
worker, embeddings and consolidation settings preserved. Only ephemeral synthetic
validation account/content/grant writes plus normal monitoring audits occurred.

Checks actually run/results: Docker pg_isready and safe SQL metadata/head checks,
doctor, API live/ready200 and unauthenticated me401 passed. Through the built
preview proxy, synthetic authenticated me/capabilities, ordinary admin403,
explicit grant then five monitoring reads200, personality/conversation creation,
real Ollama chat and identical completed replay passed. First real generation
18.359s; final full rerun2.297s, two events. Initial final event-count assertion
failed because the one-off harness assumed an object instead of the contracted
list; fixed that harness and reran, with no product change. Both temporary owners,
their exact content/grants removed transactionally; original users/credential/
grant/history/source rows compared unchanged. Minimal monitoring audits retained.

Focused pytest schema/client/admin/admin-HTTP:37passed/2skipped/1warning46.31s,
SQLite plus disposable schemas in Docker17 ada_phase2_test. Two opt-in real-model
metadata probes then explicitly enabled:2passed/1warning2.00s, no generation.
Ruff lint/format160files passed. npm contract freshness/typecheck/build passed.
Guide's synthetic temporary-table practice ran against live PostgreSQL17 and
rolled back completely. New guide's commands were checked against source CLI
interfaces; destructive examples were not executed. Runtime smoke metadata only
is in ignored .pytest_cache/local-install; no secrets/content in reports. Runtime
process logs are local under %LOCALAPPDATA%/ADA/logs, API access logging disabled.

Checks skipped/limits: no actual live encrypted backup/restore, reset, pending
migration or GUI pgAdmin trial. Live PG17 needs matching Windows17 recovery
clients (only18 installed) and a separately retained passphrase before the backup
CLI can run; no new key/artifact was created. No full-suite repetition after the
earlier Phase20 evidence for this docs/operator-only work. No physical/iOS,
manual accessibility, remote HTTPS/LAN/VPN, firewall/trust change, unattended
service/scheduler, sustained-load or semantic-quality claim. G-06/G-09/G-41 stay
open. Ordinary process hosting is not Phase26 supervision or Phase21 connectivity.

Windows evidence: Docker port5433, API8000, preview5173 and Ollama11434 all remain
private/loopback. Services intentionally left running for user access, with
startup/shutdown instructions in the guide; not installed as auto-start services.
Remaining target verification and the local G-01 closure are detailed in STATUS.
Stop at this authorized operational follow-up; no later feature or commit.

Closeout:8UTF-8 documents/108local links and24new-guide PowerShell AST examples
passed. Windows18 psql queried live17 using protected environment, proving the
optional Windows query route while leaving recovery's17-tool requirement intact.
Final health/ready200, previewHTML200, unauthenticated proxy401, live OpenAPI exact
equality and zero leftover temporary owners passed; original counts2/3/4/14/27/
27/27(users/personalities/conversations/requests/events/sources/versions). Git
whitespace passed with informational existing LF→CRLF notices. Reset/restore
examples were parsed/reviewed, not executed; the tested temporary-table changes
were rolled back. Local services intentionally remain running for user access.

### 2026-10-16 — Phase21 A–D — fed5d4b working tree

Scope: implement only private-network connectivity; no deployment/later features.
Read root/plans/client rules, required status/roadmap/architecture/current source,
96-path/132-schema OpenAPI, migrations and test baseline first. Phase20/private
auth/readiness prerequisites exist; no schema/endpoint/prompt change required.

Changed behavior/files: Android ServerProfiles/ServerAddressPanel and transport
preflight add bounded named HTTPS metadata, explicit switch/clear/remove, reviewed
version1 JSON import, credential-free readiness and native TLS/DNS diagnostics.
Profiles do not contain credentials/trust overrides or auto-connect. Existing
server/owner/generation recovery fences and encrypted private journals remain.
Version14/0.21.0-connectivity. Web admin sign-in also probes readiness without
Authorization; native/public503 diagnostics avoid claiming an unknown proxy
failure is a DB failure. Fixed Vite `/health` proxy and strict original-path origin
validation keep development/preview same-origin. New Caddy tailnet template binds
loopback accepting forwarded Host; LAN template defaults to loopback until selected.
New PRIVATE-NETWORK-CONNECTIVITY runbook and disposable real-ADA/Caddy rehearsal.
Updated navigation/current/phase/decision/gap/source records. No camera/deep link,
discovery, login22, certificate bypass, native provider access or new permission.

Data/API/prompt changes: none on server; 0015/96paths/132schemas unchanged. Released
history, Python production source, contracts/prompts/locks preserved. No app DB
migration/write, `.env` edit, live account/grant/credential change, VPN/firewall/DNS/
trust enrollment or live proxy installation. All test writes used disposable
SQLite/owned PG fixtures; fake providers only, no external private data/model run.

Checks actually run: before edits, Android52selectedunits27s, web56units30.75s,
schema/client pytest6pass2PG-not-configured skips8.76s, Ruff passed. New Android
profile tests initially failed with missing types; new web invariants4failed.
Configured PG test DB unavailable; stopped incomplete PG run/recorded browser
startup timeout, then used owned PG18.6/55421 ada_phase2_test. Focused backend
35pass1SQLite-lock skip70.28s; security55pass1SQLite-lock skip78.01s, matching PG
variants ran. Existing Starlette/httpx warning. Not a full backend-suite rerun.

Final Android231units0fail0skip; validation lint/debug/instrumentation/unsigned
release build26s128tasks24executed (earlier full builds74/32/49s). Owned read-only
API37 emulator: profiles/recreation/import1pass8.765s, final profiles/DNS2pass
12.654s, standard platform rejection of laboratory CA/hostname. Host Caddy2.11.7
both layouts passed actual ADA auth/role/ownership/built SPA/six SSE events/cursor/
completed replay, root/host/expiry negatives and stopped-upstream availability;
old Phase20 two-SSE proxy regression passed. Only per-process CA trust/fake model.
Web64units7files8s; pinned contracts/types/lint/build and actual PG-backed built
Chromium6pass24s (keyboard/contrast/zoom/auth/revocation/cleanup). Initial five
browser failures exposed missing Vite health forwarding, then full run passed.
Fresh install/final artifacts/docs/protected-file/cleanup checks follow below.

Failures retained: two emulator recovery runs passed four force-stop stages but
failed SecurityUI deletion waits. Test now waits for confirmation acknowledgement
before owned GET polling and explicit Refresh, emitting safe status diagnostics.
Third full run passed four stages and SecurityUI8.767s; a repeated run failed
voice-draft resume line39. G-41 remains Open; successful reruns do not establish a
production fix. Additional implementation/fixture corrections (Compose context/
nested synchronization, host allowlist, dropped web public flag, wrong DTO,
PowerShell dotted Gradle property) and proxy harness wrong-SNI/header handling are
recorded in STATUS. Corrected actual template Host matching rather than hiding it
in the lab. Logs remain ignored under .pytest_cache/phase21; no secrets/private
transcripts or credential hashes in committed records.

Skipped/remaining target verification: actual Serve daemon/ACLs/VPN revoked route,
real LAN firewall/DNS/system-trusted release TLS, certificate renewal, physical
Wi-Fi/handover, manual assistive review and sustained load. TLS lab is not remote
deployment; emulator negative TLS is not positive release/system trust. G-06/
G-29 target parts and G-41 remain. No always-on, password, research, curiosity or
later phase. Cleanup/final checks follow; stop at21 with these limits.

Phase21 closeout: normal application-ID units/lint/debug/unsigned-release build
passed28s101tasks44executed,231units0fail0skip. Fresh npmci270installed/271audited/
0findings plus contracts/typecheck/lint/64units8.17s/build passed, with the existing
whatwg-encoding deprecation and no lock upgrade. Final direct TLS+emulator and
tailnet-boundary laboratories passed, including stopped-upstream checks; only
test-process CA trust and negative Android TLS evidence, no real Serve installation.

Documentation UTF-8/224local links across17changed/new Markdown files and13guide
PowerShell AST examples passed.199protected paths unchanged, including server
Python/released migrations/contracts/prompts/locks and phase19/20/22–31 plans;
524of551initial tracked paths unchanged outside27intended edits. Exact source/
exported OpenAPI equality96paths132schemas, Ruff lint/format161files and whitespace
passed; existing CRLF conversion notices informational. Logs/receipts remain
ignored under .pytest_cache/phase21, with metadata only in committed records.

Stopped exact owned PG18cluster/data path55421; uninstalled only own Phase21
validation apps and stopped read-only emulator5584. Runner cleaned its separate
physical-named test app/reverse19821. No own19621–24/19631–34/19821/55421/18420/
19420/18763/5173 listeners or device remained. Harnesses removed their temporary
SQLite/CA keys. No normal app/phone, live service/.env/DB, Docker, trust store,
firewall/DNS/VPN or real credentials/grants touched. Preserve mixed recovery
evidence and open G-41; next eligible feature is separately selected Phase22,
not automatic continuation. Stop at21, without deployment or commit.

### 2026-10-16 — Phase22 password/session implementation — fed5d4b + preserved Phase21 tree

Scope: selected22only. Read required rules/architecture/plans, current auth/OpenAPI,
migrations, owner/erasure/recovery and both clients/tests before writing. Initial
559file snapshot preserves prior Phase21 changes. No live migration/password/grant,
deployment, real account operation, external message or later phase.

Changed behavior/files: new login_models/passwords/login_api plus migration0016;
existing security gate/dependencies authenticate legacy/device/session credentials
and fence every stream batch. Exact pre-auth routes have body/time/rate/hash
admission. Distinct normalized operator-assigned login, pinned bounded Argon2id,
generic/dummy verification, digest-only rotating families, owner-locked reuse/reset,
expiry/revoke/current-all logout and current-password change. Refresh delivery loss
recovers by password sign-in. Auth metadata remains available during erasure;
launcher ignores forwarding headers. CLI hidden enrollment and safe credential
metadata keep admin grants and legacy/device policies separate.

Android15/0.22.0-sessions adds password mode, refresh-only v12 Keystore persistence,
memory access, owner/epoch-verified GET-only reopen/renewal and password/session
Settings. Advanced bearer/v1–v11 recovery remains compatible. Browser adds HTTPS
host-only HttpOnly/Secure/Strict cookies, exact Origin/header CSRF, serialized auth,
short-lifetime renewal, current/all sign-out/password change and cross-tab owner
response fencing before decoding. No private POST replay or JS token storage.
Scoped instructions/standards/UI spec now describe the selected cookie extension.

Data/API/prompt changes:0016/57tables; backupv2 with restored password/session
quarantine and frozen0015/v1/0005 compatibility; retained security inventory disclosed
in erasure previews. Contract105paths/138schemas; old132schemas/96paths unchanged
apart from additive cookie-security alternatives. Prompt/evidence/request/replay
history and released migrations/other phase/native trust files remain unchanged.
New password/session guide covers installation, hidden prompts, normal client use,
limits, revocation, encrypted recovery and troubleshooting; README/architecture/
current state/roadmap/gap/status/decisions/sources updated without rewriting prior
validation as a new run.

Checks actually completed: baseline33passed31skipped28.48s; focused81passed2skipped
153.67s; expanded password/old0015recovery24passed1skipped39.11s; security/stream/HTTP
107passed3skipped197.03s; later auth/contract61passed3skipped94.03s and corrected
failure cases4passed13s. Skips here are SQLite row locks, with PG18variants run.
Native matching-major encrypted recovery preserves completed replay and erasure
ledger, nulls recovered password authority and revokes families. Argon2 five
hash+verify samples median114.76ms, range112.79–117.14;2slots/64MiB each, no sustained
or peak-RSS claim. pip check/Ruff168files passed.

Intermediate full pytest777passed25skipped3failed1182.24s is preserved. Two failures
were old bearer-only OpenAPI expectations; one SQLite HTTP chat503 did not recur
in focused SQLite/PG checks. Fixed the fixture's inherited background-worker
mismatch, without claiming a product reliability fix. Final full818case/57module
collection ran in3independent disposable-data groups; exact closeout below.

Android final236units/0fail/0skip, lint/debug/instrumentation/unsigned-release
build42s/240tasks25executed; isolated API37 emulator password UI/Keystore/explicit
renewal13.019s then actual force-stop/reopen/revoke5.655s passed. Runner verifies
separate APK IDs, accepts emulators only, and cleans validation packages/reverse.
Earlier false recreation-rotation expectation and empty-field label assertion
failed, then were corrected; G-41 is not inferred fixed. Initial journal version/
fake/logout/import failures were resolved before final builds.

Fresh npm ci270installed/271audited/0findings;67units7.61s plus contracts/types/lint/
build. Final production PG18 Chromium6passed33.6s. Real Caddy TLS browser passes
password/cookie/CSRF, automatic renewal/reopen/logout, non-admin denial, two-tab
owner fencing and password change. Public-ready transport receiver and legacy/
message assertions were corrected after failed checks. No credentialed recording;
ephemeral leaf pin is per-browser-process only. Both Phase21 TLS/SSE routing
laboratories passed again.19docs/222links and3PowerShell examples parsed without
execution; contract/protected-file/whitespace checks passed.

Windows/PostgreSQL evidence: owned PG18.6 loopback55421 and dedicated disposable
schemas/databases only; old native5432 and application5433 unchanged. Initial
PG launch without its port override failed, then corrected. No Docker/live repair.
Final grouped verification/owned-service cleanup appended when complete.

Skipped/remaining: no application0016installation, real password enrollment or
browser-origin configuration; no physical S24FE/Android16, positive trusted release
HTTPS, real network/VPN/firewall/DNS/renewal, manual password-manager/assistive,
other-browser, sustained authentication/peak-memory or real-model evaluation.
Opt-in Ollama/long-model checks remain skipped. G-06/G-29 and G-41 remain open.
Next eligible work requires a separately selected phase; implementation stops at22.


Phase22 final closeout: all818collected cases across57test modules were covered
once by three independent migrated SQLite/PG18 disposable-data runs:257passed/
15skipped426.09s;187passed/3skipped363.96s;349passed/7skipped556.37s. Aggregate
**793passed,25skipped,0failed**. The25skips are17SQLite native-row-lock cases
(whose PG variants ran),2opt-in non-generating Ollama health cases and6opt-in real
agent-model cases. No missing PostgreSQL/recovery-tool skips. The existing
Starlette/httpx deprecation warning remains. These results supersede the failed
intermediate monolithic run without erasing it.

Final review added3web account-switch race cases before fixing late password-change
acknowledgements/logout errors: all3initially failed, then passed after generation
fences. Fresh final web contracts/types/lint, **70units/8files10.14s** and production
build passed. Rebuilt-current-UI PG18 Chromium **6passed22.0s** and the actual TLS
password/cookie/CSRF/automatic-renewal/reopen/logout/two-tab/password-change drill
passed again after those guards. Previous6passed33.6s and failed wording/locator
checks remain dated development evidence. No recordings or real credentials.

The legacy Android token adapter now refuses password-mode refresh material; its
existing encrypted-store test verifies this boundary. Final normal-ID **236units/
0fail/0skip**, lint/debug/instrumentation/unsigned-release build passed **24s/
240tasks25executed**. Latest emulator password stages remain13.019s/5.655s, including
actual force-stop. Normal artifact packaging also passed8s/217tasks; the validation
runner's negative guard rejected normal-ID APKs before installation. Only separate
validation APKs were ever installed on the owned emulator.

Frozen recovery inventories were checked explicitly against current metadata:
0015has54tables,0016has57, owner erasure45. No released migration, prompt, other
phase or native trust-file change; old132schemas/96paths remain identical except
the selected cookie security alternative. Final static/document/whitespace checks
are recorded below. All task validation services are stopped: owned PG55421 path
validated before stopping, emulator5584 terminated, validation APKs/reverse removed,
zero disposable schemas/restore databases left, no task listeners on18422/19422/
18423/19822/19621–19624/19631–19634/18763/5173/55421. Per-run CA/private-key/SQLite
fixtures were removed by their runners. Native5432, Docker/application5433, live
accounts/configuration and system trust were untouched. No deployment/commit or
later phase. Live0016 enrollment/installation and the previously listed physical,
network/manual/load/model/G-41 target gates remain pending.

Final static closeout: 22UTF-8 documents/243local links passed;3guide PowerShell examples and start.ps1 parsed without execution. 57released migration/prompt/other-phase/native trust/client-lock-wrapper paths remain byte-identical to the initial snapshot. OpenAPI105paths/138schemas passes the old132schema/96path compatibility comparison, with only the selected cookie security alternative. Ruff lint/format168files and Git whitespace passed.


### 2026-10-16 — authorized private Windows/Tailscale setup — fed5d4b + worktree
Scope: user-selected environment setup and repeatable guide after Phase22; local
private operation explicitly authorized. Preserve all pre-existing uncommitted
Phase21/22 work. No Phase23+ or unattended Phase26 service.
Changed behavior/files: ignored dotenv corrected/synchronized, address reference
metadata added and private ACL applied; exposed DB role credential rotated with
unchanged57table inventories and same-volume Compose recreation. Pinned Caddy
manual install/start/check helpers and executable hash; detailed Windows/Tailscale
runbook and entry links. Fixed missing login_models import in migrations/env.py
only after a fresh-process regression reproduced the operator check failure.
Data/API/prompt changes: live database was already0016/57tables; no reset/migration,
released migration edit, API/export change or prompt change. All existing owner
IDs, account legacy/device credentials and admin grants retained. Exact synthetic
validation owners/password/session rows removed; security audit metadata retained.
Checks actually run and results: affected SQLite/real disposable PG17 password/
fresh-process Alembic29passed1expectedSQLite-row-lockskip33.43s; fixture DB cleaned.
Live0016/check/doctor/pipcheck pass. Web contracts/types/build/lint and70units8files
7.56s pass. Actual Serve/system-trusted TLS1.3 route: readiness/admin200, private401,
root404; Chromium built password form/non-admin denial; HTTP browser cookie/CSRF/
rotation/logout/owner and native password rotation/old-access rejection/logout
pass. All temporary auth fixtures cleaned. Ruff245files/format/Gitwhitespace,
2helper AST checks, validCaddyconfig/invalidarchive refusal and21guidePowerShell
syntax examples/5local links pass. Optional guide commands were not all executed.
Checks skipped/blocked and reason: full backend/Android suites already ran for22
and were not rerun for this bounded helper/docs/metadata fix. No new inference,
physical voice/release-HTTPS/reopen/chat/cellular/SSE/iPadSafari/manual-accessibility/
renewal/load evidence, live encrypted backup or restore. Native18 backup clients
still mismatch live17. Earlier no-deployment test records remain historical.
Windows/PostgreSQL/device/model evidence: existing DockerPG17.11 loopback5433;
API8000/Caddy18764/Ollama11434 loopback, Tailscale443 private only/noAllowFunnel.
Existing S24FE Android16/version15 app and Tailscale Android/iPad online observed;
model listed, no new generation. Background launcher receipt/log paths in guide.
Corrected failures: read-only fsync staging rolled back before writable retry;
initial PS5 module lookup/HTTPS502 corrected by PS7 launcher; synthetic missing-
Content-Type415 corrected to valid-JSON CSRF403. Initial owner password too short
was rejected; hidden local enrollment retry opened, secret never captured.
Remaining issues: confirm retry enrollment plus real owner browser/phone checks;
retain physical/release/reliability and backup gates. Results will be appended.
Next eligible checkpoint: finish user-entered enrollment/client verification for
this setup. Later feature phases still require explicit selection.


Setup enrollment follow-up: the initial short-password rejection was corrected
by the operator's hidden-prompt retry. Local metadata now confirms the existing
admin owner is password-enabled with login `your-admin-login`; its UUID/grant
and the two other accounts are unchanged. The local success receipt is timestamped
2026-10-17T00:35:35Z (2026-10-16 America/Phoenix). No password was captured by the
agent. Real owner browser/phone use remains pending user results, distinct from
the already passed synthetic live HTTPS protocol/browser checks. Final document
check:9updatedUTF-8 files/111local links passed; Git whitespace and affected Ruff
lint/format passed after recording the guide/status changes.


Physical setup confirmation: the user reports the S24FE server readiness check
and ordinary password sign-in both work through the real Tailscale HTTPS origin.
This is current debug app15/0.22.0-sessions evidence, not a signed-release,
reopen/refresh/chat/SSE/cellular/voice test. The user's console confirms successful
hidden-password enrollment; agent metadata independently confirms password-enabled
`your-admin-login` on the existing granted owner. Browser opening was not an
enrollment side effect: a shell URL launch was rejected as blocked by policy and
the browser connector had no available Chrome. The user was given the exact
clickable HTTPS/admin URL for manual opening/sign-in; that result is pending.
Final scan found no current DB secret/URL in changed/untracked repository files;
standalone live alembic check and Git whitespace passed again.


Private setup closeout, 2026-10-16 America/Phoenix: the user confirms the laptop
admin dashboard opens after ordinary username/password sign-in, in addition to
the S24FE's successful real HTTPS readiness/password sign-in. Backend metadata
confirms active Android and Admin browser password families for the same existing
granted owner; all3original owners remain and schema is0016. Manual browser opening
resolved the unavailable automatic-launch path; no credential UI was automated.
Services remain running for use on loopback API8000/Caddy18764/Ollama11434, with
private Tailscale443. Enrollment and these two actual sign-in gates are now closed;
the earlier pending entries above retain their chronology. Guide reflects the
confirmed setup. No new model generation, physical reopen/refresh/SSE/cellular,
iPadSafari, signed-release HTTPS, voice, certificate renewal/load or live encrypted
recovery claim. No further phase implemented.


### 2026-10-16 — Phase23 A–E — base fed5d4b plus existing working tree

Scope: only answer quality/memory relevance, preserving the pre-existing
Phase21/22/setup edits. Read root/plans/Android rules, requested phase, current
README/architecture/state/standards/workflow/status/roadmap and OpenAPI/source/test
baseline first. Existing0016/private memory/episodes/review/session adapters meet
prerequisites; no later dependency was implemented or live service deployed.

Changed behavior/files: temporal.py/quality_api.py add owner-only explicit calendar
resolution/whole-window claim lookup and request-frozen context diagnostics.
quality_context.py/service.py/learning.py rank original same-chat history and
already-authorized continuity for explicit v5. personality.py preserves old v3/v4
bytes/defaults and adds v5; existing PromptChange/revision/replay fences remain.
Android app16/0.23.0-quality adds interval/source/correction and explicit upgrade
controls, exact loaded-proposal grouping/conflict cues and typed API capabilities.
No automatic save/extraction/review approval or new background work.

Data/API/prompt changes: head0016, no migration/dependency/storage table. Four
additive paths/five schemas;105old paths/137non-capability schemas compared equal,
three additive capability properties. New chats remainv4; v5 opt-in. Windowv1 is
valid-time overlap/current recorded state, claim-only; old point/--at behavior
unchanged. V5 history50/continuity20 candidate bounds and exact source spans remain
under the whole prompt budget. Old completed replay and failed-revision fences
are tested. Sixty-eight protected files and old prompt bytes match turn start.

Checks actually run and results: initial relevant baseline82passed/4SQLite skips;
affected retrieval/learning/storage/baseline61passed/2skips; expanded Phase23
17passed; three later corpus/path/CRLF/emulator-package guards3passed. Full-suite
result/skip breakdown and disposable PostgreSQL closeout are appended below.
Ruff lint and final format177files passed; pip check passed; alembic heads0016.
OpenAPI exported/types regenerated; web typecheck/lint70unit tests/production build
passed. Android239unit tests, lintDebug, debug/instrumentation/unsigned release
builds passed. Separate API37 emulator real HTTP/PG/session flow1passed (11.002s):
interval/Unicode conflicting cards/exact source/explicit v5/document opt-in.
Validation app/reverse/schema removed, emulator stopped, normal APKs rebuilt;
no phone/normal app install/reset. UTF-8/local-link/PowerShell example/whitespace
checks passed; final documentation count follows at closeout.

Development failures preserved: missing new routes failed before implementation;
a test-only evidence field path and later pytest import were corrected. Android
serializer-name compile error corrected. First emulator install raced boot,
cleaned fixture and passed after boot completion. Initial two-recent-pair fixture
ranking still omitted old relevant history; one-recent-pair policy fixed that
before final native run. Ruff found one signature-format change and passed after
formatting. Initial policy-digest probe used assembled prompts rather than the
recorded policy-only bytes; the documented definition matches final source.

Windows/PostgreSQL/device/model evidence: owned PostgreSQL18.6 on55421/dedicated
ada_phase2_test plus migrated SQLite; original app PostgreSQL17/runtime untouched.
Pinned Windows Python3.12/JDK21/SDK37. Public corpus frozen8development+8regression
holdout, SHA256 in manifest; initial SQLite fixture32outputs, final PG fixture32,
native installed qwen3.8:27b32. Model digest aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813
confirmed before/after. No raw private data, credentials or quotes recorded here.

Measured decision: both policies recall1.0 (5positive development/4holdout),
MRR0.9/1.0; zero detected owner/project/deleted-source/exact-span failures. Codex
qualitative review of actual32answers is not independent human validation.
Fully useful developmentv4/v5=8/8→6/8, holdout5/8→8/8; intervals overlap and output
samples are single-run. V5 supplies the relevant old original turn but date-boundary
wording/brevity regressions remain. Medians4.272→4.716s development/3.482→3.922s
holdout, first cold55.55s and uncontrolled validation load: no SLA/general factual
accuracy claim. Keep v4 default, v5 explicit. Existing13query hybrid fixture shows
lexical recall0.4286 vs hybrid1.0 but synthetic vectors are not native evidence.
Supported embeddinggemma digest absent: no download, semantic remains disabled.

Checks skipped/blocked and reason: native embedding/index/GPU/working-set benefit
unmeasured without matching installed weights; private evaluation not opted in.
Independent larger/new-corpus review/repeated warm performance, native date/brevity
and lexical noise cases remain. No new Chromium runtime tests for type-only web
change. Physical S24FE/TalkBack/large-font/signed-release HTTPS/network handover,
voice/G-41 and live recovery/soak are not closed by this phase. Claim-only intervals
do not add chat interval options or document/historical-alias interpretation.

Remaining issues and next eligible checkpoint: details/commands in
[the quality guide](../docs/ANSWER-QUALITY-AND-MEMORY-RELEVANCE.md),
[frozen manifest](../evaluations/answer-quality-manifest-v1.json) and
[reviewed results](../evaluations/answer-quality-results-v1.json). Phase23 exits
with explicit opt-in/disabled decisions. Stop here; Phase24–31 remain planned.
No deployment, live migration, model download or automatic activation.


Phase23 verification closeout, 2026-10-16 America/Phoenix:

- Full `python -m pytest -q -ra` against migrated SQLite and disposable
  PostgreSQL18.6: **816passed/25skipped (1058.84s),841collected cases**. The25skips
  are17SQLite row-lock cases (PostgreSQL counterparts ran), two opt-in generation-free
  Ollama health probes and six opt-in legacy native-agent probes. Those opt-ins
  were not enabled; the separate32answer Phase23 native run is distinct evidence.
  One existing Starlette/httpx TestClient deprecation warning remains; no blanket
  dependency update. Environment: ADA_TEST_DATABASE_URL selected only the dedicated
  loopback55421/ada_phase2_test fixture and ADA_TEST_PG_BIN selected native18.
- Later `pytest -q tests/test_quality_phase23_evaluation.py`: **3passed (0.17s)**,
  run separately after the full suite had collected. New bounds/conflict and
  active-upgrade tests were included in the full run. No claim that the later
  three were part of that841case invocation.
- Disposable fixture schema/restore-database inventory was empty after teardown.
  Validation18423 listener absent, emulator/reverse/separate APKs removed and
  owned55421 PostgreSQL stopped after verifying its workspace data path/port.
  Existing application DB/API/proxy/Ollama and phone were not redeployed/modified.
- Final source checks: Ruff lint/format177files, pip check, compatibility and
  protected-file/prompt audits passed. Documentation/contract closeout follows
  below if additional metadata checks are recorded. Earlier local failures,
  skips and remaining target/model limits above are preserved.


Final Phase23 metadata checks: `npm run contracts:check` passed;13updated UTF-8
documents/197local links resolved and six PowerShell example blocks parsed.
All49changed/new phase files were scanned against configured credential values
with zero matches (values were never printed). Final Ruff lint/format177files
passed. Repository-configured `git diff --check` passed. A diagnostic attempt
that overrode autocrlf=false falsely flagged existing Windows CRLF as trailing
whitespace; it made no file/config changes and was replaced with the normal
repository-configured check. No line-ending mass rewrite was performed.
Full-suite/fixture teardown left no disposable schemas or restore databases;
owned PostgreSQL55421 and the API37 emulator are stopped. Normal APK metadata is
app16/0.23.0-quality, with no installation. This completes Phase23's bounded
local exit; all skips, native regressions and remaining target checks above remain.

## 2026-10-17 America/Phoenix — Phase24 secure web research

User scope: only phase-24-secure-web-research; inspect source/OpenAPI/tests first,
preserve contracts, record actual checks/skips and stop without deployment. Started
clean at9e06312, recorded594file hashes/109paths/143schemas; read root/scoped rules
and required architecture/state/standards/workflow/status/roadmap/phase. Existing
approval/receipt, erasure/recovery and readiness prerequisites met independent
implementation needs. Baseline105passed/2expectedSQLite-lock skips156.72s on
SQLite/nativePG18.6; new missing-route failure-first1failed/1passed/2deselected.

Implemented a default-off actual isolated Linux Docker egress broker: three-file
secret-free digest/snapshot-pinned image, local daemon only, source-bound manifest,
default-drop firewall, post-setup UID65534/capability drop/seccomp/read-only, no
mounts/application env/proxies/socket. Validate all DNS addresses, pin publicIPv4
socket/TLS hostname and actual peer. No arbitrary sites, IPv6 transport, JS,
subresources, cookies, authenticated browsing or external writes. Python `/3/`
docs and English Wikipedia main pages only; no-key Wikimedia REST search after
primary terms/rate/privacy/User-Agent review. Owner-authorized public contact is
only in ignored local configuration and Wikipedia's exact outgoing-header preview.

New owner research protocol reserves exact preview/nonce before any fetch and
requires new matching unexpired authority for every call. Three total calls,
zero automatic redirects,1MiB identity-only body,32768codepoint extraction with
truncation flag,15s network I/O plus bounded DNS/setup, two slots/10starts per
minute. Network/model I/O outside transactions; cancellation/epoch/revocation/
lease/generation fences and unknown/no-auto-retry. Immutable untrusted W sources
with saved hash/spans/URL/time/parser/terms, snippets distinct, local answer with
shared admission and no-refetch completed replay. Explicit save creates imported
untrusted note, never personal factual memory. No automatic private context export.

Reused existing AgentRun/Step/Approval/Receipt inventory with separate protocol;
old agent routes reject it. Head0016/57tables unchanged; existing45content-table
erasure/encrypted recovery covers full private URL/query/source receipts. Added
8path templates/9methods/13schemas,117paths/156schemas total. All109old paths and
142non-capability schema definitions unchanged; optional web capabilities defaulting to `disabled`
only. Old prompts/chat/replay/citation contracts, migrations, dependency locks,
wrappers, release TLS and later-phase plans unchanged.

Android17/0.24.0-research implements real API preview/confirmation/receipt/snippet/
next-call/source/local-answer/note/cancel UI and encrypted v13 exact journal,
v1–v12 reads, identity/server/scope/epoch fences, storage-before-POST and GET-only
reopen. Independent UTF-8 hash/Unicode quote validation. Admin retains aggregate
metadata only; generated web types refreshed. Detailed setup/usage/boundaries in
[SECURE-WEB-RESEARCH](../docs/SECURE-WEB-RESEARCH.md), with current-state/architecture/
contract/roadmap/checkpoint/decision/reference records updated.

Actual checks: final affected SQLite/PG/contract/recovery70passed/1expectedSQLite
row-lock skip58.26s; peer/SNI/no-second-DNS1passed/37deselected separately. New
redacted-invalid-contact configuration test is included in fresh full rerun below.
Tests include actual PG concurrent single-fetch approval, revoke/cancel/unknown/
crash/expiry, owner/protocol boundaries, hostile URL/IP/MIME/HTML/compression,
source integrity/trust, capacity and no transaction across network/model, actual
erasure and populated encrypted native-PG restore/replay/credential quarantine.

Docker29.8.2 Linux: startup9/9denied, independent reachable private-canary positive
control followed by10/10restricted denials. UID65534/caps0/seccomp/read-only/noenv/
nohostfiles proof passed. Final image35a12c82880775b20d8f0fd9d022e2215e45e2e6f05ee2c237f544edecb70898.
Corrected public pilotPython15139codepoints/Wikipedia3snippets completed with no
truncation. Native integrated public API/PG/Docker/qwen3.8:27b answer/source/replay
passed; model digest aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813.
Exact source verified, answer hadIANA/W1, warnings empty, completed replay equal.
Its image6542306808d8fc02caffcdde1daaa2c1398e5b9002b44faacbb0441f7a4b3fab
predates final disclosure-copy rebuild; final image isolation tested separately.
One native public marker-checked sample is not general accuracy/entailment or
prompt-injection immunity. No model download/private evaluation was performed.

Android244unit tests and lint/debug/instrumentation/unsigned release builds passed;
normal APK rebuilt again after final deadline-copy change. Separate API37 emulator
real HTTP/PG fixture with explicit synthetic broker/model: approval/source/answer
stage7.489s and actual force-stop→restore/GET-only stage3.691s,2passed. Runner
removed validation APK/reverse/schema. No physical device/normal app install/reset.
Web typecheck/lint70units/8files/production build and finalcontracts:check passed.
No new Chromium run for generated-type-only web change. Ruff lint/format191files,
pip check and normal repository-configured git diff --check passed. Metadata and
service/emulator cleanup verification are appended at final closeout.

Earlier corrected failures retained:8failed/36passed from incorrect Conversation
key lookup fixed to owner-filtered select;20setup errors/36passed from transient
missing import;2failed/54passed from wrong test-only deletion-preview route.
Corrected targets59passed/1skip. Android positional capability constructor compile
failure fixed by appending default fields. Cancel test coroutine scheduling and
emulator exact-text assertion corrected; both force-stop stages then passed.
Ruff signature/noqa issues fixed and fresh checks passed.

Privacy incident/correction: first public pilot sent configured operator contact
to Python docs as well as Wikipedia. Reported to user; corrected recipient-specific
preview/header selection and independent worker before-connect rejection. Added
negative tests and reran actual corrected public fetch/search successfully. No
contact value, private source quotes or credentials are recorded in repository
plans/logs. The user-authorized contact remains only in ignored configuration.

Initial broad suite collected during evolving export/header changes returned
872passed/6failed/26skipped1124.10s:2stale-export contract failures and4old-collected
header fixture failures against updated worker guard. Fresh contract5passed and
affected70passed/1skip, followed by frozen-source full rerun, actual result below.
The failed invocation is not rewritten as a passing run.

Environment: owned nativePG18.6 loopback55421/ada_phase2_test, WindowsPython3.12,
JDK21/SDK37, ownedAPI37emulator5584, DockerDesktopLinux29.8.2 and existing native
Ollama/qwen. App PostgreSQL17/private API/Tailscale route, accounts, normal APK and
phone untouched. Local contact setting added as authorized, feature still disabled;
no service activation/migration/deployment, search purchase or later phase.

Skips/remaining: full-suite skip breakdown follows. PhysicalS24FE/Android16,
TalkBack/large-font/signedHTTPS/handover, broader hostile-source/native quality,
resources/daemon-failure/soak and earlier voice/G-41 remain. Reverify isolation on
installation host before explicit activation. No live backup/restore/erasure or
private dataset run; disposable native recovery is separate evidence. Phase25–31
stay planned. This session stops at Phase24.

Final adapter audit found a blocking Docker stdout read that could outlive the
removal timer. Failure-first1failed/39deselected; fixed host CLI communicate to
23s deadline plus bounded best-effort removal/termination. Unknown remains unknown
and cleanup failure cannot skip CLI kill; no retry. Worker/policy/image unchanged.
Fresh policy40passed0.10s; fresh affected policy/research/PGrestore/contracts
**73passed/1expectedSQLite-lock skip53.99s**. Repeated actual private-canary/isolation
and corrected public Python15139codepoints/Wikipedia3snippets passed on final
image/adapter. The ongoing broad run imported the earlier adapter and excludes
the last test; full-run provenance below remains separate from final affected
evidence. Public contact appeared in a transient ignored failure log, was redacted
and artifact scan rerun; no configured DB password was found. Final configuration
validation hides input values in errors. Owned emulator5584 stopped; no separate
validation APK/reverse or fixture18423 listener remained.

Provenance audit: added unfinished-run provider/model drift rejection, preserving
original completed replay after configuration changes. Failure-first2SQLite
failed/2PGskipped/26deselected without a PG URL. Fresh final combined policy/
research/native recovery/contracts **77passed/1expectedSQLite-lock skip57.57s**
with nativePG18 configured; all four drift cases and the stalled-Docker test ran.
These five final cases/guards postdate collection/imports in the broad run below;
do not combine their counts into a fictitious full-suite invocation.

Broad rerun completed: **886passed/26skipped1082.68s (18m02s),912cases** on migrated
SQLite/disposable nativePG18.6. Skips:18SQLite locking cases with PG counterparts
executed,2opt-in non-generating Ollama health probes and6opt-in legacy native-agent
probes (not enabled). Existing Starlette/httpx TestClient warning remains. The
public native research sample is separate evidence, not those opt-in probes.
Final host/provider guards and later proof tests remain separately verified;
earlier failed broad invocation is preserved, not relabelled.

Strengthened read-only proof before closeout: `/broker` directory permissions
could produce a false positive. Require EROFS from world-writable `/tmp` instead
of accepting arbitrary write errors. Failure-first2failed/40deselected, fresh
policy42passed0.11s. Rebuilt final image
d494abd80498712e64dcdfeb6fd4560751ab2d4ff5526552d7d6227b4a3f725a,
then actual startup9/9denied/private-canary positive control→10/10denied plus
UID/caps0/seccomp/EROFS/noenv/nohostfiles passed. Corrected public Python15139
codepoints and Wikipedia3snippets passed again with no truncation. Existing native
answer report retains older image provenance; no model rerun is claimed for a
self-test-only worker change. These two cases postdate broad collection. Final
combined affected result and cleanup follow.

Phase24 final closeout: final policy/research/nativePG recovery/contracts
**79passed/1expectedSQLite-lock skip49.00s**, including all7post-broad-collection
cases (Docker deadline1/provider drift4/EROFS2). Broad886passed/26skipped remains
its actual earlier invocation. Ruff lint/format191files, pip check, web contract
freshness and normal Git whitespace passed. Protected139files and all109old paths/
142non-capability schemas unchanged;51changed/new repository files scanned for
configured credentials/contact with zero matches. Thirteen UTF-8 docs/205local
links and10PowerShell blocks checked. Final manifest source hashes/current image
and Windows POSIX path serialization verified. Ignored artifacts scanned after
contact-log redaction; no configured credential/contact matches remain.

Cleanup:10empty schemas from initial setup errors verified under owned fixture
role in isolated55421/ada_phase2_test, with zero relations/routines/types; dropped
only those namespaces using RESTRICT. Final all-non-system schema/restore/recovery
database inventories empty. Owned nativePG55421 stopped after resolved workspace
datadir/loopback port check. Owned emulator5584 stopped; separate APK/reverse,
fixture18423 listener and broker containers absent. Normal debug APK metadata is
dev.ada.assistant.debug/app17/0.24.0-research, rebuilt without installation. Docker
engine/unrelated containers/native Ollama/private API/proxy and app DB untouched.
Ignored local feature config freshly checked: disabled, manifest unset, approved
public contact present. No live backup/erasure/migration, activation/deployment or
later phase. Phase24 bounded local exit complete; documented physical/host/quality/
soak/voice/G-41 limits remain open.

### 2026-10-17 — Phase25 A–E — HEAD9e06312 + working tree

Scope: only conversational curiosity. Read AGENTS/README/architecture/current
state/standards/workflow/status/roadmap/plans README, single requested plan,
Android rules, current source/OpenAPI/migrations/tests. Captured615-file filesystem
baseline including uncommitted Phase24, not only GitHEAD. Existing explicit review,
settings/continuity/relevance prerequisites present; physical/reliability gates
remain inherited limits. No subagents, new dependency/model, live DB operation,
deployment, external message or later-phase implementation.

Changed behavior/files: new `curiosity.py`, typed API/contracts/models, Android
controller/settings/inbox/chat cards and encrypted journalv14 queue; exact policy/
question/action/open/answer recovery. Default-off five-topic controls, bounded
cadence/quota, generic/exact-original catalogue, uncertain source premises and
inspectable original spans. Actual answer precedes an optional companion. Opening
creates no user event. Typed answers remain ordinary owner chat with existing
trust; claims/preferences still require explicit review/settings. No hidden
relationship/psychological inference, timers, push or memory extraction. Global
off has reserved client/server capacity even after ordinary-write quotas.

Data/API/prompt changes: additive0017 (60tables/48owner-content), new explicit
backup-v3 retaining0015/v1 and0016/v2 compatibility. Restore verifies counts then
disables curiosity/requires fresh opt-in and quarantines credentials. Lower
released downgrade preflight copied into new0017 before any SQLite DDL; old
migration files preserved. Optional versioned budget-bound navigation context;
historical prompt versions/request snapshots/fingerprints/replay unchanged.
Nine new paths/eleven methods/twelve schemas;126paths/168schemas. Existing117paths/
155non-capability schemas preserved; two additive capabilities. Journalv14 reads
v1–v13. Android18/0.25.0-curiosity; wrappers/dependencies unchanged. Guides, roadmap,
current state, decisions, phase checkpoint evidence and generated contracts updated.

Checks actually run and results (each count is its own invocation):

- Relevant baseline expression/learning/storage/quality/recovery/contracts:
  89passed/3expected SQLite-lock skips133.11s, SQLite/nativePG18.6.
- Failure-first missing endpoint:1failed/1PG-not-configured skip/14deselected.
  Initial implementation16passed17.77s. Epoch/context/crash reconciliation:
  2failed/2PG-not-configured skips/16deselected before fixes. Existing-primary-
  question suppression1failed/1PG-not-configured skip/26deselected before fix.
- Native restore consent1failed/7deselected5.17s, fixed by post-verification
  opt-out. Expanded affected run102passed/3failed/2skipped198.11s: two deferred-
  clock tests anchored to creation instead of action time (fixed clock fixture),
  one old expected lower downgrade error (copied preflight into new0017/updated
  current-head expectation). Fresh affected105passed/2expected skips187.17s.
- Full pytest930passed/27skipped1283.97s,957cases; existing TestClient warning.
  Nineteen SQLite-lock skips have executed PG counterparts;2opt-in non-generating
  health/6opt-in legacy native-agent probes not enabled. This is not a claim that
  twelve subsequently added failure cases were present in that full collection.
- Reserved server-off capacity failure-first1failed/1PG-not-configured skip/
  30deselected; configurable reviewed cap/final off slot fixed. Fresh quota/
  failed-answer retry/provider-outside-transaction/revocation target43passed/
  1SQLite-lock skip71.20s. Pre-admission UTF-8 budget rejection and concurrent
  request-ID collision failure-first2failed/2PG-not-configured skips/36deselected.
  Fixed durable rejection/state rollback, exact conversation/content fingerprint
  binding and client receipt lookup before clearing answer intents. Final two
  modules47passed/1expected SQLite quota-lock skip99.55s, with PG enabled.
- Android builds/unit/lint ran repeatedly as behavior changed: initial244units,
  then249/250/251/252/253. Final254unit tests, lint/debug/androidTest/unsigned
  release passed. Failure-first reserved journal off slot and quota cooldown
  selected tests failed before their guards. Oversized Unicode answer selected
  test failed before friendly4000-codepoint validation; final test now passes
  without persistence/POST/exception. Client4xx recovery keeps unknown/failed
  exact intent, clears only durable rejection/completion, prevents second UUID.
- Separate emulator build initially rejected because PowerShell split an unquoted
  Gradle property; fixed by quoting the whole `-PadaValidationApplicationId=...`
  argument. First HTTP test used deliberately unavailable browser-provider fixture;
  added explicit curiosity-only FakeProvider flag in disposable fixture. Default
  production/provider behavior unchanged. Next two attempts exposed answer/
  question refresh timing (one stale assertion, one20s timeout). Added safe
  metadata-only timeout diagnostics and stronger existing timeout condition.
  Two complete force-stop passes:9.460s/4.585s and8.765s/4.935s. Following answer
  receipt fix fresh stages8.167s/4.103s. Final post-size-guard stages6.809s/3.107s
  passed. Each uses actual HTTP/nativePG/password/Keystore, separate validation
  package and real force-stop; lost acknowledgement simulated by retaining exact
  encrypted action after real write. Startup GET receipt checks caused no
  duplicate user event or POST. Passes do not prove G-41 reliability.
- Public frozen6development+3holdout corpus passed twice with native mode. Fresh
  final report includes one installed loopback qwen3.8:27b answer/replay, digest
  aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813.
  Corpus SHA256e4f43bfe09a2ae4e67c3c305a48074f96ffe5727916697fa5b599b48290bc745.
  Codex reviewed public sample: on-topic single question, no invented private
  premise. Topic/source/dedup assertions and synthetic accepted/skipped/helpful
  counts are not independent relevance/entailment or actual owner helpfulness.
  Temporary SQLite only; no private corpus, application data or web research.
- Web contract generation/freshness/typecheck/lint,70unit tests/8files and build
  passed. Runtime Chromium suite not repeated: only generated contract/capability
  changes, no curiosity web UI. Ruff lint/format200files, pip check and normal Git
  whitespace passed; normal LF/CRLF conversion notices are not test failures.

Windows/PostgreSQL/device/model evidence: Python3.12.10/Ruff0.16.10,
JDK21.0.12, nativePG18.6 loopback55421/dedicated ada_phase2_test, owned API37
Medium_Phone_API_37.0 emulator5584. No physical S24FE, normal app install, signed
HTTPS/handover, accessibility or audio test. New native backup/downgrade/erasure
tests ran only disposable schema/database fixtures. Current `.env` untouched.
Research remains disabled/manifest unset; Phase24 egress worker/policy preserved.

Remaining issues: separate authorized installation0017/app18; physical Android16,
TalkBack/large font, signed HTTPS/network handover, longer performance/soak,
independent premise/relevance/naturalness review with actual owner feedback;
inherited voice and G-41 limits. Final audit/cleanup record follows.
Next eligible checkpoint: select later work explicitly; Phase26–31 remain planned.

Phase25 final closeout: final emulator6.809s/3.107s passed after last input guard;
normal debug/instrumentation APKs rebuilt (dev.ada.assistant.debug/version18/
0.25.0-curiosity), no installation. Unit XML254tests/0errors/0failures/0skips.
Comparison against615pre-phase files:56changed/new, no deletions.39reviewed
protected files unchanged, including released migrations0001–0016, old prompts,
dependency locks/wrappers, later-phase plans and Phase24 broker/research source.
Audit helper initially named Capabilities instead of CapabilitiesOutput; corrected
the helper's schema key, then exact comparison passed117old paths/155old non-cap
schemas plus only two additive capability properties.15UTF-8 docs/263local links
and69PowerShell blocks checked. Configured credentials/contact scan across changed
repository files and ignored Phase25 artifacts had zero matches. Final Ruff/
whitespace/contract freshness passed; no changes to `.env` or dependency versions.

Owned testPG55421 inventory: no fixture schemas, public0relations and no restore/
recovery fixture databases (only postgres/ada_phase2_test). Cleanup version probe
first had a harmless executable-path typo/no action; corrected path, reverified
resolved workspace datadir and127.0.0.1:55421 options, then stopped only ownedPG.
Final55421/18423 listeners absent. Validation APKs/reverse absent before owned
emulator5584 stop; ADB inventory empty afterwards. No normal app/physical-device
installation or live migration/backup/erase/restore. Docker/unrelated services,
native Ollama/private API/proxy and application DB untouched. Bounded local exit
complete; all recorded physical/host/quality/soak/voice/G-41 gates remain open.

Phase25 last crash-edge review: added a simulated process-stop case after a
conflicting ordinary Request commits but before rejection bookkeeping. Failure-
first1failed/1PG-not-configured skip/40deselected1.31s: GET returned a terminal
rejection without reopening the question. Changed only derived receipt read state
to reconcile_required; explicit exact replay durably rejects/reopens, without
adopting unrelated text or regenerating. Fresh full curiosity/storage target
**49passed/1expected SQLite quota-lock skip74.05s**, including all twelve cases
added after full957-case collection. Restarted only ownedPG55421 for this run;
schema/database inventory and verified stop repeated below. Android254units/
emulator and public native sample remain their actual prior invocations: no
client/schema/prompt/inference behavior changed by this edge-state fix.

Final re-inventory again showed only public0relations/no fixture schemas and
postgres/ada_phase2_test/no restore databases. Verified owned datadir/options and
stopped nativePG55421;55421/18423 listeners absent. Final protected-file/contract/
configured-secret/UTF-8/link audit and Ruff200files/whitespace passed again. No
later phase, normal app install, live data operation or deployment.

### 2026-10-17 — private proxy launcher — HEAD844d560 + working tree

Scope: fix only the reported PowerShell/Python quoting failure. Read root rules,
README/architecture, current schema/test state and launcher/proxy configuration.
Windows PowerShell5.1 `-CheckOnly` reproduced the unterminated Python string before
the fix. Changed the existing reader invocation to stdin (`python -`) so embedded
quotes survive legacy argument passing; dotenv remains parsed without evaluation.
Both Windows PowerShell5.1 and PowerShell7.6.6 CheckOnly passed with actual pinned
Caddy/config/built-admin path. Nonblocking Caddy formatting warning unchanged.
Pytest `tests/test_schema_contract.py`:3passed0.98s, existing TestClient warning;
Ruff lint/format200files and Git whitespace passed. No persistent new tests needed
for the small invocation fix; actual Windows reproducer validated directly.
Full pytest/nativePG/Android/web suites skipped: no backend/schema/client change.
No proxy launch, deployment, credential/config edit or database operation.

### 2026-10-18 — Android UI redesign — HEAD844d560 + working tree

Scope: only plans/ADA-Android-UI-Redesign.md. Read root/Android/plans rules,
README/architecture/current state/standards/workflow/status, requested full plan,
actual source/SDK/dependencies/navigation/voice/insets/OpenAPI/test state first.
633-file snapshot includes the prior uncommitted proxy fix and requested plan;
preserved those changes. Audit/design/screen plan/file map communicated before
broad rollout and recorded in docs/ANDROID-UI-REDESIGN.md. No subagents/deployment.

Changed behavior/files: Theme/Appearance, AmbientComponents, MainActivity frame,
ChatApp/VoicePanel and feature Screen headings/lifecycle collection. App19/
0.25.1-ambient, default dark violet for fresh installs, saved legacy palette/mode
keys retained. Shared typography/shape/spacing/glass/background, real state-derived
presence, quiet chat, keyboard anchoring and compact/expanded navigation. No
placeholder routes, fake production data, autonomous activity or inferred audio
amplitude. Existing controllers/ViewModels, HTTP/data/audio, auth, exact journals,
sources/approvals, APIs, migrations and dependency pins unchanged. Added focused
unit/rendered/native-HTTP tests and guarded separate-package verification runner;
existing runner's optional artifact callback leaves default behavior unchanged.

Data/API/prompt changes: none. No migration, credential/settings file edit, model
download/inference or application database operation. Phase26+ remains planned.

Checks actually run and results:

- Baseline Android254units/lint/debug/androidTest build passed14s; backend client/
  schema contracts6passed/2PG-not-set skips14.00s. Final nativePG contract rerun
 8passed32.76s; existing Starlette/httpx TestClient deprecation remains.
- New palette test initially1failed/256passed (257total), Ambient light contrast
 2.960885; corrected readable light/dark role pairings. Theme stage258units/
  lint/debug passed1m22s. Chat rollout258units/lint/debug/androidTest passed48s.
  Final all-build run258units/lint/debug/androidTest/unsigned release passed1m31s
  before last action-row placement; fresh closeout build below, not a new count
  attributed to this earlier invocation.
- First representative HTTP test timed out22.821s because new password account
  had no style. Diagnostic retry23.191s showed profile=false; collector also tried
  decoding a nonexistent image, fixed explicit existence/strict base64 handling.
  Added actual UI style creation; next24.785s showed profile=true but creation tap
  missed during IME animation. Accessibility creation run14.821s/4.671s passed.
  Wait for actual IME target/current insets, then restore touch creation. Fresh
  keyboard/creation stages13.223s/3.088s passed; later portrait17.8s/7.191s passed
  with multiline emoji input. Latest source portrait durations below.
- Visual QA caught black default ink through transparent Scaffold containers;
  fixed both explicit content colors and added a rendered TextLayoutResult contrast
  assertion. This was a real composition defect not detected by palette arithmetic.
  Root public images reviewed without weakening MainActivity FLAG_SECURE.
- First curiosity regression prepare7.669s passed, restored UI failed to locate
  open-curiosity after header virtualization. Kept capability actions pinned for
  normal heights, scrollable for short windows. Fresh actual force-stop stages
 7.795s/4.595s passed; original receipt/one user event preserved. Password renewal/
  force-stop restore/revoke7.487s/3.568s passed. Tests use native HTTP/PG/Keystore,
  an explicit FakeProvider and only a separate dev.ada.validation.redesign APK.
- MainActivity theme/control regression10.291s passed with animator scale0:
  all four palettes, stored mode/palette after recreate, status/navigation icon
  light/dark flags and FLAG_SECURE. System animator restored to prior unset value.
- Artificial landscape size override2400x1080/font1.3/three-button navigation left
  no app viewport under IME, Send not displayed (11.101s failed). Reset artificial
  size and used actual OS rotation;2400x1080/three-button/font1.3 flow passed
 13.399s, including Send after compact composer scrolling. App-surface captures
  exclude the system IME window. Expanded2560x1800/density320/font1.6 passed11.632s;
  first start overlapped build completion, so repeated after confirmed completed
  build:9.894s passed with focused-input/settled-IME assertions.
- Final selected instrumented coverage totals nine stages across six invocations,
  not a full connected suite. Earlier repeated visual passes remain separate
  provenance. No actual recognition/playback/native-model quality claim is made.
  Ruff lint/format201files and Git whitespace passed; final audits below.

Windows/device/database evidence: existing JDK21.0.12/SDK37 AVD5584, compile/target36
and min26 unchanged. Owned nativePG18.6 loopback55421/dedicated ada_phase2_test,
ephemeral UUID fixture schemas only. No physical device was connected. Public-only
test-host images retained under ignored .pytest_cache/ui-redesign/screens. Normal
app never installed/reset, release remains unsigned. Proxy fix source preserved.

Skipped/remaining: full backend and browser suites (no affected server/web code),
full connected Android suite, physical S24FE/Android16, TalkBack, physical IME/
keyboard/foldable live-resize, graphics/battery/long-scroll performance, inherited
voice/focus/G-41 reliability. These are separate target gates. Final artifact,
protected-file/secret/link checks and cleanup follow. Next work needs selection.

UI closeout: fresh normal all-unit/lint/debug/androidTest/unsigned-release build
passed1m19s. XML258tests/0failures/0errors/0skips; normal debug application ID and
version19/0.25.1-ambient verified, unsigned release exists. Latest portrait
10.570s/3.418s passed after action placement; total nine final selected stages
remain across separate runs. Screens visually reviewed for final portrait/light,
chat/source/typing and expanded1.6font settings. Captures are app surface only.

Final633-file snapshot comparison:29changed/new, no deletions;391protected files
unchanged (all backend/contracts, client data/audio/controllers/ViewModels,
migrations, locks/wrappers, later phase plans and the existing proxy fix).
OpenAPI byte-identical126paths/168schemas. Ruff lint/format201files, pip check,
normal whitespace,8UTF-8 docs/133local links and15PowerShell blocks passed.
Configured credential/contact scan of changed files and ignored non-image
validation artifacts:zero matches. No dependency or `.env` change.

Owned emulator package/reverse cleanup verified before restoring original
1080x2400/density420/font1.0/gesture/free rotation/unset animator settings and
stopping5584. Owned nativePG inventory:public0relations, no fixture schemas,
only postgres/ada_phase2_test/no restore DBs. Resolved workspace data/options
127.0.0.1:55421 verified, then stopped;55421/18423 listeners absent. Application
DB, normal Android package, private API/proxy, Docker and Ollama untouched. No
deployment or later phase. Physical/accessibility/performance/voice/G-41 limits
remain as recorded; source/local implementation complete.


### 2026-10-18 — compact Android chat — HEAD844d560 plus working tree

Scope: user's supplied UI issues and compact reference hierarchy; follow-up to
ADA-Android-UI-Redesign, preserving the existing proxy fix/first redesign.
Changed behavior/files: ChatApp compact home/header/menus/composer, in-thread
pending with persistent Stop, options/context dialogs; VoicePanel modal review;
ChatIcons vector48dp actions; relevant instrumentation and public fixture
collector/idle timeout; redesign guide. Current app19/0.25.1-ambient unchanged.
Data/API/prompt changes: none. Source trust, exact request/voice lineage, auth,
capabilities, journal formats and released migrations remain unchanged. File
shortcut opens separate scoped text/Markdown import, not chat attachments.

Checks actually run: initial Gradle units/lint/debug1m33s; core units/lint/debug/
androidTest36s; validation APK builds passed. Baseline contract/schema pytest6pass/
2PG skips15.35s; PG18.6 rerun8pass24.73s (existing TestClient deprecation).
Portrait21.866s+4.880s, then22.324s+4.153s real HTTP/PG/Keystore tests passed:
collapse/capabilities, modal options roundtrip/no pending or events, voice modal,
imports and same conversation,48dp row/thread-space, focus/IME/multiline/emoji,
Send and same-request sources. Curiosity actual force-stop9.956s+6.145s passed.
Streaming16.503s, voice review/lineage/playback12.170s and denial/background/draft
recovery6.885s passed with actual HTTP/SQLite and synthetic audio drivers.
Expanded2560x1800/density320/font1.6 rail and typing15.842s passed. Additional
landscape/window and final build/artifact results follow in closeout.

Failures/corrections: unsupported-menu expectation12.300s corrected to actual
capabilities. Import return28.225s then32.861s exposed Unreachable after idle;
kept test-only helper sockets90s, with production networking unchanged. SQLite
stream25.413s failed Busy->Missing; idle consolidation polls acquire the shared
single slot even without queued jobs. Forced disposable overlap produced503
capacity_busy then404 unreserved key (2.99s); ordinary fresh stream also passed
5.58s. Worker disabled via ignored Stream/Voice child env, then all three tests
passed. Episode fixture behavior unchanged. Fixed temporary UTF-8 rewrite
artifacts before final builds; added explicit UTF-8 writes. First landscape
screenshot clipping prompted a short-window internally scrolling editor and
stronger control geometry checks. One later labelled-landscape run was actually
portrait; do not count it as landscape. Collector now checks dimensions.

Ruff initial collector-format failure corrected; lint/format282files, pip check,
whitespace passed. Windows JDK21.0.12.101/Gradle8.13, API37 owned emulator, separate
dev.ada.validation.redesign.debug only. Synthetic screenshot host never disables
MainActivity FLAG_SECURE. User-supplied private screenshots were not copied into
fixtures/logs/docs. Pre-task hashes protect backend/contracts/ownership/audio/
controllers/journals/migrations/locks and unrelated proxy edits.

Skipped/remaining: full backend/web/connected suites, physical S24FE, manual
TalkBack/IME variants, foldable live resize, graphics/battery/long-scroll and
inherited voice/focus/G-41 gates. No native model inference required. No live
application database write/migration, normal app install, deployment or later
phase. Current verification and cleanup closeout follow below.


Compact closeout: normal Gradle all258units (0failures/errors/skips), lint/debug/
androidTest/unsigned-release passed53s; lint0errors/23existing warnings. Normal
APK metadata dev.ada.assistant.debug/19/0.25.1-ambient verified. Password stages
8.921s/4.018s and MainActivity foundation15.570s passed. Final real rotated
landscape24.455s passed full48dp focused controls, Send and sources; dimensions
2400x1080, font1.3, three-button. One earlier24.415s labelled landscape captured
portrait;25.512s was real landscape;25.514s stage passed but collector rejected
portrait dimensions. Final emulator fixed-to-user rotation made orientation
reproducible. Existing Compose rotated layer capture misleadingly cropped the
composer; new public-only UiAutomation whole-window image confirms full composer
above actual OS keyboard. No MainActivity screenshot flag change. Earlier records
remain app-surface-only. Portrait normal multiline22.324s/4.153s passed.

Audit:638baseline/21changed-new/no deletions,391protected unchanged; OpenAPI still
126paths/168schemas byte-identical. FourUTF-8 docs/36local links, zero configured
credential/contact matches in changed/ignored non-image artifacts. Other updated
feature suites compiled but not separately run. Full-suite/physical/performance
limits above remain open. Normal emulator package observed preexisting with last
update13:26:28 (before this refinement), left untouched; separate validation
packages removed by helpers. Final Ruff/pip/whitespace and owned resource cleanup
follow below.


Final cleanup/checks: Ruff lint/format282files, pip check, whitespace and protected/
credential/link audit passed after closeout edits. No fixture schemas/public
relations remained on owned PG55421; stopped it after workspace/loopback checks.
Separate validation packages/reverses absent. Emulator restored1080x2400/density420/
font1.0/gesture navigation/free rotation/default rotation policy/unset animator
scale, then stopped. Test ports55421/18423/18424/18425 absent. Preexisting normal
emulator apps were left untouched. Private services and application DB unchanged.


## 2026-10-18 — Android design-gap verification and hardening (app20)

Requested scope: verify `docs/ANDROID-DESIGN-GAPS.md` and fix genuine Android
presentation gaps. Baseline HEAD `b2a383e`; the user report was the only initial
untracked file. Read root/Android rules, README/architecture/current state and
planning workflow/status; inspected current UI, released OpenAPI and test state
before changes. Original report is preserved byte-for-byte beneath an inserted
banner and appended [verified disposition matrix](../docs/ANDROID-DESIGN-GAPS.md#8-verified-follow-up-2026-10-18).
The user requested automated checks only; no manual TalkBack/audio result is claimed.

Implemented app20/0.25.2-ui: shared readable live feedback and labelled loading,
merged selected/checked choices, explicit48dp button layout, destructive-action
review with safe initial keyboard focus, available-height chat dialogs, grouped
settings, readable status/preference/job/date copy and technical details. Added
Follow system appearance/Reduce ambient motion without changing old explicit
choices, dual swatches, adaptive/monochrome icons and mode-aware launch resources.
Navigation uses the shared icon family/600dp rail; compact Docs label avoids
large-font fragmentation while retaining Documents semantics. Streaming preserves
an older reading position and offers Latest message. Back hides the keyboard
before leaving chat. Literal fenced-code spans/explicit safe inline links retain
text/source fidelity. Server removal/rotation/erasure and voice-draft discard
require review; active recording discard remains immediate. Token Copy is explicit
and marks the clipboard sensitive; tests did not overwrite the user's clipboard.

Report corrections: Curiosity already renders controller errors through notice
and has no fault field; Tools really omitted its fault. Native LazyColumn already
supplies collection semantics, and native dialogs provide modal containment.
Material expands touch regions, but phone tests measured40dp of button layout;
shared buttons now reserve48dp. Decorative glass edges are distinct from the
functional composer boundary, which now uses the opaque outline. Distinct
provenance cards/captions, system font scaling, explicit Refresh, durable notices
and immediate destination changes remain intentional. No generic card framework,
blanket dp lint ban, Snackbar requirement or automatic appearance migration.

Checks actually run (each invocation retains its own evidence, not cumulative totals):

- Baseline Gradle units/lint/debug passed20s,258units. Baseline contract/schema
  pytest6passed/2PG-unconfigured skips12.26s; dedicated nativePG18.6 rerun8passed
  21.98s. Final focused nativePG/installer guards:12passed21.52s. An initial final
  command used nonexistent test filenames, so no tests ran; corrected invocation
  uses test_android_validation_guards.py/test_client_contract.py/test_schema_contract.py.
  Existing Starlette/httpx deprecation remains.
- S24FE SM-S721U1/Android16/API36, physical1080x2340/density450/gesture navigation:
  separate dev.ada.validation.designgaps.debug only; actual local authenticated
  HTTP/password/Keystore/disposable PostgreSQL, explicit fake provider/research/
  audio drivers and public synthetic data. MainActivity secure window retained.
- Native semantics/loading/48dp/Cancel Enter/explicit safe-link activation4.934s
  passed. Earlier1.802s detected native40dp layout;2.304s detected Cancel focus
  requested before the dialog window was focused. Both fixed and retested.
- Primary-screen Ambient dark20.140s/light20.480s and portrait dialogs9.716s
  passed. At system font1.6, dark27.159s/light26.074s, dialogs11.646s and keyboard
  Back/multiline-emoji draft9.915s passed. Visual review found Documents wrapping
  into fragments; compact label corrected. Final large-font dark21.421s passed
  with exact frozen M1 source card. One0.907s repeat correctly rejected a reset
  font configuration before testing UI; reapplying1.6 produced that final pass.
- Actual physical landscape2340x1080/font1.3: primary screens/source/safe
  confirmations21.324s, bounded details/options9.950s and keyboard Back/draft8.107s
  passed. Initial0.815s invocation rejected portrait configuration. The isolated
  test activity now explicitly requests landscape and checks actual dimensions;
  no claimed landscape pass depends only on a shell rotation command.
- Reviewed HTTP feature regressions on the phone passed: entities/merge/undo
  9.517s; exact document upload4.900s; proposal source/edit/accept/reject8.119s;
  streaming/Stop/detach/exact retry plus older-reading position13.002s; security
  device rotation/revocation/reviewed erasure7.289s (disposable owner only).
- Synthetic voice review/approval/lineage/independent playback7.606s and
  denial/background/encrypted recovery3.093s passed. Added draft-discard review
  3.738s proves Cancel preserves encrypted draft and Confirm clears it without
  chat submission. These exercise UI/controller invariants, not real ASR/TTS.
- Expression4.949s, approved/denied calculator5.760s, reviewed learning6.822s,
  Curiosity actual process-stop recovery5.186s+3.134s and synthetic research
  approval/source/recovery6.089s+1.852s passed. Expression's first11.225s failure
  used the emulator-only origin; test now accepts explicit fixture origin while
  preserving its old fallback. Learning's old raw-label expectation failed;
  corrected to human-readable labels, preserving API-value assertions.
- Real MainActivity secure-window/all palettes/saved mode/system bars8.555s and
  opt-in system appearance/reduced-motion/adaptive-icon persistence4.976s passed.
- Intermediate builds exposed a missing local draft flag, test opt-in and role
  imports; corrected, subsequent builds passed. Latest validation units/lint/
  debug/androidTest passed1m21s;5new unit invariants bring the suite to263.
  Final normal artifact, expanded emulator and cleanup results follow below.
- Ruff initially requested formatting of4changed Python files; applied and
  subsequent lint/format285files passed. Interim protected-file audit:640baseline,
  388protected byte-identical, no deletions; original report reconstruction hash
  matches. Final audit/checks follow below.

Safety/limits: backend/OpenAPI, ownership, client data/audio/controllers/ViewModels,
journals, migrations, lockfiles/wrapper and later phase plans remain unchanged.
Manifest changes only the icon resource; MainActivity changes launch presentation
while retaining secure-window/audio/lifecycle wiring. No normal app install,
application DB write/migration, private-service activation, external research or
native model inference. Manual spoken TalkBack/focus restoration, hardware
keyboard/switch traversal, alternate IMEs, physical tablet/foldable live resize,
graphics/battery/long-scroll and inherited voice/focus/G-41 release gates remain
pending. Full backend/web/connected suites were not run. Physical settings were
restored to font1.0/lock0/default rotation policy/accelerometer0/userRotation0;
animator scale remains unset. Separate phone packages/reverse absent; normal
app19/0.25.1-ambient last update03:57:24 remains unchanged.


Android design-gap closeout: expanded API37 emulator2560x1800/density320/font1.6
passed native feedback/selection/safe-link/Cancel keyboard semantics9.534s,
Ambient dark32.088s/light32.806s primary-screen/source walkthroughs, dialog
bounds16.425s and keyboard Back/draft14.112s. Representative physical and emulator public app-layer
images were reviewed; dimensions read directly from PNG headers. An auxiliary
Pillow-based dimension probe could not run (dependency absent); no dependency was
added. Windows console lint-message inspection needed JSON escaping for a Unicode
message. Neither auxiliary failure was counted as a passed check.

Final normal Gradle `testDebugUnitTest lintDebug assembleDebug
assembleDebugAndroidTest assembleRelease` passed1m3s, then26s after removing an
unused legacy icon and moving the adaptive default to unqualified mipmap-anydpi
(minSdk26 already guarantees adaptive-icon support). The first lint had25warnings;
a cached empty-folder warning remained after resource cleanup. Explicit final
`lintDebug --rerun-tasks` passed38s,0errors/23existing dependency/debug-localization
warnings. Final XML verifies263units/0failures/0errors/0skips. Normal debug APK
contents/metadata are dev.ada.assistant.debug/app20/0.25.2-ui; normal instrumentation
and unsigned release artifacts also verified. No normal phone installation.

Final audit against640pre-task files:64changed/new and one intentional deletion
(the obsolete drawable icon),388protected files byte-identical. OpenAPI remains
126paths/168schemas byte-identical. Manifest differs only by icon reference;
backend/controllers/audio/data/journals/migrations/locks/later phase plans and
preexisting proxy work are preserved. Seven UTF-8 docs/118local links checked;
configured-credential/operator-contact scan found zero matches in changed and
new ignored non-image artifacts. Original static report reconstruction matches
its initial hash. Final Ruff lint/format285files, pip check and whitespace checks
passed; no dependency upgrades or new production permissions.

Cleanup observed: zero disposable fixture schemas/public relations on owned
PG55421 before guarded workspace/loopback stop. Owned emulator reset1080x2400/
density420/font1.0/free rotation/default policy, then stopped. Fixture listen
ports55421/18423/18424/18425 absent; validation packages/reverses absent. S24FE
original font/rotation/animator settings and normal app version/update timestamp
verified unchanged. No application database, private service, normal app or
later phase was deployed. Manual and full-suite limits stated above remain open.


### 2026-10-19 — Phase 26 checkpoints A–F — b2a383e + working tree

Scope: implement only always-on operations/recovery after required instructions,
source/OpenAPI/migration inspection and baseline. Preserve prior uncommitted
Android design work. The user separately authorized a four-hour isolated soak;
production installation/deployment remains outside this task.

Changed behavior/files: host_security/config/runtime/health/supervisor/proxy/
backup/ops modules add protected installation state, current-SID DPAPI and
independent encrypted key recovery, one API admission owner, owned child Job
Objects, finite recovery and truthful metadata. Windows ACL/task/power scripts
provide reviewable logon/daily tasks and explicit reversible AC controls.
start.ps1 uses the same ownership gate. Consolidation checks discretionary
eligibility before private reads/claims and takes no slot for an empty poll.
operations.py adds bounded PG preflight/snapshot queries and honest snapshot time.
The disposable HTTP harness and native failure tests exercise actual children,
identity/key access, proxy, admission, crash/replay, backup and protected restore.
See docs/ALWAYS-ON-OPERATIONS.md for reproducible setup/recovery and limits.
The guide includes explicit scenario arithmetic for the256MiB per-snapshot cap
and accumulated full backups; these are labeled assumptions, alongside current
retained-job/context/extraction/proposal quotas, not private-data forecasts.

Data/API/prompt changes: none; head0017/60 tables, OpenAPI126 paths/168 schemas.
Existing snapshots, IDs, owners, source trust, restore credential quarantine,
retention, migrations, lockfiles and archive inventory remain unchanged.
No new general scheduler, dreaming worker, client behavior or provider daemon.
Three legacy tests were corrected for .env-independent defaults and existing
physical-runner wording; no runtime configuration was changed.

Checks actually run/results (full evidence table in the matching STATUS entry):

- Baseline: without PG23 passed/19 skipped (25.18s); first PG run41 passed/one
  setup error (212.98s) after default-listener startup failed; corrected explicit
  loopback55421 PG18.6 baseline42 passed (84.12s).
- Before implementation8 failed/2 skipped (2.29s), then8 passed/2 skipped (2.73s).
  Native checkpoint11 passed/3 failed (7.98s) exposed inherited PS7 module lookup
  in PS5 ACL helper; fixed explicit native imports, then14 passed (13.87s) and
  15 passed (19.22s). Expanded PG/Windows matrix20 passed (57.10s).
  Final focused core/affected/legacy tests40 passed (48.23s).
- First full pytest955 passed/5 failed/27 skipped (1552.07s): two import-version
  mismatches from source edits during the run, two default-payload tests affected
  by the user's changed model/budgets, one stale quality/runner guard. Corrections
  verified in focused checks; froze225 source/script/config hashes before the
  final complete run. Final full suite:966 passed/27 skipped/one existing warning
  in1469.00s (24:28). All225 frozen source/script/config hashes remain unchanged.
- Existing Starlette/httpx warning retained. Ruff Python lint/format passed.
  An initial accidental PS-file lint selection produced syntax noise; corrected
  without changing files. Final lint/format/audit result recorded below.
- Native power Snapshot and ApplyAcAwake -WhatIf passed after fixing numeric-range
  parsing; AC standby/hibernate/lid originals all zero. No applied policy.
- Real same-identity demand-start Task Scheduler DPAPI access passed; temporary
  validation tasks removed. No production startup/backup tasks installed.

Full-suite skips:19 SQLite variants of native PG-locking cases (PG counterparts
executed), two opt-in Ollama admin metadata probes and six opt-in native agent/
tool probes. Their switches were unset; the Phase26 native harness remains
separate evidence. Interim closeout: Ruff lint/format298files, pip check and
whitespace passed; four PS scripts parsed with zero errors in PS5.1.26100.9711
and7.6.6. Protected audit651baseline/637unchanged/30phase changes,225frozen hashes
unchanged,141links resolved, zero configured credential/contact matches across
103source/evidence files. Final record/cleanup audit still required.

Windows/PostgreSQL/model evidence: native PostgreSQL18.6, dedicated
ada_phase2_test at127.0.0.1:55421 plus disposable fixture/restore databases.
The configured application DB was unavailable during read-only inspection and
was not started/modified. Actual Ollama metadata and public inference succeeded.
Initial fake30.22s/30health/zero unavailable, three replies mean/max0.031s,
three200/five503; backup202248B/0.546s, restore1.188s. Initial native18.62s/
11health/zero unavailable, first18.172s, warmmean3.7815s/max3.813s, one200/
seven503; backup201744B/0.812s, restore1.734s. Preserve these earlier results.

Latest short fake60.64s/60health/zero unavailable, six replies mean0.070s/
max0.109s, two200/six503; backup202849B/0.532s, protected-key CLI restore2.969s.
Pinned owned proxy, Task Scheduler identity, duplicate refusal, API child-crash/
exact completed replay, credential quarantine and cooperative stop passed.

Latest native18.75s/11health/zero unavailable used the unchanged configured
qwen3.8-27b-uncensored/context16384/output1024. First reply17.718s from no
resident model; two warm replies mean3.859s/max3.953s, one200/seven503.
Backup201811B/0.640s; protected-key CLI isolated restore3.328s. Afterward one
configured model resident. Duplicate/recovery/replay/quarantine/stop passed.
Last host sample ACtrue/battery100%, RAM available26.2%, NVIDIA13968/16376MiB,
GPU7%/53C, about989GBfree. Short fake RAM41.6%, GPU405MiB/21%/50C. Host samples
are not peaks/ADA-only consumption; CPU thermal unknown.

Four-hour gate failed/open: explicit-fake run08:20:46.054–11:35:46.788UTC
(01:20–04:35Phoenix),11700.734s wall time including startup/cleanup, about3h15.
ConnectError ended it before14400seconds; original timed-loop counts were not
retained and end-of-run backup/restore was not reached. Do not claim uptime or
four-hour success from218 partial monitor observations (217ready, one stopped
with retained prior health). Owned children stopped/fixture DBs dropped; all225
original frozen hashes verified unchanged after failure.

Checks skipped/blocked and reason: real installed reboot/logon/Docker startup,
sleep/resume/lid, applied AC rollback, pre-logon identity/GPU, hardware power/disk
failure, selected off-device copies and actual lost-profile capsule recovery,
large representative backup/restore/RPO/RTO and sustained native thermal/latency.
A24-hour trial needs separate authorization/installation. Client builds/device
tests not rerun: Phase26 changes no client/contracts. Synthetic failure tests do
not replace physical/installed validation.

Remaining issues: a new continuous four-hour window, final protected source/
secret/link audit and owned fixture cleanup; preserve target gates above.
Next eligible checkpoint: close Phase26 evidence, then await explicit selection.
No Phase27–31 implementation, production key/task enrollment, migration or deployment.

During-soak failure audit: the cached foreground reproduction held an occupied
loopback listener, used a disposable LOCALAPPDATA and an unreachable test DB.
It returned1, created the runtime directory and reached the database ownership
gate instead of refusing the occupied port. This confirms a foreground safety
gap; the supervisor already has the preflight. Added/tested the independent
start.ps1 guard after the failed frozen run; configured DB untouched.

Post-soak failure hardening: a controlled real metadata-reader rehearsal reproduced
PermissionError in the supervisor, five unavailable health checks and a final
graceful-stop assertion failure. That diagnostic run reported19.91s through
recovery/shutdown; it is not a completed continuous soak. The first long run did
not retain its supervisor exception/counters, so its exact cause remains unknown.
Windows receipt sharing is confirmed separately and now retries within3s using
unique temporary files. Persistent contention fails boundedly without replacing
the prior receipt. Harness failures now keep safe stage/timing/counters/child
exit/supervisor error types; timed-loop duration survives later failures and only
brief backup-lease contention is retried. No private exception strings/logs added.

Before correction:5failed/3passed in39.92s (one reader/four occupied-port cases).
After correction:28host cases passed in61.91s; three atomic cases passed in3.46s,
including persistent-reader bound. Ruff lint/format300files passed. Newly frozen
227source/script files back the final full suite:975passed/27skipped/one existing
warning,1414.93s (23:34), exit0. All1002collected; same27skip cases confirmed.
Corrected real reader-contention
rehearsal passed60.47s/60health/zero unavailable, six public replies mean0.047s/
max0.063s, two200/six503; Task Scheduler key access, pinned proxy, duplicate,
owned crash/replay, backup202842B/0.547s, CLI isolated restore2.953s, credential
quarantine and clean stop passed. Supervisor error list empty; backup busy retries0.
Additional four-hour laptop-awake availability was requested; do not start the
dependent rerun until supplied. No answer was received before closeout, and no
second long test started. No failed/short result closes that gate.

Cleanup observed: only expected ada_phase2_test/postgres DBs, zero fixture schemas/
public relations, zero ADA26/validation tasks, zero remaining fixture listeners.
After checking resolved workspace datadir, postmaster identity and loopback55421
PID, stopped only the owned native PostgreSQL18 server. Captured AC values and
scheme matched originals; no applied power policy. Production/private DB/API/
Ollama/Tailscale/phone settings untouched. Final Ruff lint/format300files, pip,
native PS5/7 syntax and whitespace checks passed. Final audit651baseline/
637protected unchanged/32phase changes/227current frozen hashes unchanged,
141local Markdown links resolved, zero configured credential/contact matches in
149source/evidence files. OpenAPI126paths/168schemas and released migration/
dependency/client/prior-UI hashes preserved. Source implementation stops at26;
at that preceding closeout the continuous four-hour gate remained failed/open
pending a new awake window. The separately authorized result follows.

### 2026-10-19 — Phase26 authorized four-hour rerun — b2a383e + same frozen source

User confirmed the additional laptop-awake window. Scope: rerun only the fixed
isolated Windows/PG/HTTP/proxy/key/recovery harness, not production deployment.
Preflight227source hashes unchanged; no implementation/dependency/contract edits.
Owned test PG18.6 restarted on explicit loopback55421/free port, expected base/
postgres DBs only and zero fixture schemas/public relations. New14400s fake-provider
run began about15:03:39UTC/08:03:39Phoenix with --with-proxy --task-scheduler
--reader-contention. Evidence run-dbbe30e84a/soak-four-hour-rerun.log is separate
from the preserved failed run. Completion: continuous timed soak **14,400.39 s**,
process exit 0; full harness 15:03:39.282–19:04:23.459 UTC
(08:03:39–12:04:23 Phoenix), 14,444.177 s including setup/recovery/cleanup.
14,278 health samples/zero unavailable; 1,428 public fake replies mean 0.0375 s,
max 0.188 s, first 0.047 s. Eight-request capacity check: two 200/six 503.
Same-user task/DPAPI access, pinned owned proxy, duplicate refusal, deliberate
owned-child crash/exact completed replay and injected receipt-reader contention
passed. Exactly two child starts; exit codes [1, 0], no supervisor errors.
Encrypted verified backup 682,629 B/0.984 s, zero busy retries; protected-key CLI
isolated restore 9.985 s, credentials quarantined. Graceful stop passed; API/proxy
PID fields null. This closes the four-hour **development** gate using an explicit
fake provider, not four-hour native inference or installed production uptime.

Independent 285 metadata observations: 284 ready/one final stopped, max two child
starts, zero sampled pressure, min observed RAM available 35.0%, max GPU 43 C.
Last host sample AC true/battery 100%, RAM 47.2%, GPU 0/16,376 MiB / 0% / 39 C,
disk free 988,799,766,528 B; CPU temperature unknown. Host samples are not peaks
or isolated ADA resource use; harness counts establish the timed result.

Independent cleanup: only expected base/postgres DBs, zero fixture schemas/public
relations, zero ADA26/validation tasks, no listeners on fixture API/proxy ports
59904/59905. Checked workspace datadir, postmaster identity and loopback 55421 PID
before stopping only owned PG18.6; no remaining test PG listener. New read-only
power snapshot matches original scheme/AC sleep/hibernate/lid values; no policy
Apply/Restore. Unrelated email.txt appeared during the run and was left untouched;
cache-only audit accounts for its preserved hash separately. Initial scope audit
reported that new unrelated path; no implementation change or scope expansion.

Ruff lint/format 300 files, pip check and whitespace passed after completion.
The earlier full 975 passed/27 skipped result is retained for unchanged frozen
source; no redundant full run or client/device test. Final audit: 651 baseline /
637 protected unchanged / 32 phase changed-new / 227 frozen hashes unchanged;
141 local links, zero configured credential/contact matches in 167 checked
source/evidence files, one unrelated file preserved separately. OpenAPI remains
126 paths/168 schemas; prior UI, migrations, dependencies and client hashes match.
Installed logon/reboot/sleep, applied power
rollback, service/GPU access, sustained native thermal/latency, representative
RPO/RTO, selected off-device and lost-profile recovery, physical failure and
separately authorized 24-hour verification remain open. No deployment, private
application DB change, installed task or later phase was performed.


### 2026-10-19 — Phase27 checkpoints in progress — b2a383e + working tree

Scope: only durable scheduling/reminders, after required document/source/OpenAPI/
migration inspection and a fresh185passed/3skipped nativePG/SQLite baseline314.06s.
Preserve670 initial files, prior Android/Phase26 work, unrelated email.txt and all
released migrations. No deployment/live DB/system task/power changes authorized.

Changed behavior: new schedule contracts/time/models/service/router,0018 private
inventory and audit constraint, owner/session/device/epoch/source fences, previewed
finite timezone plans, durable leases/cancellation/receipts, latest-only catch-up,
quiet hours and owned inbox/explicit conversation opening. Existing Phase25 question
creation/opening now have shared short-transaction helpers; source/question cleanup
also scrubs/detaches dependent scheduling inbox rows. Global dispatcher is default
stopped; owner consent is off. Background push remains unavailable, with foreground
in-app polling selected. OS backup task remains its sole existing owner. No dreaming,
model inference worker, external messages or arbitrary executable payload added.
Recovery-v4 includes five new private tables and restore quarantine; old formats
remain. Android journal15 preserves v1–v14 and reserves exact operations before
POST; restore performs GET only. Client and admin view validation remains pending.

Actual checks: red calendar10failed/0.17s ->10passed/0.10s; missing HTTP probe1failed/
1skip/1.30s; initial new checks22passed/17.43s. Expanded native/SQLite matrix
44passed/3failed/1skip/55.26s exposed audit constraint and FTS-count fixture issues;
corrected47passed/1skip/56.09s. New stale actor/pruned-question tests4failed/5.84s
before correction,4passed/5.62s after. Native recovery and client checks are running;
no final success claimed yet. PostgreSQL is only owned native18.6 on55421, dedicated
ada_phase2_test plus disposable schemas/databases. No application data used.

Auxiliary issues: initial autogeneration aborted on spurious native FTS index diffs;
existing exclusions corrected it before migration output. A Windows locale web-edit
read failed; explicit UTF-8 follow-up passed. Synthetic fixture credentials echoed
by verbose assertion expansion were redacted in ignored failure logs; later runs
use --tb=short. No real configured secret/private content was copied. Remaining:
full backend/PG/migration/recovery/contract regressions, Android and web checks,
actual HTTP client inbox flow, scope/secret/link audit, documentation and fixture
cleanup. Physical push/doze and installed-host gates remain unverified/off.

### 2026-10-19 — Phase27 client verification and additional fences — b2a383e + working tree

Further genuine findings were added as failing tests before correction. Native
recovery initially4passed/1failed23.95s and a correction attempt1passed/1failed
12.54s exposed an old-format test seeding current API data after prematurely
downgrading. Seed at current head, assert its original200, then downgrade only at
the archive boundary. Expanded checks65passed/3skipped112.14s include old v2/v3,
new v4, native process/lease recovery and Windows protected-key backup/restore.
Consistently changed source text+hash after claim:2failed/2passed5.88s before
exact preview/source-snapshot fencing;4passed5.81s after. Backward-clock edit then
snooze:2failed3.08s before separate plan-generation handling;2passed2.95s after.
Additional payload/read/paging checks:5failed/1skip10.06s before correction,
5passed/1skip8.20s after. Background consent/origin/epoch/expiry metadata now fences
payload loading; inbox GET avoids scope-write locks; retained history is paged.
The skip is the SQLite copy of a native MVCC concurrency test, not missing PG.

Android's initial new full build reported263 units/10 failures, BUILD FAILED
1m49s, due to written-format fixture expectations still14 after journal15.
Preserve legacy-version fixtures while updating current-write expectations.
Targeted48 units then caught one real consent-off/cooldown issue; corrected off
bypasses cooldown while retaining an encrypted reserved operation. Subsequent
normal272-unit/lint/build checks passed32s. New real HTTP flow first timed out
25.658s at preview because equivalent ISO expiry strings compared textually.
Its new unit probe failed once (7 tests/1 failure,7s); compare instants while
retaining the exact pending body, and use whole-millisecond default/snooze values.
Seven corrected units and build passed4s; real emulator flow then passed12.788s
and3.001s across actual force-stop. Final client adds saved-preview recovery in its
original scope, stale-page fences and bounded inbox/occurrence paging. Final normal
Gradle test/lint/debug/test-APK/unsigned-release run passed1m: **275 units, zero
failures/errors/skips**, lint0errors/23 existing warnings. A validation-build attempt
used a nonexistent JAVA_HOME and failed before Gradle; rerunning with the actual
environment passed4s. Final separate emulator HTTP stages passed **12.857s and
3.001s**, with no fabricated user event and exactly recovered acknowledgement.
Validation APKs/reverse/schema were removed; normal APK outputs rebuilt4s.
Checked the owned emulator-5584 AVD identity before stopping only that emulator.
No physical device or normal application installation was used.

Web clean npm install270 locked packages/zero audit vulnerabilities passed earlier.
Contracts generation/check, typecheck, lint,71 units (7.76s) and production build
passed. First real Chromium run6passed/1failed32.2s caught lost keyboard Refresh
focus in the shared monitor query. Restore the originating button after fetch only
when focus has not moved elsewhere; retain native disabled/cooldown behavior.
Corrected **7 Chromium tests passed27.7s** against real disposable PG/HTTP, including
the aggregate-only scheduling page and existing account/auth/failure flows.

Ruff check/format313files, pip check and whitespace passed (Git CRLF conversion
notices only). Live source OpenAPI equals export:138paths/181schemas. All126old
paths/168old schemas compare unchanged after removing only two additive capability
fields and monitor.scheduling from the existing audit enum/query. Released
migrations, later-phase files, lock versions and unrelated email.txt hashes remain
unchanged. Early audit resolved271local Markdown links and found zero configured
credential/contact or literal bearer matches in118 changed/evidence files.
Added the detailed scheduling usage/upgrade/recovery guide and current overview/
roadmap/contract notes. Full backend regression is running on343 frozen files;
no source mutation during that run. Three additional cache-only date-range probes
failed0.41s with genuine overflow at the calendar's lower/upper representable
boundary. Correction and affected rerun will follow the full run to preserve its
source provenance. Final cleanup, exact skips/counts and remaining gates follow.

### 2026-10-21 — Phase27 verification reconciliation before Phase28

This closes the pending record from the preceding2026-10-19 implementation run;
it does not redate its tests as new executions. Frozen full regression passed
**1042/30 skipped/one existing Starlette warning in1600.15s**, all1072 cases accounted
for. Exact skip mapping preserves all27 prior skips and adds three SQLite copies:
native multi-claimer, abrupt process/lease recovery and MVCC inbox/read concurrency.
Total:22 SQLite lock/process copies (native variants executed) and eight opt-in
real-Ollama health/agent probes left off; no new inference path needed those probes.

After that full run, three pure calendar range probes failed0.41s and six real
HTTP/SQLite/PG cases failed11.52s with representable-date overflow. Normalize it
to the existing422 validation result, without reserving an operation. The host
wiring fixture initially tried adding middleware to a started app (two fixture
failures3.15s); a fresh unstarted app reproduced the actual provider/quiet gate
problem (two failures4.26s). Non-inference inbox/catalogue dispatch now retains
fresh database/resource gates without requiring model readiness/inference quiet;
consolidation's existing gates are unchanged. Five source/test files differ from
the frozen full run. **Final complete scheduling plus host-operation regressions:
107 passed/3 expected SQLite skips/one existing warning,171.76s**, exit0. All343
final-run source hashes remained unchanged. No second full run is attributed to
these small post-run corrections; every affected scheduling/host path was retested.

Android final275 units, lint0errors/23 existing warnings, debug/test/unsigned-release
builds and separate emulator HTTP12.857s +3.001s force-stop stages passed. Normal
APK outputs restored; validation package/reverse/schema removed and owned emulator
stopped after checking its AVD identity. No physical or normal-app installation.
Web contracts/type/lint/71 units/production build/seven real Chromium cases passed;
new Refresh focus failure/correction and prior failures remain above. Final Ruff
check/format313files, pip check and source/export OpenAPI equality passed. Contracts
138paths/181schemas retain126old paths/168schemas apart from two additive capability
fields and monitor.scheduling in the audit enum/query. Released migrations and
client dependency versions remain; existing tzdata2026.5 is now pinned on every OS.

Last observed cleanup after the final tests: only expected ada_phase2_test/postgres
DBs, zero fixture schemas/public relations, zero validation tasks/listeners on
18423/18763/5173; ADB inventory empty. The owned loopback55421 PostgreSQL cluster
had not yet been stopped when the next phase was requested. Its identity/state
must be checked afresh before reuse or stop; no production cluster may be adopted.
Early scope/link/secret audit is retained above; Phase28 must take a fresh baseline.

Remaining target verification: S24FE/API36 manual accessibility/layout/timezone/
offline use; selected installed-host0018 upgrade with matching PG-major tools,
logon/reboot/sleep/OS-clock behavior, representative RPO/RTO/off-device recovery,
sustained native inference and separately authorized24-hour operation. Push/doze/
provider-registration/lock-screen checks are not run because that channel remains
unavailable. No live DB change, system-task/power change, normal app deployment or
later-phase implementation was performed. Phase28 is now explicitly selected by
the user; its baseline/implementation is a separate run.


### 2026-10-21 — Phase28 implementation and intermediate verification — working tree after b2a383e

Scope: only phase-28-idle-reflection-and-dream-review.md. Read root/scoped rules,
requested baseline/roadmap, plans README and actual OpenAPI/source/tests first.
Preserved existing uncommitted Phase26/27 and Android design work. Reconciled the
preceding Phase27 checks using their original Oct19 provenance, not a new run.

Prerequisites: existing Phase13 consolidation, Phase18 erasure/versioned recovery,
Phase23 evaluation, Phase25 catalogue questions, Phase26 host observer/single-worker
admission and Phase27 durable origin consent/leases are present. Installed-host,
physical and sustained-native-inference gates remain separate. Initial source
snapshot contains689 file hashes; OpenAPI138 paths/181 schemas and head0018 were
the Phase28 boundary. Restarted only the previously owned disposable native PG18.6
cluster on127.0.0.1:55421; application DB/services/tasks/power/Tailscale were untouched.

Changed behavior: existing dispatcher/consolidation idle hooks, strict separate
owner input/job/time/resource policy, metadata-before-payload/source availability
and publication fences, stable source-set IDs/leases/quotas/reserved off receipt,
rule-only reports/question drafts, explicit review and Phase13 generated-summary
Keep adapter, default-disabled cancellable digest-bound local provider class,
Android22 encrypted journal16 review/recovery, aggregate-only audited admin view.
New migration0019 has five tables; owner-content inventory57, total70. Versioned
backup-v5 restores paused/quarantined and invalidates provider attestation; v1–v4
remain supported. Old prompts, completed replay and released migrations stay.

Checks actually run so far (final runs recorded separately):

- Existing relevant baseline180 passed/4 failed/4 expected SQLite skips in264.08s.
  Four failures were a Phase27 fixture date mismatch (Oct20 calendar vs Oct21
  note creation); fixed only that test clock, then4 passed/44 deselected in6.35s.
- New policy12 failed before module, then12 passed. HTTP tests8 failed before
  routes; combined20 passed. First failure matrix2 failed/15 passed/1 skip found
  missing consolidation-worker switch. After fixing that gate/activity tracking,
  affected consolidation/streaming/reflection104 passed/2 skips in161.63s.
- Added transaction/input/publication barriers:6 failures showed in-transaction
  sensor reads and expired imports poisoning selection/publication;2 further
  failures showed late private JSON reads after off. Moved sampling outside DB/
  model admission, reused fresh host observer data, added pre-payload metadata
  and current availability barriers. Combined51 passed/1 skip in69.71s.
- First review tests2 failed/4 passed due absent admin route; added the existing
  grant/audit projection route. Question opening and generated-summary Keep already
  passed on both DBs and created no factual claims.
- Provider/storage first20 passed/2 failed in22.87s (test regex mismatch only);
  corrected expected refusal wording. Native/SQLite migration, erasure, encrypted
  reflection/schedule restore, released-v4 compatibility and host backup26 passed
  in60.93s. New set-order test failed2 cases; normalized unordered policy choices
  in the job key. Evaluation/review/failure selection57 passed/1 skip in114.18s.
- Native public loopback metadata probe found available qwen3.8:27b. The first
  probe selection found no configured matching tag; the explicitly selected
  available public model then returned reflection_cancelled at1219ms,719ms after
  a500ms request. No private inputs, model launch/unload or production setting
  changes. This measures client return only; server GPU cancellation/usefulness
  are unproven, so summary generation remains disabled.
- Android first build failed on a shadowed completion-lambda variable; corrected.
  Unit/lint/debug build then succeeded. A separate validation build's first command
  was rejected by its ID guard due PowerShell unquoted property parsing; quoted
  property build passed. First real HTTP stage timed out because the test submitted
  while navigation refresh was busy; added synchronization, not a transport bypass.
  Final two emulator-only stages passed6.500s/2.692s: real owner HTTP report Keep,
  actual force-stop, Keystore pending-off receipt recovery and no duplicate POST.
  The connected physical phone and normal app were untouched.
- Web npm ci, regenerated contracts/check, type/lint,72 units and build passed.
  First Chromium run7 passed/1 failed: adding navigation exposed a200% zoom overflow.
  Added wrapping; final browser rerun is pending. Initial Ruff diagnostics were
  fixed; final whole-tree check will be recorded with final evidence.

Skips/remaining: full Python/native suite and one-minute isolated interference
exercise running; final browser/Android/check audits pending. No physical/TalkBack,
installed overnight/private-data usefulness/native GPU/cancellation quality or
later-phase/deployment work. Model summary class remains off. Do not treat these
intermediate counts as a completed final source validation.


### 2026-10-21 — Phase28 frozen broad suite and final source review — working tree after b2a383e

The source-fixed broad run passed **1161 tests /32 expected skips** in2169.59s,
with the pre-existing Starlette/httpx deprecation warning. It includes the new
bounded native host exercise and the earlier default-off report/question/review,
source/consent/lease/resource, migration/replay/erasure and backup cases. New final
review tests added after collection are not attributed to this broad run.

The one-minute isolated native PostgreSQL/fake-provider exercise took61.97s:
30 foreground replies, one reflection report, one verified encrypted backup,
one retained run and zero factual claims. Baseline median156ms vs foreground
p95=63ms (observed delta−93ms) mixes cold/warm measurements; it is not evidence
that reflection improves latency. Resource inputs were explicit synthetic safe
values. A separate hardware snapshot showed AC on,47°C GPU and only2.3% available
memory during validation, which is below the10% eligibility minimum. After owned
emulator cleanup, a read-only sample showed20.6% available memory and the pure
resource gate accepted it with other conditions simulated. GPU time remains
unknown; no real private content or background native summary was used.

Final review reproduced10 failures on SQLite/PostgreSQL: cross-scope/dismissed
question duplication, changed catalogue text being substituted on explicit Open,
deletion preview accepting a running publisher, and foreground arrival during
selection not stopping dispatch. A separate real loopback trickling-metadata
probe failed its cancellation bound (1 failed/10 deselected in3.02s). These are
new tests after the fixed-source broad collection. Corrected by retaining an
owner-unique question-template field in unreleased0019, metadata-based owner-wide
dedup with publication backstop, exact reviewed-question comparison/rollback,
reflection publisher quiescence, a post-selection foreground gate and checking
cancellation/deadline while reading provider metadata. Released0001–0018 remain
byte-identical. The first final guard/provider/native-schema selection passed
33 tests in40.30s. A broader final affected/native/recovery run is pending; its
results will be recorded separately rather than relabeling the earlier full run.

Android final source has283 passing units, zero lint errors/23 existing warnings,
debug and separate validation APK builds. After review-layout refinements, real
HTTP/Keystore/force-stop stages passed5.793s/3.772s; these precede the final server
guards and internal dedup field. The separate emulator was stopped and the normal
app/connected physical phone were untouched. Final server/client integration will
be checked after the affected run. Web72 units/type/lint/contracts/build passed;
first Chromium7/1 exposed the new navigation's200% zoom overflow, wrapping fixed
it and all8 Chromium cases passed26.1s. Final CSS build is being verified.

Compatibility audit: old schema names retained; only additive reflection capability
and audit action/filter enum extensions change existing contract shapes. No
configured-secret matches found in changed/new files. Prior689-file snapshot has
no missing file; migrations0001–0018, later phase files and email.txt are unchanged.
No live DB/service/task/power/Tailscale change or deployment. Final cleanup and
source/link/secret audit will follow the pending final checks.


### 2026-10-21 — Phase28 final affected/native/client verification and cleanup — working tree after b2a383e

The final affected run passed **282 tests /4 expected SQLite skips in599.06s**:
all then-current reflection files plus test_security, test_recovery,
test_consolidation, test_curiosity, test_schedules, test_streaming,
test_host_foreground and test_host_backup. This follows the post-broad-run
question-template/schema, explicit-question, deletion/dispatch and provider
metadata guards; includes native populated upgrade/check/replay, erasure,
lease/process-crash fencing and actual encrypted restore. The updated recovery
case contains both a question artifact (template metadata preserved) and a running
report (quarantined). Separate final completed-turn opt-in/trust and request-state
publication checks passed4 tests on SQLite/PostgreSQL in6.89s. No further server
behavior changed after these checks. Earlier1161/32 broad and33 guard selections
remain distinct overlapping evidence, not a rebranded final full run.

Latest isolated host exercise:60.09s,29 in-process ASGI foreground requests through
FastAPI TestClient/native PG, one report, one encrypted backup verified, one retained run,
zero factual claims. Explicit fake provider/synthetic safe resource readings;
baseline median47ms, foreground p95=78ms, delta+31ms within500ms. Hardware snapshot
separately showed51°C GPU/23.7% available memory on AC. GPU time is unknown.
The earlier61.97s/30 exercise and its cold/warm−93ms delta are preserved above;
no speedup or sustained native-GPU claim is made.

Android final283 units/0 failures or skips, lint0 errors/23 prior warnings;
debug/validation builds passed. Final server real HTTP/Keystore/force-stop stages
passed5.943s/2.969s, including report Keep, encrypted exact pending-off receipt
recovery and server-side count of3 reflection POSTs across restart. This uses only
dev.ada.validation.phase28.debug on owned emulator5584. Normal app/physical phone
untouched. Web final contracts check/type/build passed after the CSS correction;
72 units and8 Chromium cases26.1s remain the appropriate unaffected logic/keyboard/
zoom evidence. Dependency versions/locks/wrappers were preserved. Whole-tree
Ruff/format and pip check passed; one old Python deprecation remains.

Evaluation: per backend, owner accepts1/1 public marker report;3 negative pairs
produce no conflict flag,1 overlapping endorsed pair gives only a possible-change
flag. Same-source, cross-scope and discarded drafts do not repeat; changed
catalogue Open rolls back without a question/user turn; automatic completed-user/
model selection retains trust and model TODOs never become owner findings/claims.
These are small synthetic criteria, not a representative personal-quality study.

Remaining target checks: physical TalkBack/large-font/resize, installed overnight
host behavior and representative data; native-summary usefulness, verified GPU
stop/foreground interference and sustained native operation. Summary generation
remains disabled with no production attestation workflow. Old host/device gates
remain open and no later phase is started.

Cleanup verified PostgreSQL18.6 data directory, postmaster PID32088, listener55421
and executable identity; only ada_phase2_test remained and fixture schema count
was0. Stopped that owned cluster. Validation packages/reverse mapping were removed,
owned emulator23244/5584 stopped; no normal app, production task/power/Tailscale or
application DB/service changes. Scope/contract/link/secret audit follows below.
Next eligible work: user review/optional future operator setup and the explicit
target gates; this task stops at Phase28 with no deployment.


Final audit (2026-10-21):80 changed/new files against the Phase28-start snapshot;
no prior file missing, no changes to migrations0001–0018/later phase plans or
email.txt. No configured-secret matches in changed/new files. Existing OpenAPI
paths/schemas are identical after removing only the additive reflection capability
and audit-action enum/filter extension; no old schema removed (145 paths/193
schemas). Ten changed guide/index/architecture documents passed UTF-8/local-link
checks with zero missing targets. Final Ruff: all checks passed/333 files formatted;
pip: no broken requirements. Validation/API/web/PG/emulator listeners are absent.
Only owned validation processes were stopped; physical phone and normal app were
not operated. The one-minute exercises use in-process ASGI TestClient, native PG
and fake chat; they are not supervised TCP availability or installed-host trials.

### 2026-10-21 — Phase29 A–C study/interface — b2a383e plus preserved working tree

Scope: only phase-29-natural-local-speech.md; required/root/plans/Android rules,
source/OpenAPI/migration/test baseline inspected first. Fresh snapshot715 files;
no connected ADB device.17/17-A source exists, with unresolved physical audible
focus and native permission gates. The selected phase permits architecture/license/
interface and host/emulator closure while runtime selection/activation remains open.

Changed behavior/files: new NATURAL-LOCAL-SPEECH guide compares pinned sherpa1.13.8,
Zipformer20M, whisper.cpp1.9.5/tiny.en and conditional Kokoro model/runtime/voice/
phonemizer licenses, compatibility, storage and metadata digests. No binaries or
models obtained. Kotlin LocalSpeechManifest provides externally pinned versioned
metadata and bounded exact byte verification only, with no approved catalogue,
installer, native loader or activation permission. Host failure tests cover paths
including Windows ADS/reserved/case collisions, traversal, executable extensions,
corruption/partial/trailing bytes, overflow, unknown schema/fields and unsupported
device/language metadata. UI adds expandable engine/model status and public voice
preview, uses existing rate choices and explicitly explains unsupported style.
Playback rechecks installed offline voices, avoids implicit different-language
selection and fences stale utterance errors. Read reply requires a selected voice.
Controller invariants cover no HTTP/mic/write on preview, late completion, recording,
navigation/background/owner changes and explicit language choice. Existing transcript
review/encrypted recovery and independent generation cancellation remain unchanged.

Data/API/prompt changes: none. Android app23/0.29.0-speech-study; journal16 unchanged.
All production Python/admin code, contracts/OpenAPI, migrations0001–0019 and old
prompts/replay preserved. No new private storage, erasure/backup inventory, runtime
dependency or lock change. No live DB/service/app setup or deployment.

Checks actually run/results:

- SQLite voice/client/schema baseline34passed/30skipped55.20s. Native PostgreSQL18.6
  same selection64passed134.72s; validator guards4passed0.08s. Existing Starlette/
  httpx warning retained. No production database used or migrated.
- Pinned Android baseline unit/lint/debug passed27s; new failure tests first red at
  missing contract/preview compilation. Focused unit checks passed29s. Full units
  **292/0failures/0errors/0skips**, lint0errors/23oldwarnings, debug/unsigned-release
  passed; final platform-source run65s before the selected-voice enable guard.
  Final guard rebuild/verification results follow below. Existing deprecated TTS
  callback compiler warning retained. No dependency upgrade or suppression.
- Explicit separate validation APK: first UI status assertion failed because the
  test omitted substring=true. Corrected preview passed6.694s; next review stage
  failed at Record because the generic admin fixture intentionally advertised no
  streaming voice. Added ADA_WEB_TEST_VOICE_FIXTURE only in the disposable helper,
  reusing AndroidChatProvider, with an explicit capability assertion in the test.
  Production runtime/authority unchanged. Corrected real HTTP/Keystore emulator
  checks passed8.307/13.740/9.074s (synthetic audio), with actual force-stop between
  independent checks and APK/reverse/schema cleanup. These are not native audio
  quality measurements or a new staged journal process-death pass.
- Full-tree Ruff passed;248files reported formatted. One new import-order issue
  was corrected. A multi-file documentation patch initially failed a context match
  atomically; corrected without losing existing edits. Snapshot audit confirmed
  OpenAPI byte identity and protected source/migration/contract/later-plan bytes;
  local Markdown links passed. Final scope/secret/cleanup audit follows below.

Checks skipped/remaining: no full unrelated backend/web rerun; no server/web runtime
changed. No new runtime/model download/inference/install/removal; those controls
are specified and unavailable. Final distributable licenses/transitive notices,
Kokoro conversion/voice/eSpeak/data rights, target ABI/API/native alignment and
per-device thresholds await evidence. S24FE en-US accuracy/name/date/endpoint/first
audio/naturalness/app+service RAM/storage/CPU/unplugged battery/thermal comparison,
17-A audible focus and native revocation/settings/call/route/Stop/lifecycle cases,
memory pressure/removal/late native output, manual TalkBack and older APIs remain
pending. Model metadata or desktop speed cannot satisfy these. No installer means
no staged audio/model temp cleanup is claimed tested. Current platform adapter
retains no app audio file/PCM buffer; OS internals are not attested by ADA.
Next eligible checkpoint: Phase29 D only after physical baseline, frozen thresholds,
approved exact bundle/runtime and explicit activation choice; alternatively record
the measured decision to retain platform speech. No Phase30/31 work or deployment.

Phase29 final-source closeout (machine evidence2026-10-22UTC; local dateOct21):
after the explicit selected-voice Read reply guard, full Android292 units, lint
0errors/23existingwarnings, normal debug and unsigned release rebuilt successfully
in29s. Separate validation APKs rebuilt; all three actual HTTP/Keystore emulator
checks reran and passed **7.372/12.571/6.390s**, with synthetic capture/playback.
Earlier failed and successful attempts above retain their own provenance. Normal
debug/test APK outputs were restored afterward without installation.

Final boundary audit: **20 changed/new files**, no original file missing. Production
backend/admin source, contracts/OpenAPI, migrations0001–0019, dependency locks/
wrappers, later phase plans and the pre-existing private file remain byte-identical
to the Phase29-start snapshot. OpenAPI remains145paths/193schemas. Local Markdown
links and diff whitespace checks passed (Git's existing LF/CRLF notices retained).
Configured-secret scan reported0matches without printing values. Whole-tree Ruff
lint/format passed,248files reported formatted. No new migration or server upgrade.

Cleanup: validation APKs and reverse mapping removed. Verified0fixture schemas
and only base ada_phase2_test besides normal PostgreSQL system databases. Matched
the owned loopback55421 listener, postmaster executable and resolved in-workspace
data directory before stopping that disposable PostgreSQL18 cluster. Verified
the owned5584 emulator's AVD identity before stopping it. No physical device,
normal app, production database/service/proxy, Ollama, task/power/Tailscale setup
or later-phase work was operated or deployed. The only remaining work for Phase29
is the explicit license/native/physical measurement and activation gate described
above; platform speech remains the usable path.


### 2026-10-22 — Phase30 A–D — schema0020 / Android24 / ada-work-v1

Scope: only requested projects/personal follow-through. Owner selected balanced
personal commitments and development projects. Read root/scoped instructions,
README/architecture/current state/standards/workflow/status/roadmap/phase30 and
actual source/OpenAPI/test state first. Starting snapshot:719 existing files,
head0019/70tables/57owner-content/backup-v5,145paths/193schemas,Android23/journal16.
Preceding phases26–29 had substantial uncommitted changes; no reset/clean/commit.
No delegation or later-phase implementation.

Changed behavior/files: new work models/contracts/service/router/migration0020;
owner locks, immutable revisions and exact reserved receipts, preview/source/time
validation and explicit project creation. Requested completed-chat Save starts a
blank reviewed draft with original generated provenance. Selected personal/project
briefs are deterministic projections with source reauthorization, immutable
calendar/status snapshots and owner/scope/revision/epoch/overdue cache bindings.
Optional25 questions and27 reminders retain consent and work binding; edits pause
linked automation. Existing generic schedule paths cannot bypass the binding or
revive completed work. New owner-content inventory, recovery-v6/older-format
support, erasure and downgrade preflight retain released history. Android typed
HTTP/controller/Compose destination, menus and Settings use encrypted journal17,
old-version reads and GET-only restart recovery. No private admin page/model/tool
write or new worker was added. Docs/PROJECTS-AND-FOLLOW-THROUGH.md includes usage,
recovery, endpoint map and future installation commands. Other docs/status/phase
checkpoints updated, with earlier evidence retained.

Data/API/prompt changes:0020 adds work_items/work_revisions/work_receipts/work_briefs
(74tables/61owner-content). Backup-v6, readablev1–v5, restored authority quarantine.
157paths/206schemas; strict comparison preserved145prior paths and193prior schemas
except additive CapabilitiesOutput.work_protocol. Old chat prompts, snapshots,
completed replay and factual trust remain unchanged. Android24/0.30.0-work;
no dependency/wrapper/lock upgrade or normal installation.

Checks actually run and results (logs under ignored .pytest_cache/phase30):

- backend-baseline.log:45passed/1SQLite lockskip85.17s; Android baselineunit/lint/
  debug10s. New work red baseline8fail/10skip before implementation. First work
  selection17/1(26.66s), work+question+schedules41/1(79.03s), initial native storage
  7pass20.36s, source-corrected23/1(46.18s), work-complete38/1(85.07s).
- backend-full.log: **1206passed/33skips**,2457.14s, native fixtures enabled. Imported
  before the final guards; its provenance is retained. backend-final-affected.log:
  **210/5**,471.53s before latest calendar/storage guards. A command with obsolete
  test_client.py/test_schema.py names collected nothing; corrected actual filenames.
  backend-closed-source.log: **221passed/5skips**,510.00s. Last Windows-safe due
  conversion was made after its import; work-closed-source.log then passed
  **49/1**,113.62s. work-linked-recovery.log: **1passed4.67s**, after extending the
  nativev6 test to linked question/reminder quarantine and three preserved revisions.
  All use --assert=plain to avoid token-bearing rewritten assertions. Existing
  Starlette/httpx deprecation retained. The five affected skips are SQLite-only
  owner-row-lock/MVCC/abrupt-process cases; PostgreSQL versions ran. Full33skip
  count is reported without inventing unexpanded individual reasons.
- Android encrypted work tests first caught journal version16 on write; corrected17.
  Source/preview HTTP run found a nonexistent event source-version column; corrected
  actual SourceVersion→Source→Event relation. Collapsed LazyColumn locators were
  expanded/scrolled explicitly. Work+brief+force-stop then passed9.353/4.625s;
  later UI project creation stage and recovery passed **10.429/4.405s**. Restart GETs
  did not increase server work POST counts; explicit exact retry increased byone.
  APKs/reverse/schema cleaned by the safe runner. Final receipt-guard rerun follows.
- Android intermediate allunit/lint/debug/unsignedrelease77s preceded the final
  timezone DTO/receipt guards. Final **300units/0failures/0errors/0skips**, lint
  **0errors/23oldwarnings**, debug/unsignedrelease **53s** (android-final-verified.log).
  New receipt-definition test had two failed attempts: scope was absent after
  controller reset, so valid recovery was deliberately withheld. Fixture refresh
  corrected; equivalent expiry instants and wrong definitions/revisions are tested.
  Old CapabilitiesDto positional construction required adding the field at theend.
  Legacy journal fixture version expectations and menu indentation were corrected.
  One unencoded Python read briefly rewrote a test's Unicode as mojibake; reversed
  that transformation and used explicitUTF-8 thereafter. Original Unicode test
  assertions passed. No dependency suppression or failed check claimed successful.
- Admin baseline npmci/contractgenerate/check/type/lint/72units/build/8browsercases
  passed35.8s; final regenerated DTO/check/type/lint/72units (total32.11s)/build
  passed. Browser startup without ADA_TEST_DATABASE_URL timed out60s; corrected
  fixture environment rerun8Chromiumcases **27.0s**. Existing Starlette and terminal
  color notices retained. Final runtime admin source stayed unchanged.
- Whole-tree Ruff lint/format passed **348files**. OpenAPI strictold/new audit passed
  (145oldpaths/193oldschemas, one additive capability). Final boundary, links,
  configured-secret and owned-process cleanup evidence follows below.

Windows/PostgreSQL/device/model evidence: native18.6 disposable cluster55421,
owned schemas/databases only. Populated0019→0020 upgrade/check preserves old reply;
concurrent CAS has one winner; exact duplicate receipts do not duplicate work;
v6 encrypted linked-work restore and released0019v5 restore/upgrade passed.
Separate headless API37 emulator5584/Medium_Phone_API_37.0; synthetic fake provider,
real HTTP/Keystore/force-stop. No physical phone was operated. Brief path makes no
network inference and has no authority to invoke one.

Checks skipped/remaining: physical layout/TalkBack/older Android APIs, human useful
workflow/acceptance ratings and sustained personal/development outcome measurement,
installed-host reboot/dispatch/soak and native model checks. Existing Phase29
speech/license/device gates stay open. No full backend rerun after final guards;
the broad result plus fresh affected/Phase30 selections are distinguished above.
Scope picker first100, work200/revisions2000/receipts5000/brief100 perowner, local
pending4/24000UTF8bytesperoperation are deliberate bounds, not silent pruning.
No live migration, deletion/reset, normal app install, provider operation, task/
power/Tailscale modification, deployment or external action. No Phase31 changes.
Next eligible checkpoint: real-owner acceptance/physical accessibility and a
separately requested installation; later phases need separate instructions.


Phase30 final-source closeout (2026-10-22 America/Phoenix): after the receipt
revision/definition/normalized-expiry guards, separate validation APK build passed
23s and both actual HTTP/Keystore emulator stages reran successfully:
**9.389s /3.863s**. Project creation, chat Save, brief creation, real force-stop,
GET-only lost/unsent recovery and one explicit original retry passed. Earlier
failed and successful attempts retain their provenance. Normal debug/test APK
outputs were restored afterward (build passed, no installation). Final Android
300-unit/lint/debug/unsigned-release result above covers this production source.

Final audit: **57 changed/new files** relative to the719-file starting
inventory. Released migrations0001–0019, dependency locks/wrappers, Phase31 plans,
and existing auth/password/chat/curiosity/reflection/admin runtime files checked
against the baseline retained their bytes. The pre-existing email.txt was absent
at closeout; this work did not read, delete or restore it. The already-deleted
legacy icon remains outside the Phase30 change set. No unrelated deletion or
reset was used. Strict OpenAPI compatibility and local Markdown links passed;
configured-secret scan found **0matches** without printing values. Whole-tree
Ruff lint/format passed (348files); diff whitespace check passed with existing
Git LF/CRLF notices. No private chat/source quote/credential was added to plans.

Cleanup verified no Phase30 validation APK/reverse mapping,0fixture schemas and
only the base ada_phase2_test besides PostgreSQL system databases. Verified the
owned55421 listener/postmaster executable and resolved workspace data directory
before stopping that isolated18.6 cluster. Verified emulator5584's
Medium_Phone_API_37.0 identity before stopping it. Only owned test infrastructure
was stopped; no physical device, installed database/service/proxy, Ollama,
Task Scheduler, power policy or Tailscale setup was operated. Final checks found no listeners on owned test ports55421/18423/19822/5584/5585
and no ADB devices remaining. Normal APK output restoration passed22s.
No deployment/Phase31 work.


### 2026-10-22 — selected19A offline-draft study and31 text PDFs — source0021

Scope: user selected19A offline draft replies and31 text PDFs; after SmolLM2
failed, explicitly approved Qwen3-0.6B evaluation on the connected S24 FE. No19B
integration, later phase, production migration/reset or deployment. The existing
736-file starting inventory and Phase30 OpenAPI were retained under ignored
validation cache; unrelated edits were preserved. Root/Android/admin rules,
requested architecture/state/workflow/roadmap, source/OpenAPI/migrations/tests
were inspected before implementation.

Changed behavior: a real secret-free Docker parser, immutable original/derived
PDF hashes, parser/image identity, page/code-point maps, atomic publish, fail-closed
retrieval, exact binary Android review and page source cards. Text/Markdown routes
and old prompts/replay remain unchanged. OCR stays disabled; scans/blank or active,
encrypted/malformed input is unsupported, with a visible fixed failed state. No
filesystem crawl, URL/Office/archive ingestion or visual PDF renderer.

Selected19A adds owner/device P-256 enrollment/revocation, exact signed proposal
receipts and monotonic sequences, source/epoch/hash checks, encrypted recovery
and a dormant isolated-UID CPU JNI adapter. Generated drafts cannot create chat
turns, factual claims, tools or server replies. Both models failed quality, so
EDGE_QUALITY_APPROVED=false and edge_inference=false. Normal APKs omit JNI and
weights; PDF and draft sync are separately off by default. Protocol support is
not a model-quality claim. Guides: docs/PDF-INGESTION.md and ON-DEVICE-DRAFTS.md.

Data/API: new immutable migration0021 (released0001–0020 retained), nullable upload
extraction and two edge tables.76 installed/75 metadata tables;63 owner-content.
Backup-v7 includes all projections/drafts, reads v1–v6, and revokes device signing
registrations on restore. Owner erasure covers the new inventory. Export164paths/
216schemas; all157 earlier paths remain. Android25/0.31.0-documents-drafts,
journal18 reads1–17. No private admin reader, prompt upgrade or dependency/wrapper
upgrade; pypdf is a separate exact hash-locked container dependency.

Checks actually run before closeout (Windows, native PostgreSQL18.6 disposable
loopback55421; actual local Docker Engine29.8.2):

- Relevant baseline50passed/46skips81.75s without native env; relevant native
  baseline93passed/3SQLite-onlyskips303.18s. New PDF/edge red collection initially
  failed before their modules existed. Initial Android300-unit/lint/debug baseline
  passed before later PDF preview, edge and recovery additions.
- Actual PDF publication flow19passed71.79s; real boundary/egress/secret-env,
  crash/hang/stdout-flood/compressed-expansion selection5passed24.31s. The probe
  verified UID65534,256MiB memory/address-space,1CPU,16processes, no application
  environment and failed outbound connection. Fresh reviewed migration/backup/
  work/edge/PDF selection32passed133.82s. Later signature/source/sequence/erasure/
  PDF selection28passed/1SQLite-onlynative-race skip125.86s. Recovery and exported
  contract selection8passed40.74s, including populated0020 upgrade/replay and
  actual encrypted v7 original/map/draft restore with revoked registration.
- Admin regenerated contract/check/type/lint,72units27.98s and build passed;
  npmci completed270packages/0reportedvulnerabilities with existing encoding
  deprecation. Actual PostgreSQL/Chromium8cases passed27.6s. No runtime admin UI
  was added. Existing Starlette/httpx deprecation remains.
- New encrypted draft journal tests and Android unit/lint/debug passed2m19s;
  first native validation build collided with a concurrent Gradle R.jar lock.
  Sequential retry passed25s. The optional library builder compiled all77targets,
  verified AArch64/16KiB ELF loads, and produced source/library hash metadata.
  This is a build check, not packaged runtime acceptance.
- A separate API37 x86_64 emulator with real HTTP/Keystore/public PDF passed
  binary review/upload, page-linked source display and actual force-stop exact
  GET-only recovery/explicit identical upload retry:4.449s/4.461s. First attempt
  used an exact-text assertion against a longer correct preview; corrected to
  substring. No automatic upload, claim or private content was created.

Physical/model evidence: SM-S721U1, Android16/API36, arm64-v8a, SoC s5e9945,
4KiB pages,7397724KiB RAM, about2.18GiB initially available and12GB storage free.
Only public synthetic CPU CLI prompts, fresh processes and USB charging were used.
SmolLM2 Q8 (386404992bytes) ran roughly1–2s/~417MiB RSS but invented context,
leaked instructions or misdirected replies. An initial log-disable trial suppressed
output and is not quality evidence. Corrected public runs established the failure.
User-approved official Qwen Q8_0 (639446688bytes, full SHA verified) measured
2.515–3.515s/720.41–720.84MiB peak RSS,39.9→40.3C battery sensor. Fresh held-out
v2 after explicit first-person instructions:2.907–3.485s,3/4 met all constraints;
one missed the requested deadline question. The strict all-cases gate failed.
No larger model was selected or downloaded. Model licenses/support were checked
against official cards; pinned llama.cpp is MIT, model cards Apache-2.0, pypdf
BSD-3-Clause. Source lock and license/build details are in the study guide.

Retained failures/corrections: an intermediate storage/retrieval selection had
6failures/103pass/3skips from newly registered inventory and stale table counts;
fresh processes/counts corrected closure. Initial migration autogeneration included
unrelated native GIN index drops; these were removed from unreleased0021 only.
The first frozen-migration run3fail/14pass/15errors was followed by the reviewed
32-pass run above. Gradle MessageDigest shadowing and Long/Int PSS typing were
corrected. The broad backend run began before final receipt/model/principal guards
and before contract regeneration; early contract failures are not final evidence.
It also exposed the existing extraction benchmark racing unrelated background
transactions; its standalone corpus now disables those workers without weakening
the no-transaction provider assertion. Fresh SQLite/PostgreSQL corpus2passed12.90s
after an intervening1pass/1fail run. Fresh final affected checks follow below.

Remaining gates: the phone disconnected before the isolated-service APK/native
FD/UID/network-permission/cancellation/signed recovery probe could start. Its
physical runner failed the device-identity read and installed nothing. A reconnect
request is pending; CLI trials do not prove JNI/service behavior. No human draft
acceptance, sustained thermal/low-memory study, unplugged battery, physical PDF
layout/TalkBack, older Android/16KiB target, representative personal-document
acceptance, OCR need/quality, distributable-model approval or deployment was run.
PSS return checking is not an Android OS RSS cap. A future candidate needs fresh
quality and packaged-runtime evidence before activation. Full final-source suite
status, final affected checks, audits and owned infrastructure cleanup follow in
the closeout entry; no unfinished run is claimed as a pass.

### 2026-10-22 — Phase31 resumption and retained19A evidence —04c5962 plus closeout

Scope: user reconnected the S24 FE and asked to finish Phase31 before future
planning. The earlier instruction to continue without the phone had superseded
the old reconnect question. No new model,19B integration, later phase or deployment.

Changed behavior/files: added a direct PDF completed-answer/new-extraction replay
regression; corrected PDF-capable file-error/preview wording. Added an optional
public-data human review stage to the separate validation runner, using existing
document/source components and an explicit Finish review button. Updated the PDF
guide with reproduction commands, checkpoint evidence and acceptance limits; the
draft guide distinguishes actual synthetic signed-protocol evidence from pending
native inference. No new API, migration, prompt or dependency change on resumption.

Retained checks reconciled from the interrupted run, not newly rerun: affected
backend170pass/5skip728.83s, final guard41pass/1skip196.38s, Docker cleanup/limits
8pass26.50s, publication/principal4pass18.04s, central PDF source-lineage/proposal/
work/edge87pass/5skip375.73s. Red cleanup and corrupt-source tests preceded their
fixes. Earlier broad run5fail/1248pass/33skip4549.39s had stale contract, corpus
worker-race and operator web-opt-in fixture failures; their entire files then
passed36/1skip66.64s after corrections. These facts do not claim a final full pass.
Current complete regression is running; result/skip reasons follow separately.

Retained Android actual API37 HTTP/Keystore protocol stages7.521s/4.433s/4.755s
passed real signing, server verification, encryption, actual force-stop, GET-only
receipt restoration, exact explicit retry and revocation with synthetic output.
Optional ARM64/16KiB ELF/APK/notices checks passed. Physical native FD/isolated UID/
no-network/cancellation and actual model-to-signed-draft evidence remain open.
Both model quality failures remain; generation and edge_inference stay disabled.

Fresh checks: PDF-specific page/context/replay test2pass/28deselected6.18s, both
SQLite/native PostgreSQL. S24 FE SM-S721U1/API36 real HTTP/Keystore/Docker/disposable
PG stages4.239s/2.943s passed binary review/upload, two-page source mapping, visible
scan failure, actual force-stop, GET-only reopen and one original explicit upload.
Manual-helper attempt first failed a scope-selection wait (automated stages had
passed5.66s/2.741s); corrected helper stages5.321s/2.475s passed and opened the
optional review. Human result is recorded separately, never inferred from a timer.

Normal Android units/lint/debug/unsigned-release/test APK build passed1m41s:
306units,0failures/errors/skips; lint0errors/24warnings (23retained, one dormant
model-importer usable-space advisory). Normal APK identity/no-native/no-weights
verified; no normal installation. Whole-tree Ruff lint/format passed372files;
strict additive OpenAPI/whitespace checks passed. Interim audit101 changed/new
versus736 baseline files,0missing/protected/secret matches; released0001–0020,
locks/wrappers unchanged. Editor CMake setting preserved. Formatting the pre-existing
extraction benchmark settings block closed an initial formatting-only check failure.

Data/API/prompt changes on resumption: none. Source remains0021/76tables/63private
inventory/backup-v7/OpenAPI164paths216schemas, Android25/journal18. PDF/sync off by
default; OCR disabled by documented decision. Final complete-run result, visual
review, audit and owned infrastructure cleanup follow in the closeout entry.
Verified and removed only the prior tracked public CLI/two-model directory from
the reconnected phone after checking its resolved path/owned entries. No normal
app, private file, installed database/service, proxy, Tailscale or host policy change.

### 2026-10-22 — Phase31 final code/shared checks —04c5962 plus closeout

Changed behavior: quarantine the parser adapter when a failed worker's removal/
exit is unconfirmed, preventing another admitted parse alongside unknown work.
A red fault test preceded this change. Three fault modes preserve fixed timeout,
release the host slot and reject subsequent parsing until reinitialization. No
new API, schema, prompt, quota or production feature flag change.

Checks actually run: full shared `pytest --assert=plain -q --tb=short -ra` with
native PostgreSQL18.6/actual PDF manifest **1277pass/34skip/1warning**,2792.32s,
exit0. It imported the parser before the final quarantine guard and profiles;
this is not presented as a full final-source rerun.34skips:8 opt-in Ollama checks
(2health/6native agent) and26 SQLite-only native-lock/MVCC/process cases; native
counterparts ran. Existing Starlette/httpx deprecation remains. After the guard,
fresh entire PDF selection **47pass/no skips**,147.64s; the earlier46pass165.30s
and red failure remain distinct. Actual parser isolation/faults, both DBs,
authority, version/context/replay, upgrade and encrypted restore all ran.

Measurement checkpoint: added fixed developer-generated public layouts and a
metadata-only profiling tool/report, no database/model or third-party files.
Six layout tests passed6.88s; profiler verified expected fragments/pages and
identical dense text hashes across compression. Original sizes607–86572bytes,
extracted16–50768bytes,1–16pages/1–64chunks; local post-verification parse/validate/
chunk437–531ms, excluding upload/model/cold image download. The uncompressed dense
sample needs smaller sections on Android; byte quotas stay unchanged. Column/
table semantics and personal-document acceptance remain unproven. Output stores
public metadata/hashes only in evaluations/text-pdf-profile-2026-10-22.json.

Static checks: whole-tree Ruff lint/format374files passed after correcting the
new fixture suppression; strict existing path/schema compatibility passed.
Final normal APK-output restoration, human visual evidence, audits and cleanup
follow below. No new model activation, later phase, live migration or deployment.

### 2026-10-22 — Phase31 human acceptance/cleanup and stop —04c5962 plus closeout

Manual evidence: the earlier nine-minute window expired without Finish review;
the user later explicitly confirmed readable/no layout problems and requested a
reopened check. Separate S24 FE/API36 real HTTP/Keystore/Docker stages passed
4.213s/2.761s/111.542s, exit0. Last stage includes human inspection/waiting; the
phone's Finish review button completed it. Earlier helper scope error and timeout
remain failures, not relabeled passes. Confirmed public-sample page/source
readability does not claim TalkBack, personal-file or table semantic acceptance.

Cleanup: normal APK/test outputs restored by a successful7s build, no normal
installation. Phone validation/test packages and tcp19822 reverse removed;
0fixture schemas/databases beyond the isolated base/system DBs. Previously owned
public CLI/model directory removed only after path/entry verification. Verified
Medium_Phone_API_37.0/emulator5584 before stopping it; ports closed. Verified native
PostgreSQL18 executable/PID36032/port55421 and resolved workspace-cache data path,
then stopped only that isolated cluster.0listeners on55421/18423/19822/5584/5585,
no residual PDF containers. Left Docker Engine/user containers, physical phone's
normal ADA, configured DB/API/proxy/Ollama/Tailscale, tasks and power policy alone.

Final audit/static results:104 changed/new versus736 Phase19A/31 starting files;
0missing/protected-migration/lock/wrapper changes and0configured-secret matches.
Preserved the original editor setting. Ruff lint/format374files and whitespace
checks passed;85 Markdown files had0missing local targets. Existing157 API paths
and required schema properties preserved except documented additive PDF enum/fields.
This current closeout did not change schema, API or prompt history from04c5962.

Outcome: complete Phase31's bounded text-PDF implementation/automated exit with OCR
off as explicitly permitted. Source remains0021/76tables/63owner-content/backup-v7,
Android25/journal18; PDF defaults off and installation/enabling remains separate.
Remaining verification: representative personal files, visual reading-order/table
semantics, TalkBack/older targets and real-model answer usefulness.19A remains
disabled/open after the failed candidate trials. No later phase or deployment;
future planning can be a separately selected task.

### 2026-10-22 — manual startup diagnosis, progress and usage guide — 04c5962 + existing workspace

Scope: help the user run `start.ps1` and `start-private-proxy.ps1`, investigate a
blank foreground window and update HOW-TO-USE-ADA. The user requested an explicit
address/port/connection banner. Existing Phase31 and other local edits retained;
no next-phase work or deployment.

Changed behavior/files: `scripts/start.ps1` prints progress before invoking
unbuffered Python. `src/ada/host_runtime.py` prints fixed loading/gate/recovery
stages and announces the address only after Uvicorn's lifespan and bind succeed.
It shows local readiness/explorer URLs, conditional `ADA_BROWSER_ORIGIN` admin/
Android URLs and a stop notice. Ctrl+C matches the prior quiet Uvicorn wrapper;
interrupted/failed startup remains nonzero. No root/access/exception logging was
enabled. Existing worker count, kernel/PostgreSQL ownership locks, request
recovery, concurrency limits and HTTP behavior remain. Tests use temporary
profiles, unavailable synthetic DB endpoints or public ASGI fixtures on free
ports, never live request recovery.

`docs/HOW-TO-USE-ADA.md` now provides the normal password/Tailscale route first,
current0021 setup/upgrade expectations, literal dotenv examples, exact client
origins and a detailed A/API, B/proxy, C/checks daily sequence. It distinguishes
foreground waiting from health, HTML availability from API readiness and internal
HTTP from Tailscale TLS; advanced token/Vite/USB routes remain explicit options.
Updated stale PDF/permission/physical-runner statements against current source.

Data/API/prompt changes: none. Generated in-memory OpenAPI equals the checked-in
export exactly:164 paths/216 schemas. Released migrations, dependencies/locks,
request IDs, prompts/snapshots and replay were not changed by this task.

Checks actually run and results:

- Existing six native foreground tests passed15.42s after the initial console
  edit; this was not a pristine pre-edit test run. Extended intermediate runs
  passed9/15.57s and10/15.57s. Final command
  `python -m pytest tests/test_host_foreground.py tests/test_schema_contract.py -q`
  passed **15 / 0 skipped in19.57s**, including native PowerShell5.1/7 occupied-port
  and unavailable-database paths, real isolated IPv4/IPv6 HTTP listeners, late
  bind/lifespan failures and Ctrl+C before/after startup. One existing Starlette/
  httpx deprecation warning. Earlier Phase31 full-suite results are not a new run.
- `ruff check src tests migrations scripts` and matching `ruff format --check`
  passed;283 Python files formatted. The first targeted format check identified
  style-only differences; formatted and rechecked successfully. PowerShell
  startup parsing and `git diff --check` passed.
- In-memory OpenAPI equality passed. All63 local guide links/anchors resolve;
  code fences balance. Proxy `-CheckOnly` passed its pinned-binary/dist/config
  validation; automatic-HTTPS-disabled/unformatted-config messages are expected
  with this existing Tailscale template. `pip check` found no broken requirements;
  `alembic heads` reported0021, without migration.
- Read-only live probes initially found readiness/0021 on8000/18764. A later
  check found no8000 listener and502 upstream while `/admin/` still served200.
  The user said they had not stopped it. The later user-launched foreground
  runtime was then observed listening; final8000/18764/tailnet HTTPS readiness
  all returned200/ready/0021. HTTPS admin HTML returned200 with normal certificate
  validation. Docker `db` was healthy on loopback5433; Ollama tags returned200
  and included the configured exact model. No generation or private API read.
- Process/event metadata did not establish the interruption cause. A separate
  unique empty-folder probe confirmed Store-Python/native LocalAppData visibility
  differs; the probe was removed. No causal ACL failure was confirmed in the
  subsequently running foreground instance, so runtime paths/ACLs were not changed.

Checks skipped/remaining target verification: no full backend/PostgreSQL fixture
matrix, Android/web build/device/accessibility, password enrollment/sign-in or
real-model inference rerun; this change adds console reporting/documentation,
not schema, ownership or client behavior. No live process was stopped/restarted
to demonstrate the new banner. The user will see it at the next manual start.
Recurring unexplained exits require fresh timing/fixed status evidence; no crash
root cause or automatic restart guarantee is claimed. Existing physical/model
acceptance gates remain as previously recorded.

Outcome: current route is healthy and startup behavior is visible/reviewable.
No database reset/migration, secret/env edit, APK install, Caddy/Serve service
configuration, scheduled task, power-policy change or deployment was performed.

### 2026-10-22 — Android tap/hold voice and shared composer — 48728a1 + workspace

Scope: implement the user's same-button tap controls / hold-to-record request,
show recognized words in the ordinary editable message field, and send only on
explicit Send. Initial inspection used04c5962; HEAD advanced to48728a1 containing
the earlier startup/PDF work during this task. No commits/resets were performed
by this task; existing work was retained. No future phase or deployment.

Changed behavior/files: Android versionCode26/versionName0.31.1-voice-composer.
`PushToTalkButton` retains native button/keyboard/accessibility actions and owns
the physical tap/hold/up/cancel sequence with a stable gesture callback. A tap
opens controls; a held press starts foreground recognition; release finishes it.
Cancellation and disposal cancel only that capture lease. A late grant/readiness
after release cannot start recording, and an old release cannot stop a new one.
The existing60-second capture and15-second setup/final limits remain.

`AndroidSpeechCapture` requests and forwards optional on-device partial results.
`VoiceController` bounds/fences these memory-only provisional words; final words
retain the original transcript while including the typed prefix in reviewed text.
Over-limit combined wording must be edited before encrypted saving/Send. Partial
and stale/interrupted results never become plain authored input. Existing owner,
conversation/scope, lifecycle, audio focus, language and storage checks remain.

The composer displays partial/final voice wording, routes edits to the voice draft
and treats ordinary Send as explicit review approval. It first saves the exact
approved encrypted draft, then reserves the original voice payload/request ID,
then uses the reviewed-voice HTTP route. Duplicate taps cannot reserve twice; a
storage error blocks HTTP. Included typed text clears only after successful local
reservation and only if it still matches; discard preserves it. Existing advanced
original-word inspection, approval, discard, playback and GET-only recovery stay.
Final transcripts close controls to expose the editor. Controls stay anchored at
the row bottom as partial text grows; a one-line status slot avoids shifting the
held target. README/architecture/voice/HOW-TO guides and CURRENT-STATE updated.

Data/API/prompt changes: none. In-memory OpenAPI still exactly equals the exported
164 paths/216 schemas. Server0021, encrypted journal18, released migrations,
dependencies/locks, original ASR provenance, prompt snapshots and replay unchanged.

Checks actually run/results:

- Existing `VoiceControllerTest`/`ChatViewModelTest` baseline passed before edits.
  Full Android unit run after implementation passed **313 /0 failures /0 skips**
  (306 existing +7 new), including prefix/discard, explicit composer approval,
  exact journal-before-HTTP, duplicate Send, in-flight edit/save failure, early
  release, stale release/result and over-limit editing checks. No inference mock
  was introduced into production code.
- `testDebugUnitTest lintDebug assembleDebug assembleDebugAndroidTest` passed in
  the initial implementation build. Lint XML: **0 errors /24 warnings**, matching
  the earlier baseline count. Separate validation app/test APK builds passed with
  `-PadaValidationApplicationId=dev.ada.validation.voicecomposer`. Final normal
  build/results and cleanup are appended below after completion.
- Without PostgreSQL configured, `pytest tests/test_voice.py -q` passed28/skipped28
  in34.21s. A subsequent isolated PostgreSQL17 Docker instance on loopback55422
  ran **56 passed /0 skipped in87.10s**, including both database variants. One
  existing Starlette/httpx deprecation warning in each run. The database/provider
  were disposable/synthetic; no application DB or native model was used.
- Separate headless Medium_Phone_API_37.0/emulator5584 and validation APK exercised
  actual touch, real authenticated HTTP, Compose and Android Keystore against the
  disposable server. The initial successful held-flow stage took6.945s; its next
  cancellation stage failed9.325s because a cancelled long gesture was treated as
  release. Replaced reliance on combined-click press completion with explicit
  physical Up/cancel handling. The subsequent five-stage run passed:
  hold/edit/Send8.986s, cancelled/early release6.442s, tap Record/advanced review/
  lineage/playback12.856s, confirmed discard7.115s, public preview6.509s.
- A later expanded multiline/IME attempt timed out11.284s before the recorder
  callback. Added explicit draft-recovery completion and stable microphone bounds
  before test presses, so the fixture does not press during keyboard movement.
  Final four-line partial/IME/Send stage passed9.600s; cancel/early release passed
  6.975s. Final physical short tap plus semantic long-click/public preview passed
  7.890s. Semantic long-click opens controls without a physical capture/Up lease.
  These earlier failures remain failures, not relabeled native-device passes.
- Ruff lint/format of `src tests migrations scripts` passed283 files; whitespace
  check and exact in-memory OpenAPI equality passed.157 local links across the
  five changed product/developer guides resolved in the intermediate link audit.

Skips/remaining target verification: no S24 FE install/native recognition/audio,
actual on-device partial-result availability, permission-dialog hold behavior,
human TalkBack, large-font/landscape acceptance or real-model inference this task.
The on-device engine may finalize on silence and is not guaranteed to provide
partial results. No full backend suite/admin-web regression beyond the scoped
voice checks; server schemas/auth/provider/contracts were unchanged. Prior
physical evidence remains historical and does not verify this new interaction.

Operations: all device actions targeted the separate emulator APK; the connected
physical phone and its normal ADA data/permissions were untouched. Every runner
attempt removed its owned PostgreSQL container and validation app/reverse/schema
in finally cleanup. No .env/secret/account, live database/API/proxy/Tailscale,
startup tasks or power-policy changes. Final normal output restoration and owned
emulator cleanup are recorded below.

Final completion: normal `testDebugUnitTest lintDebug assembleDebug
assembleDebugAndroidTest` passed again after the final gesture/layout changes.
Final XML:313 tests/0 failures/0 errors/0 skips; lint0 errors/24 warnings. AAPT
verified the normal artifact is `dev.ada.assistant.debug`, versionCode26,
versionName0.31.1-voice-composer, target/compile36, rather than the validation ID.
No installation was performed on the physical phone. Confirmed the owned
emulator5584's Medium_Phone_API_37.0 identity before stopping it. Validation
package/reverse listings were empty; no owned PostgreSQL containers or listeners
remained on55422/18423/19822/5584/5585. The normal API/proxy/database and phone
were not stopped. Updated usage and local implementation are complete; native
S24 FE recognition/partial words/permission/TalkBack acceptance remains pending.
Final Ruff lint/format283 files and `git diff --check` passed;225 local links
across the eight changed documentation/status files resolved.

### 2026-10-24 — Phase32 private voice-conversation proposal — 20cde93

Scope: assess the user's natural speech, recording-across-pauses and Hello Ada
requests. The user confirmed **warm/calm feminine speech** and wake detection
**also in background/screen-locked use**. This turn records a concrete proposed
milestone; it does not implement or activate those new capabilities.

Inspected current Android capture/playback/voice controller/manifest, local speech
study/manifest verification, released voice DTOs/server service, OpenAPI state,
current README/architecture/instructions/roadmap and historical test evidence.
Confirmed current one-minute4000-character protocol and controller cap, system
recognizer-owned endpointing, platform offline TTS and absence of a microphone
foreground service/wake implementation. Existing local speech models are study
candidates, not approved/activated packages. Existing source was clean at20cde93.

Added `phase-32-private-voice-conversations.md` with explicit checkpoints for
app-owned streaming capture, additive long-form reviewed provenance/recovery,
natural local voice auditions, foreground-service/session coordination and
opt-in background/locked keyword spotting. Silence is not a turn boundary;
explicit Send remains endorsement. Wake is not authentication. The plan retains
actual OS interruption limits, lock-screen privacy, private-data policies and
device/license/performance acceptance. No promise of vendor low-power wake,
automatic post-boot/force-stop microphone restart or unbounded hardware uptime.
Updated planning index/roadmap, README link and STATUS to distinguish proposed
behavior from the implemented voice composer. No application source changed.

Primary technical research checked2026-10-24: official Android SpeechRecognizer,
microphone foreground-service/start restrictions/notification overview and
VoiceInteractionService, sherpa-onnx Android/custom keyword spotting, Kokoro model
and feminine-voice inventory/conversion. Sources are linked in the plan. Initial
canonical SpeechRecognizer fetches timed out; the same official page with an
authuser query and its continuous-recognition passage were retrieved successfully.
Inaccessible alternative ASR documentation URL was not used as evidence. No model
binaries, private audio, external speech requests or provider inference used.

Checks actually run: `pytest tests/test_schema_contract.py -q` **3 passed /0
skipped in2.17s**, one existing Starlette/httpx warning. Ruff lint/format283 Python
files and `git diff --check` passed.162 local link targets resolved across the
first five changed planning/README documents. Existing313 Android/56 voice test
results remain earlier evidence, not reruns. No Gradle/device/PostgreSQL migration,
battery/audio or native-model tests: this update changes planning documents only.

Data/API/prompt/dependency changes: none. No .env/account/database, app install,
permission/service/assistant-role/power-policy change, background microphone or
deployment. Current Android26 still has its released duration/endpoint behavior.
Next eligible work is separately selecting Phase32 implementation and closing its
runtime/contract/native-device checkpoints; this proposal is not a completed phase.
Final whitespace check passed;169 local link targets across all six changed
documents resolved. Only planning/README/status files changed.


### 2026-10-24 — Phase32 implementation, initial checkpoints — 20cde93 + workspace

Scope: only Phase32. Preserve the existing uncommitted voice proposal documents.
User confirms connected S24 FE and availability for public voice listening.
Read rules/architecture/current plans, voice/auth contracts, schema/OpenAPI and
source/test baseline. Connected SM-S721U1 reports API36. Docker Desktop initially
stopped; started it without changing application configuration, then created
owned disposable PostgreSQL17 container `ada-phase32-postgres` on loopback55432.
No application database migration or normal phone installation.

Baseline: existing scoped Android VoiceController/ChatViewModel tests passed.
Backend voice/schema baseline31 passed/28 PostgreSQL skips in41.81s. Added long
narrative invariants first: initial404 failure confirmed missing route. Early
implementation exposed whitespace normalization and unsupported-provider-before-
epoch-validation issues; corrected both. Long narrative SQLite9 passed/9 PG
skips in12.40s. Subsequent scoped SQLite/PG voice/long/schema run77 passed/0 skips
in116.63s, one existing Starlette/httpx warning. A broader suite is still running;
intermediate failures are not a passing baseline.

Pinned sherpa1.13.8 AAR and ASR/KWS/Kokoro public artifacts downloaded only for
isolated evaluation under ignored build/. SHA/size validation and all four
arm64 ELF16KiB load alignments checked. Optional bundle preparation caught a
CRLF keyword digest difference; normalized the authored keyword and catalogue
with explicit LF, pinned again and verified. Additional models remain absent
from normal builds; native release distribution is blocked pending full bundle
license/voice/phonemizer and target acceptance. No cloud speech or private audio.

Implementation/checkpoint work continues; do not treat this entry as phase exit.


### 2026-10-24 — Phase32 implementation/host-only continuation —8d795ef + follow-up

Scope: only Phase32. Original inspected implementation baseline20cde93; source
checkpoint is now8d795ef. Preserve the earlier planning/baseline entries. The owner
selected Bella and persistent listening with shared session renewal. They later
deferred paced2/10/30min physical mic tests and explicitly stopped S24 testing;
no further ADB, install, recording or phone cleanup is performed after that request.
Normal installed ADA/server/database and later phases are unchanged.

Implemented checkpoints: additive long reviewed narrative protocol/table0022,
owner/epoch/idempotency/atomic lineage, exact selected model context and fixed
versioned expression overlay; backup-v8/private erasure, journal19 old readers,
app-owned bounded PCM/segment checkpoints, optional pinned native ASR/KWS/Kokoro,
local neural Stop and cue-only visible wake FGS. Original text/voice routes,
prompts/replay and source trust remain. No cloud speech/raw-audio retention,
automatic Send/memory extraction, default-assistant/boot change or deployment.

Shared renewal uses one UI/service coordinator and atomic encrypted compare/replace.
A pending marker precedes refresh/logout HTTP; unknown outcomes/process death
require sign-in, never replaying a consumed refresh. Cache coalescing binds owner,
epoch and login family. Visible UI owns rotation; resume joins background renewal.
Logout joins rotation, uses the current access and fences queued consumers before
cleanup. Wake grants have no secret and extend only for the same lease/identity/
conversation/scope/epoch/family after metadata checks. Expiry/revocation/audio loss
stops it. Persistent FGS renewal across real expiry remains a target fixture, not
an observed success.

Host-only interruption fix: periodic restore previously reset the voice controller.
During active continuous capture, hide other private views, cancel/fence old reads,
block private operations and renew/verify before replacing the voice credential.
Keep mic/editor/hold/Stop and immutable checkpoints intact. Failed/changed auth or
the original expiry deadline stops capture; late replies cannot revive it. Preserve
explicit continuous mode across same-owner renewal; logout/account switching clears
it. Lost long support requires an explicit short-mode choice. Voice controls now
show the actual mode and accurate installed/native engine details. This explains
why an ordinary build still stops on pauses: it retains Android platform short
recognition and60s legacy contract. Native continuous mode requires the prepared
optional bundle, installed files,0022 capability and explicit toggle. No normal
phone upgrade is implied by a source checkout or versionCode27 alone.

Actual backend checks before the final host rerun:

- Voice/schema baseline31 passed/28 PG skips in41.81s; long SQLite9/9 in12.40s;
  SQLite/PG voice/long/schema77/0 in116.63s.
- Expanded long/concurrency/populated-upgrade selection22/0 in43.93s. Fresh
  long/reflection/schedule/work migration selection85 passed/5 skips in127.66s.
- Intermediate affected run134 passed/6 failed/5 skipped in279.90s. SQLite
  downgrade preflight dropped the new empty table before a lower history guard
  refused;0022 now preflights lower guards before DDL. Schema/FK metadata changed
  during that run; the fresh selection above passed. Released migrations were
  not edited.
- Initial broad run1217 passed/27 failed/99 skipped in2015.62s while implementation
  was changing: lower SQLite preflights, metadata/schema drift, stale OpenAPI and
  current table/head/inventory expectations. This is a failed intermediate run,
  not final regression evidence.
- Native recovery against PG17 with PG18 tools failed the intentional major-match
  gate:8 passed/9 failed/3 skipped in81.48s. No safety bypass. Correct PG18 server/
  native-tool rerun17 passed/3 skipped in97.94s.
- Populated new narrative encrypted native backup/restore/replay/latest-deletion-
  ledger test1 passed in12.79s. Old credentials rejected, full original/reviewed
  lineage preserved, completed replay made no model call, erased narratives stayed
  erased after restoring an older artifact with the latest ledger.
- A subsequent full run reached96% but left no completion/exit summary across
  the interrupted session/host restart; it is **not a pass**. On continuation the
  owned test containers were exited. A newly started test process was stopped
  before using that unavailable fixture; restarted only `ada-phase32-pg18`,
  verified readiness with pg_isready, then started a clean full run. Results are
  appended at closeout; no application database was migrated or reset.

Actual Android/device checks **before** physical testing was stopped:

- Real JNI ASR/TTS/KWS two-case corrected run passed in6.089s. Initial installer
  failures exposed a legitimate spaced eSpeak filename and canonical /data alias
  handling; containment/hash checks remain. First TTS crashed because Kotlin2
  invokedynamic lacked the typed JNI callback bridge; explicit function object
  fixed it. Native handles/leases close on construction/stream/close failures.
- Owner public listening: Bella preferred; Stop prompt. Public latched recording
  retained both supplied phrases across a10s silent pause until explicit Stop,
  editable/no automatic Send. Not a long/hold/network/clinical-quality assessment.
- Real HTTP/Compose/Keystore/actual force-stop long flow passed2stages in2.461s/
  3.508s after correcting a test that incorrectly used Connect (which intentionally
  clears journals) instead of Restore. Production recovery was not weakened.
- Later6 HTTP stages passed: shared rotation/unknown-outcome restart0.576s/0.085s,
  password reopen/renew/revoke6.346s/1.893s, long review/Send/lineage3.336s/3.343s.
  Synthetic ASR, actual HTTP/PostgreSQL/Keystore; not one native end-to-end loop.
- Native five-case set149.464s:3passed/2failed. Accelerated2/10/30min PCM streams
  retained4/20/60segments in4.303s/21.169s/94.089s. Observed PSS248531→248166,
  248170→251689 and251689→246636KiB; these points are not a battery/thermal soak
  or paced microphone acceptance. Real foreground speaker/mic wake missed and
  a confusable phrase falsely matched the keyword prefix. Human wake trials also
  missed while locked/unlocked despite an active mic FGS.
- Report Armed only after actual microphone startup; require8 trailing blanks
  instead of2, keeping the keyword threshold unchanged. Corrected native3case
  wake rerun **passed in29.8s**: actual foreground speaker/microphone/service cue
  and Stop, positive neural phrase and4synthetic confusable negatives. Public
  diagnostic105280PCM frames/peak1.0 observed; no raw audio saved. Human locked
  retry/broad false-positive and pronunciation acceptance remain pending.

Host-only verification/failures:

- Initial Android full attempt was stopped after an obsolete password mock/
  assertion left the virtual renewal loop running. Corrected the mock to rotate
  secrets within one family and distinguish cached restore from explicit renewal.
- Journal tests originally asserted18/current-future19; updated current19 and
  future20 while retaining old readers. A test-only Long/Int metric compilation
  error was corrected. A native renewal fixture referenced an absent UiAutomator
  dependency; changed it to Android's Home intent instead of adding a dependency.
  That fixture compiles but has **not run**. A new capability-loss test initially
  supplied null to a nonnullable String; corrected to the unsupported value.
- Final native host command: Gradle property for the pinned speech directory and
  separate validation ID, `testDebugUnitTest lintDebug assembleDebug
  assembleDebugAndroidTest`: **336 passed/0 skipped**, no lint errors. Includes
  coalescing/marker-before-HTTP/storage failure/late owner switch/family/logout,
  continuous renewal/hold release during pending renewal/auth failure/expiry/late
  result/mode preservation/explicit fallback tests. Final normal builds are
  recorded at closeout. No post-follow-up device run is implied.
- Optional `:app:assembleRelease` was intentionally rejected by the reviewed
  native redistribution/device gate; verified the expected message. Ordinary
  unsigned Release remains allowed. Full combined-runtime/eSpeak/source/voice
  redistribution review is open, not silently licensed by the model card.
- Public bundle preparation reverified fixed size/hash catalogue and four arm64
  ELF16KiB alignments. Preparation now also pins/reproduces the public test WAV.
  Read pinned upstream KWS tokenizer/config documentation; isolated research-only
  sentencepiece0.2.1 tools confirmed authored tokens, without changing project
  dependencies. No private audio was downloaded/uploaded.
- Ruff lint/format384 Python files passed. Compared OpenAPI with20cde93: every old
  path unchanged; only the additive capability changes an old schema,166/220 now.
  This host follow-up changes no API. Only0022 was added to migration history.

Skipped/deferred: paced2/10/30min real microphone tests explicitly deferred by the
owner; no subsequent S24/emulator/phone install or full native conversation loop,
persistent FGS renewal/remote-revocation execution, post-fix human locked wake,
noisy names/dates, real call/route/privacy/permission interruption, TalkBack/fonts,
extended unplugged wake battery/thermal acceptance or installed-host inference.
New framework code/compilation and accelerated PCM do not close those gates.
Model/phonemizer/voice redistribution gate remains open; phase exit stays open.

Host closeout before the final backend result: final optional native and normal
Gradle runs each passed336 unit tests/0 skips; lint0 errors/50 warnings. Normal
`testDebugUnitTest lintDebug assembleDebug assembleDebugAndroidTest assembleRelease`
passed; ordinary debug/test and unsigned Release artifacts are left in build outputs
with debug application ID `dev.ada.assistant.debug`, version27/0.32.0-private-voice.
No APK was installed. Final Send is visibly disabled during renewal as well as
guarded in the controller. Native Release rejection remains the expected gate.

Pinned the byte-hashed catalogue to LF in `.gitattributes`. An actual Windows Git
checkout-index with `core.autocrlf=true` into a fresh owned build directory retained
the exact pinned SHA and no CRLF bytes. No catalogue/model hash changed. Ruff
lint/format384 files and whitespace check passed. Changed Markdown97 local links/
anchors and balanced fences passed before these final evidence additions.

Final backend closeout: `pytest -q` with dedicated PostgreSQL18 URL and matching
`ADA_TEST_PG_BIN` passed **1268/80 skipped/0 failed in2010.01s (33m30s)**; existing
Starlette/httpx deprecation warning only. All1348 collected node IDs matched the
progress reports; exact skip IDs were retained under ignored build/phase32.
Skip breakdown:26 SQLite variants requiring PostgreSQL locking/concurrency (the
corresponding PostgreSQL cases ran),46 PDF integration/profile/recovery cases
without `ADA_TEST_PDF_MANIFEST`,8 disabled opt-in real Ollama/health probes. No
missing general PostgreSQL fixture was represented as passing. PDF Docker-worker
and real-provider execution remain optional verification outside this run.

Final source rebuild after the Send-state guard: optional native336 units/0 skips,
lint0 errors/50 warnings and debug/test builds passed in36s. Normal336 units/0
skips, lint0 errors/50 warnings, debug/test and unsigned Release builds passed in
42s. Final output metadata identifies the ordinary debug/release IDs and version27;
no installation. The compiled new persistent-service expiry/revocation fixture
and post-fix native recording/human wake checks remain unrun per user steering.

Verified exact owned container names/images/loopback port, then removed only
`ada-phase32-pg18` and `ada-phase32-postgres` with their disposable volumes. The
filtered inventory is empty. No live schema/data/configuration/provider/service,
normal phone app, deployment or later-phase implementation was changed.
Phase32 source/host verification is complete; physical/resource/redistribution
acceptance and phase exit remain open.

Final documentation/working-tree check:8 changed Markdown files,97 local link/
anchor targets, balanced fences; Ruff lint/format384 files and git diff --check
passed after closeout. Only Phase32 source, tests, documentation and the catalogue
LF attribute changed in this continuation. No further phone testing was performed.


### 2026-10-24 — private1.0 candidate, setup and documentation cleanup —8d795ef + working tree

User requested laptop/phone setup commands, current documentation/cleanup and a
1.0 baseline before future development; clarified **private personal release**.
Phone remains unavailable: no ADB/device tests/install were attempted. Preserve
the existing uncommitted Phase32 follow-up and its actual validation evidence.
Read root/Android rules, README/architecture/current state/standards/workflow/status,
current migration/contract/build/package state and actual setup/recovery scripts.

Read-only installed state: database0022/PostgreSQL17, API8000 and Caddy18764 readiness
200, built active admin assets and tailnet-only Serve to18764. Do not reset/migrate
a database already at head merely to change a version label. The running process
still exposes application0.2.0; the source and staged clients are1.0.0. No live
process restart, data/account/password/config change or active asset deployment
was performed. The guide gives deliberate stop/update/restart/version checks.

Changed release metadata to1.0.0 in Python/API, Android(code28), web package/lock;
added release.json candidate/private metadata and a cross-package consistency test.
APIv1/schema0022/journal19/backup-v8 and runtime behavior stay separate. Re-exported
OpenAPI: only info.version changed, every166 path and220 schema is identical to
the starting export. Regenerated web types to the current existing Phase32 long
voice contract; no new server endpoint/capability was introduced. No dependencies
were upgraded; historical0.1→0.2 installer/migration contracts remain unchanged.

Added scripts/build-android.ps1 profiles PersonalVoice(default), CoreDebug and
CoreRelease. Verifies pinned inputs, runs unit/lint/build, checks actual aapt APK
identity/version and packaged catalogue, stages separate named artifacts plus
UTF8 receipts (SHA/source commit/dirty flag/signing/profile, no secrets). No
automatic install. CoreRelease is explicitly unsigned/no native speech; native
Release guard is retained. Personal debug appID preserves the existing debug
update identity/key. Guide handles data-preserving adb -r, explicit serial/app
launch/version check, local model installation/Bella/long toggle, signature errors,
key retention and separately chosen CoreRelease signing with hidden prompts.
No release key was created/read and no signing password was requested in chat.
Ignored common private keystore extensions/properties as a second safeguard.

Docs cleanup: concise rootREADME + docs/index, current HOW-TO-USE and Tailscale
reference, updated database/voice/release guides,1.0 notes and release checklist.
Moved superseded Phase1/2 upgrade, Phase2 validation, Phase20 readiness, prior root
implementation notes, old long walkthrough and old private setup observations to
docs/archive; rebased links and retained small compatibility pages. Plans/status/
work-log validation and immutable migration history remain. Current setup no
longer mixes obsolete token/Vite/manual-TLS steps into ordinary password/Tailscale
startup. Dated feature guides remain references. No later phase implementation.

Checks actually run:

- Existing schema/client baseline6 passed/2 PG skips before release metadata. New
  metadata check initially failed collection due to importing HEAD instead of
  SCHEMA_HEAD; initial runtime import placement also caused a parse failure.
  Corrected imports, regenerated export, then metadata/schema/client7/2 passed
  in10.91s; final metadata/schema/client/legacy-installer **11/2 in11.42s**.
  Existing Starlette/httpx warning retained. No write/schema/concurrency behavior
  changed, so the prior full1268/80 evidence was not relabeled as a new full run.
- PersonalVoice helper: **336 units passed**, lint0 errors, build successful in
  1m25s. Staged404423435-byte APK/appID dev.ada.assistant.debug/version1.0.0/code28.
  Actual pinned catalogue verified in ZIP; apksigner verified one signer/v2;
  zipalign check with16KiB page alignment passed. No phone install.
- CoreRelease helper: **336 units passed**, lint0 errors, build successful in31s.
  Staged9695919-byte unsigned APK/appID dev.ada.assistant/version1.0.0/code28; no
  speech catalogue. Both staged SHA receipts match the actual files/profiles.
- Native1.0 :app:assembleRelease intentionally failed with the expected review
  gate. It was not bypassed for a version label. Core signing instructions were
  checked against official Android tools/docs but not run with an owner's key.
- Windows PowerShell5.1 PersonalVoice -CheckOnly passed. The default PowerShell
  host executed both actual build profiles successfully. SDK35 zipalign usage
  includes -P; requesting help exited nonzero and printed usage, not a failed
  artifact check. Actual alignment checks then passed.
- Web generated contracts/check, lint, **72 unit tests**, typecheck and production
  build passed. Assets staged to build/release-1.0/admin-web, leaving live dist
  untouched. Vite correctly warned that the external outDir was not emptied.
- Ruff lint/format396 Python files passed. Repository-wide Markdown audit passed
  **102 files/678 local links+anchors** and balanced fences. A first naive fence
  counter mistook an inline triple-backtick example for a fence; corrected the
  checker, not the unaffected design-audit document. Whitespace check passed.
- Official Android adb/signing/apksigner and Tailscale Serve references reviewed
  for the operator instructions. Large shell-mediated doc writing was rejected;
  direct file patches completed it safely. An invalid duplicate delete/add patch
  was corrected using sequential file edits. No approval bypass or live command
  from the documentation was executed.

Skips/limits:2 PG variants lacked a dedicated test URL for this metadata-only
selection. No new PostgreSQL concurrency run, full Python rerun, browser E2E, real
model generation, phone installation/voice test, key creation/signing, installed
1.0 restart, Git release commit/tag or public distribution. Prior validation stays
dated. Device/native redistribution gates remain open; candidate artifacts report
working_tree_dirty=true and must not be represented as a clean tagged build.
Future development waits for the personal baseline/installation review.

Final1.0 audit after setup/Git instructions:102 Markdown files/681 local links and
anchors, balanced actual fences, both staged APK receipts/hashes and whitespace
check passed. Baseline schema/client selection was6/2 in9.42s; final release
selection11/2 is the new run. PersonalVoice and CoreRelease receipts both show
1.0.0/code28 and their correct debug/unsigned identity. Running API readiness
remains200/schema0022 with old application label0.2.0; use the documented manual
restart to apply1.0. No runtime deployment, phone update, key generation, public
upload or Git release tag was performed.

### 2026-12-14 — Phase33.1 wake stays armed + tap-to-speak — 34f3c10 + working tree
Scope: Phase33 checkpoint 33.1 only (owner selected Phase1 of the always-on plan).
Changed behavior/files: `VoiceAudioCoordinator` wake registration with pause/resume;
`HelloAdaService` armed vs mic-open loop, `WakeRetryPolicy` backoff/give-up, in-place
re-arm, no swipe-away revoke; new `WakePreference`/`WakeArmPolicy`, `BootReceiver`;
manifest `RECEIVE_BOOT_COMPLETED`, receiver, `stopWithTask=false`; Voice controls
Always-listen switch, battery hint and auto re-arm; `PushToTalkButton` renamed to
`MicButton` with a single tap/long-press handler; hold APIs removed and blocked taps
explain the reason. Docs: phase-33 plan, plans README row, DECISIONS, PRIVATE-VOICE-
CONVERSATIONS, VOICE-INTERFACE, HOW-TO-USE-ADA, ANDROID-UI-REDESIGN, Android README.
Data/API/prompt changes: none. Schema0022, journal19, OpenAPI and capabilities unchanged.
Checks actually run and results (Windows, JDK21, worktree with the main checkout's
gitignored SDK `local.properties` copied in):
- Core debug `testDebugUnitTest lintDebug assembleDebug compileDebugAndroidTestKotlin`:
  **347 unit tests passed** (0 skipped/failed; previous baseline336), lint 0 errors.
  First lint run found one MissingPermission error in the new mic-open path; fixed
  with an explicit permission check that ends the lease.
- PersonalVoice profile (`-PadaSpeechRuntimeDir` = main checkout `build/private-voice`,
  validation app ID): 347 unit tests, lint 0 errors and native debug assemble passed.
- `apps/android/scripts/verify-voice-emulator.ps1 -Device emulator-5556` on a local
  Medium_Phone_API_37.0 emulator with the disposable `client_test_server.py`
  (worktree `src` on PYTHONPATH, main checkout venv via a temporary junction, removed
  afterwards): **11 instrumented tests passed, 0 skipped** (VoicePlatformAvailability,
  VoiceUiHttpTest incl. new tap/long-press tests, MemoryUiSmoke) and all 4 force-stop
  voice recovery stages reported OK.
Checks skipped/blocked and reason: AmbientUiHttpTest, DesignGapsUiTest and
VoicePermissionDialogTest need separate validation app IDs/screenshot runners; they
were changed (long-press opens controls) and compiled, not run. No Python change, so
pytest/ruff/PostgreSQL were not rerun. No physical device.
Windows/PostgreSQL/device/model evidence: emulator only; no S24 FE, no real wake model
trial, no battery measurement.
Remaining issues: owner S24 FE checks — armed 8 h with battery drain, record/playback
pause and resume, headphones and a call mid-listen, swipe-away, reboot notice re-arm,
conversation-switch re-arm, tap/long-press. Process death or force-stop still turns
Hello Ada off until ADA is opened. Earlier human wake-trial misses remain open.
Next eligible checkpoint: 33.2 hands-free turn, after the S24 FE battery measurement.

## 2026-12-23 — Phase 19B read-only Google Calendar, terminal checkpoint

Scope: the user chose a personal Google account, calendar first and Gmail later.
This checkpoint proves sign-in, read tools and model tool choice before chat changes.

Changed behavior: adds `ada google connect|check|ask|disconnect`, four typed calendar
tools and `scripts/evaluate_calendar_tools.py` with 22 synthetic cases. DPAPI helpers
accept a purpose; the backup-key purpose is unchanged. The agent provider accepts a
keep-alive value; its default is unchanged. No migration, dependency, API, Android or
admin change.

Checks actually run (Linux, Python 3.12.3, base 34f3c10):

- Full pytest in four parallel parts: 737 passed, 641 skipped, 2 failed. The same two
  tests fail on unmodified 34f3c10 in this environment: the IPv6 banner case (host has
  no IPv6) and the America/Havana 2026-11-01 midnight case.
- After later storage-check edits: calendar, host-operations and agent-provider tests
  passed, 48 passed/6 Windows-only skips. The full suite was not repeated.
- Ruff lint and format passed.
- Google's live Calendar MCP server listed all four tools as read-only, and an invalid
  token was reported as `google_access_rejected`. No account or private data was used.

Skips/limits: no real Google sign-in or calendar read, no Windows DPAPI/ACL run, no
Ollama/Qwen evaluation, no PostgreSQL run (no schema or concurrency change). No live
install, restart or deployment.

Follow-up, same day: the first real-model run on the owner's laptop used commit eb5d2b7
and 22 synthetic cases. `qwen3.8-27b-uncensored` passed 19 on a cold start (one 60 s load
timeout), then 20; `qwen3.8:27b` passed 20. Both chose 2026 instead of 2027 for January
dates without a year. Median 3.6-4.0 s per case; about 23-24% of the model ran on CPU.
Changes: the prompt now defines dates without a year and names the neighbouring months;
calendar questions may wait 180 s for the model to load (other agent runs keep 60 s); six
date cases were added (28 total).

Rerun on the owner's laptop at e4e4fc5, 28 synthetic cases: `qwen3.8-27b-uncensored`
passed 28 twice (median 4.4 s and 4.9 s; first question 22.8 s when unloaded).
`qwen3.8:27b` passed 27: one `provider_unavailable` when Ollama's model process crashed
during a model switch with a CUDA initialization error; that case then passed alone.
Not tested: a cold start after a laptop restart, and any real Google account.

## 2026-12-28 — Merge outstanding work into main

Scope: owner asked for all code to be pushed and merged. Merged Phase33.1 (always-on
Hello Ada, tap-to-speak) and the Phase19B terminal calendar checkpoint, and added the
always-on plan document. Conflicts were only in STATUS and WORKLOG; both sides were kept.
The October `feature-suggestions` branch was not merged: its code already reached main in
a later form, so only `plans/SUGGESTIONS.md` (a dated 2026-10-10 snapshot) was copied.

Checks actually run on merged main (Windows, laptop):

- Full pytest in six parallel parts: 751 passed, 629 skipped, 2 failed. Both failures were
  `test_host_operations` cases where Git Bash's `whoami.exe` was used instead of Windows';
  unmodified 34f3c10 failed the same way. From PowerShell, that file and the calendar
  tests passed (44 passed, 2 skipped).
- Ruff lint and format passed. Admin web: 72 unit tests passed.
- Android core debug: 347 unit tests passed, 0 skipped; `lintDebug` passed.

Skips/limits: no PostgreSQL fixtures (Docker was not running), admin web e2e, emulator,
physical phone or real Google account. No restart, install or deployment.

## 2026-12-28 — Replace private identifiers in the public docs

Scope: owner asked for the Tailscale address and ADA login name to be removed from the
public docs. The Tailscale HTTPS name, laptop name, Tailscale IP addresses and admin login
are now placeholders in README, docs, docs/archive and plans, including older STATUS and
WORKLOG entries. Only those identifiers changed; the recorded results did not.

Checks actually run: a search of all tracked files finds none of the old values. No test
suite was run (documentation only). Earlier commits still contain the old values.

### 2026-12-28 — roadmap consolidation for Phases 33–50 — e1af7e0

- **Scope.** Planning only. Added the [roadmap](ROADMAP.md), [evidence review](roadmap-evidence.md)
  and eighteen phase specifications linked in [README](README.md). Updated the planning
  index, status and dated baseline pointers. Repaired links in parent planning documents
  to the existing version 1 archive. Left archived specifications and both input drafts intact.
- **Behavior, data, API and prompts.** No runtime changes. Removal of the three lifetime
  history ceilings is proposed in Phase 33 A. All later acceptance tests remain future work.
- **Checks performed.** Compared local HEAD with the available 05076a0 tracking
  revision and confirmed the difference was documentation only. Verified ancestry
  of the Calendar branch. Reviewed source, tests, migration history and linked provider
  documentation. Checked the feature matrix for IDs 1–35 and the phase index for
  33–50. Verified 247 local link references including 99 source line anchors in the
  twenty new files, Markdown table widths, and parent links into the archive.
- **Environment and skips.** Windows filesystem and local Git inspection only.
  No new pytest, Ruff, PostgreSQL, Android, browser, host, device, inference or
  live-account runs for this documentation update. No migration, install or deployment.
- **Remaining work.** Physical 33.1 acceptance, account and provider checks, performance
  measurements, file recovery, licensing and all future feature gates remain open.
  The next independent review unit is [Phase 33 A](phase-33-daily-reliability.md).

### 2026-12-28 — preparation — 4afb483

- The reorganized specifications and run instructions already belonged to the
  clean starting commit. Created the local build branch. Fetch and merge of
  the tracking branch reported no incoming changes. No empty commit or push.
- Checked tracked content for identifiers removed by the earlier privacy
  cleanup. None matched. Two reserved-range address literals are deliberate
  web-policy denial fixtures. Other networking examples use placeholders.
- Repaired 83 relative references in 36 files after the archive move.
  Checked all local relative Markdown paths in docs and the archive again,
  with zero unresolved targets. Added the checkpoint ledger and owner checklist.
- Tested an isolated detached checkout of the starting revision, using a fake
  provider and separate validation application ID. The shell policy rejected
  the combined database setup command. An isolated empty PostgreSQL 18 cluster
  initialized successfully. A noninteractive prompt had to be stopped. The
  execution policy rejected the combined server start and database creation
  command and the API 37 emulator launch command before execution. No alternate
  service or physical device was used. API 26 was absent. Browser integration
  exited because the dedicated PostgreSQL fixture was unavailable.
- Ruff 0.16.10 check and format passed (298 files). Node 24.12.0 with
  lockfile install, contract check, typecheck, lint, 72 web tests and build
  passed. Android debug validation on JDK 21 passed 347 unit tests, lint,
  app and instrumentation assembly. Device execution remains unverified.
  Python 3.12.10 with pytest 9.1.1 ran on the unchanged isolated checkout.
  The baseline result follows below.

- Baseline pytest collected 1,382 cases. 752 passed, 629 skipped and one
  failed in 835.35 seconds. The failure was a missing report directory in
  the SQLite embedding-capacity fixture. The same test passed once the
  cache directory existed. Added parent creation before its report write
  and ran just that failing case in a second fresh checkout without a cache.
  It passed, with Ruff check and format clean. No test assertion changed.
  PostgreSQL-dependent tests lacked an active disposable database. Skips
  were not counted as passes. Proceed to 33 A.

### 2026-12-28 — Phase 33 A — Remove lifetime caps on streams and reviewed voice

- New text and both reviewed voice paths no longer count an owner's entire history. Attempt nine on the same request still fails without mutating the frozen answer. Android distinguishes legacy voice limits from request exhaustion. Host health reports verified backup time, bytes and growth separately from the latest failed attempt.
- Updated the stream and voice guides, three OpenAPI operation descriptions and generated web types. Existing requests, evidence, scopes, messages, database head 0022, prompts, v8 backups and cursor retention are unchanged. The old owner-quota tests now force the surviving admission guard to reject the reservation. Their rollback and corruption assertions remain. Added a real ninth retry and duplicate transcript collision.
- On the original code text, short voice and long voice failed at 1,001 with 413. Loopback TCP also failed. After removing just the common guard, both independent voice guards still failed. All passed after removal. Each path reached 1,002, including restart/replay and owner isolation checks. Five SQLite registration samples per size gave medians of 0.683 ms before and 0.672 ms after 1,000 extra turns. The query trace saw no owner-wide attempt count. Real SQLite page exhaustion returned a sanitized 503 and rolled back. The 256 MiB encrypted round trip passed and the next byte was rejected while preserving the previous copy. Focused Python results comprise 3 initial controls, 2 disk checks, 2 stream retries, 3 voice and receipt retries and 67 further checks. Two initially failing Android regressions passed and the expanded 97-test run passed. Debug lint and APK, 299-file Ruff checks, generated contract check, typecheck, web lint, 72 tests and build passed.
- The PostgreSQL, Playwright and emulator restrictions recorded at preparation still apply. Added a native encrypted restore regression for 1,001 long inputs. It requires the isolated PostgreSQL fixture. Phone test 1 remains open. No data was purged.
- Next checkpoint — 33 B.

### 2026-12-28 — Phase 33 B — Recover offline Android sessions only before proven dispatch

- The Android coordinator clears an unsent rotation marker by comparing the stored credential. An uncertain POST, failed verification or failed marker save blocks reuse. The reconnect banner offers Retry on an outage. Three bounded foreground retries can respond to a network change. The most recent encrypted typed draft is available after account and conversation checks.
- No database, server API or prompt change. The transport tracks local delivery evidence separately from HTTP error text. ACCESS_NETWORK_STATE observes foreground connectivity transitions. An encrypted v20 draft record carries owner, epoch, conversation, scope, text and retrieval options. Sessions without a composer draft use v19. The prior draft map was in memory only. The refresh HTTP call already checked readiness after writing the pending marker. Updated the phase specification and password guide accordingly.
- A mock 502 readiness response reproduced a stuck credential with exactly one request on the original transport. A lost reply after dispatch correctly blocked a second rotation. Added recovery, TLS, storage failure, stale callbacks, sign-out, wrong identity, offline capture and process restart coverage. Fixed a nullable epoch and a sealed-result cast during compilation. All 142 targeted Android cases passed, as did lint, app and instrumentation builds, Ruff and 14 server session tests. The server probe test verifies unchanged credentials until the one explicit POST.
- 16 server tests skipped without the native database fixture. The emulator launch restriction remains. No physical checks. A process killed during the 300 ms editor debounce can lose the last unsaved change. Only one typed buffer persists separately from the existing pending and voice journals.
- Next checkpoint — 33 C.

### 2026-12-28 — Phase 33 C — Separate local wake cues from server authorization

- The optional offline wake switch is disabled by default and confined to validation builds. The device can give a generic cue while server access is suspended. Returning to verified state requires the same owner, session family, epoch, conversation, scope and arm lease. Stop disables automatic re-arm.
- No server API, schema or prompt changes. The Android app adds one local preference and keeps the lease in memory. Readiness and session checks reuse 33 B. Bounded network backoff, the microphone failure limit and the CPU lease run separately. The host guide documents locked desktops, AC, lids, sleep, readiness and reversible settings. No host setting was changed.
- 107 targeted JVM tests passed for wake authority, maintainer, audio coordination, retries, voice sessions, rotation and chat. Nine focused tests passed after adding a call pause separate from route failures. Debug lint, app and test APK assembly passed both times.
- The existing remote family revocation test requires detection in 40 seconds. Kept the 30-second interval while online. Offline checks back off to ten minutes with network-change recovery. No measured battery or hardware claim. A process death requires a fresh foreground arm. Native speech and instrumented acceptance remain open.
- Next checkpoint — 33 D.

### 2026-12-28 — Phase 33 D — Guard validation builds and record device acceptance gaps

- The seven emulator scripts require explicit virtual serials, a booted emulator and matching validation package metadata and APK manifests. Debug validation APKs and the physical test procedure are ready. The physical gate for hands-free activation remains closed.
- No server, prompt or data change. The emulator scripts had targeted the normal debug package. Added shared preflight and regression checks. The existing pinned public speech cache was checksum-verified in isolation. No model was activated and no app was installed.
- Core and private speech validation packages each passed all 368 JVM tests plus debug lint, application assembly and instrumentation assembly. All eight new script guards first failed and then passed. Verified actual package IDs using aapt2 and rejected the deliberately mismatched validation package. Web contract check, typecheck, lint, 72 tests and build passed. Ruff check and format passed. All 1,405 collected Python cases ran across eight file groups. 770 passed and 635 skipped. The largest skip groups were 552 without a dedicated database URL, 29 without the opt-in PDF fixture image, 21 native PostgreSQL exercises and 6 opt-in local model probes. Other skips include backend-specific locks.
- The execution policy blocked emulator launch. The selected serial was absent, and each of the seven verification scripts stopped at target preflight. No API 26 image was installed. No substitute physical run. VoiceUiHttpTest, AmbientUiHttpTest, DesignGapsUiTest, VoicePermissionDialogTest, SharedWakeSessionHttpTest, force-stop, reboot, denied permissions, lock, text scale and network scenarios still need emulator execution. No battery, audio, hardware or real-network result. The dedicated PostgreSQL runner exited before setup and the Playwright server reported a missing dedicated database. These are environmental restrictions. Do not retry denied actions through a different launcher. Continue independent phases without turning on dependent features.
- Next checkpoint — 34 A.

### 2026-12-28 — Phase 34 A — Pin the offline comparison and separate evidence from certification

- A synthetic comparison checks the loopback port, pinned inventory and corpus, two Calendar passes, 30 hostile receipts, 20 generated cards, cancellation and resource limits. The installed custom comparator differs from the absent official tag.
- No API, schema or model selection change. The protocol and inventories in docs/LOCAL-COMPARISON.md identify the builds. Owner model selection remains pending.
- Initial test collection failed on the missing comparison module. The focused retrieval, documents, quality, extraction, agent and comparison set passed 138 with 80 gated skips, plus 2 new simulated matrix and safety tests. Verified both installed platform manifest hashes and all eight referenced config and layer hashes. Ruff clean.
- Automatic approval review rejected the separate offline Ollama service launch as blocked by policy without further detail. No retry or live inference. Temporary validation model copies removed. Shared GPU, paging, throttling, server queue, actual cancellation, calibrated review and timed workloads remain unmeasured.
- Next checkpoint — 34 B.

### 2026-12-28 — Phase 34 B — Unify local generation residency and reserve idle shutdown safely

- Chat, stream, extraction, consolidation, native agents, Calendar and reflection use the validated keep-alive profile. Structured adapters share the chosen context with the existing 8192-token floor. Embeddings remain independent.
- Configuration only. No HTTP or storage change. The worker gives waiting foreground handoffs priority, reserves all free slots for optional shutdown release and checks the exact loaded model. Android already distinguishes connection, request and offline state.
- Tests first observed all 14 failures for settings, provider and release behavior. Then 164 passed and 28 gated cases skipped including the real loopback cancellation and synthetic digest, background preemption, timeout, provider loss, locking and failure coverage in the selected suite. Ruff clean.
- No generation or unload on any running model. Release is off and only safe for one dedicated worker. An in-progress uninterruptible job can still return busy. The ten-cycle reload, crash recovery and expiry measurements require the blocked isolated benchmark.
- Next checkpoint — 34 C.

### 2026-12-28 — Phase 34 C — Offer an audited she/her AI identity while preserving prior prompts

- Conversation owners can opt into v6 in Android or the API. V6 includes v5 quality ranking, retrieval, eligible tools and AI identity. It retains exact v3–v5 prompt construction, authority, retries and replay. The approved English pack prefers Bella when no voice was chosen.
- Added the optional identity capability, authenticated forward-only identity upgrade and regenerated OpenAPI and web types. Reused PromptChange. Existing prompt columns fit the new version. Explicit voice choice is controller-local. No new grant, automatic playback or persistent voice profile.
- Three new Python cases initially failed and the Kotlin test exposed missing negotiation and selection. A separate failing agent test caught a missing identity policy. All passed after implementation. Phase totals across eight disjoint groups were 806 passed and 639 gated skips of 1,445. Ruff check and format passed on 303 files. Core and private voice validation builds each passed 369 JVM tests, lint, debug and instrumentation APK assembly. Web contract, typecheck, lint, 72 tests and build passed. Five previous private identifiers absent.
- Dedicated PostgreSQL gate could not prepare the database. Browser integration stopped at the dedicated PostgreSQL requirement. The launch denials still prevent isolated emulator, model and PostgreSQL runs. No phone or live service involved. Owner test 4 includes physical voice and headset checks.
- Next checkpoint — 35 A.

### 2026-12-28 — Phase 35 A — Protect individual history records before opt-in goal coaching

- Migration 0023 adds history keys, encrypted records and erasure markers. Single-record deletion, v9 database backups and ledger v2 precede agreement storage. Signed-in owners can review one goal per scope and pause, defer, stop or resume coaching without editing work.
- Corrected the dependency in the plan and README. The new GET/PUT agreement uses epoch, deletion sequence, scope, operation and two revisions. Android uses the encrypted work journal and verifies an exact operation on reconnect. Generated contract and admin types updated. New schema expectations refer to 80 tables and 66 private content tables. A separate regression pins the old 77-table v8 reader.
- Tests initially failed for missing history, settings, acknowledgement, scope exclusivity and Android protocol. Disposable SQLite migration, schema comparison, DPAPI, envelope tampering, atomic erasure, independent key recovery, stale ledger, real failure rollback and earlier history guards passed. Native PostgreSQL DDL compiled. Focused tests passed as listed in STATUS. A dedicated native backup and restore test was collected and skipped. No existing migration changed.
- The denied database launch precludes native migration, row locks and full dump/restore rehearsal. v9 needs a current independent deletion floor from the source instance. File and offline disaster recovery await 36. This is a synthetic-only gate, never personal data readiness.
- Next checkpoint — 35 B.

### 2026-12-28 — Phase 35 B — Reserve and recheck a single removable coaching line per completed reply

- A two-stage companion uses a recent typed turn in the enrolled scope and checks consent again before rendering. Goal text stays outside the model, chat, receipts and speech. Android renders the optional line in the reply bubble and clears it on context loss. Curiosity observes the same reservation.
- Added POST /v1/requests/{request_id}/coaching with reserve and present, exact Android DTOs and generated contracts. Receipt and reservation records use the 0023 history store. Invitations are narrow first-person openings. Both ASR origins remain excluded from this text pilot.
- Reproduced missing endpoint and client support. Tests then covered access, stale revisions and consent, replay, expiry, injection, topic blocks, curiosity in both orders and app backgrounding. Additional tests exposed a contraction parsing error and a stale line after memory was switched off. Both failed opening cases and the specific JVM case passed after fixes.
- A successful present response means the line was authorized, not proof of an impression. No automatic retry after a lost presentation. The native transaction and visual checks still require an isolated service and emulator.
- Next checkpoint — 35 C.

### 2026-12-28 — Phase 35 C — Learn from corrections and honor refusals without editing work

- Owner ratings, explicit progress and corrections bind to one presented offer. Typed refusals take precedence over a model question. Tactical choices use bounded observations and hold poorly timed contexts.
- Added the coaching events POST, feedback references on detail and Android recovery through the existing encrypted work journal. No additional migration.
- Tests first exposed missing endpoints and Kotlin methods. Fixed an import and two failing hold tests. Both pause and later correction preserve the work revision. Counts distinguish helpfulness from progress.
- The most recent 256 active observations are samples. The optional pilot supports exact standalone replies in text only. No success inferred from silence.
- Next checkpoint — 35 D.

### 2026-12-28 — Phase 35 D — Bind coaching deletion to the reviewed inventory and preserve work

- Two-minute deletion previews bind the authenticated owner, goal revisions and exact encrypted record set. Confirmation leaves erasure markers and preserves other history and work.
- Added the two purge routes, a validation-only capability switch and an Android confirmation with encrypted GET-only recovery. The confirmation ID is fenced by one extra tombstone. No additional tables.
- Both new deletion cases failed before implementation. Changed, revoked, stale and expired inputs fail closed. Backgrounding invalidates the phone review. Lost confirmations never resend.
- A later unrelated erasure can prevent sequence reconciliation. The UI then leaves the result unconfirmed. Old archive bytes remain until retirement.
- Next checkpoint — 35 E.

### 2026-12-28 — Phase 35 E — Verify coaching through two sessions and preserve linked reminders

- Two distinct authenticated loopback clients with a synthetic provider exercised the same goal, replay, tactic switch, withdrawal and deletion. A real work edit paused the reminder while feedback and purge preserved it. No owner outcome is inferred.
- Release metadata now tracks head 0023. No package version, schema or API change in this checkpoint. The Android review uses the already observed Work state after lint flagged direct StateFlow.value access.
- Six targeted passes with eight skips include DST, travel, sanitized rollback, revocation and ordinary curiosity. Full collection covered 1,527 cases. The release metadata assertion passed alone after correcting the label. The core lint-only retry and full private speech build passed. No tracked prior identifier matches.
- The native collision test is present but unexecuted. PostgreSQL and browser gates still report the unavailable dedicated server. Further skips include native row locks, isolated PDF manifest and opt-in real agent probes. Android emulator launch remains blocked. The two-week trial and phone checks are pending.
- Next checkpoint — 36 A.

### 2026-12-28 — Phase 36 A — Review, save and recover readable journal files outside chat

- Added an independently opted-in journal with Android entry, local dictation, deterministic cleanup, edit comparisons, file search, deletion, readable ZIP and protected exports. A restart can preview and recover a pending write. No journal body enters chat or the database.
- Documented the three deliveries first. The 0023 encrypted store holds consent, hashes and receipts. Added scope-bound journal routes and Android parsers. The laptop selects the restricted root. Existing Android conversation recovery is untouched.
- Tests reproduced absent capability and missing recovery first. Verified Unicode renames, duplicate IDs, external changes, disk failure, process interruption, stale review, disabled source and separate host permissions in disposable Windows folders. Native fixture variants were gated.
- Swapping a checked file may leave a brief gap before atomic publication. Changed recovery files require manual inspection. Sync and disk encryption cannot be guaranteed. The dedicated Windows owner window follows in 38 D.
- Next checkpoint — 36 B.

### 2026-12-28 — Phase 36 B — Extend owner-encrypted history with separate consent and reviewed object recall

- Added grants with optional deadlines, encrypted reviewed notes, object observations, named people and journal references. Search rechecks the permitted owner, active grants and source revision chain before projecting records.
- Added four scoped history operations, Android Settings controls and reversible capability. The 0023 store holds encrypted observation data and receipts. No provider, Google or sensor ingestion.
- A failed second-scope setup revealed that the test had replaced its key. Reusing the first owner vault with an independent scope demonstrated the intended refusal. Separate loopback sessions exercised withdrawal. Files edited or missing are excluded.
- Candidate pages are bounded, sorted locally and use readable creation metadata. Expiry suppresses use before physical cleanup. The pilot remains disabled pending recovery and device drills.
- Next checkpoint — 36 C.

### 2026-12-28 — Phase 36 C — Fence reviewed history erasures and retry only unchanged managed files

- Reviewed removal includes linked observations and receipts. Exact name matches are only suggestions. Mixed-person files require extra review. Access stops before physical cleanup, and retry refuses a changed file.
- Added erase-preview, erase, cleanup and scoped retry. Active file dependencies block direct file deletion, and a legacy account erase cannot bypass the file review. No new table or owner epoch change for selective erasure.
- New red tests caught missing endpoints, a file bypass and a mixed link in a second index on one file. Corrected dependency expansion before validating explicit selections. Existing security tests and the interrupted retry passed.
- No route feeds private history into durable chat, so unrelated chat and offline displays are excluded explicitly. Archive rotation is a separate operation. Native shared row locks remain unexecuted.
- Next checkpoint — 36 D.

### 2026-12-28 — Phase 36 D — Stream protected managed archives and rehearse selective file recovery

- Managed v10 encrypts database and reviewed journal file chunks, validates key and file coverage, requires a current independent deletion floor, restores only to fresh isolated targets and supports explicit retirement after replacement. Standalone v1–v9 readers remain.
- Integrated the local CLI and host receipt verification, streamed pg_dump and pg_restore and added a gated native Windows recovery case. File recovery uses canonical ID names. No new API or database revision. Updated the operations guide.
- Synthetic SQLite transport recovered an unrelated goal and file after person and dependent removal with a second simulated key vault. Missing ledger, stale deletion sequence, wrong keys, interrupted cleanup, malicious paths, duplicate IDs and corrupt chunks failed safely. Synthetic subprocess tests verified streaming and failures. D8 rejected labeled Compose returns in two screens. Conditional blocks fixed packaging in both variants. No prior identifier matches.
- The dedicated PostgreSQL and browser gates remain inaccessible after the original launch denial. Other skipped checks cover PDF, native locking, isolated platform variants and optional local agents. Simulated recovery is not a second account or native dump. Independent floor freshness requires operator custody. Offline displays and external copies remain outside deletion until checked.
- Next checkpoint — 37 A.

### 2026-12-28 — Phase 37 A — Freeze the audio format and compare local recognizers on paired clips

- Strict v1 PCM vectors were tested before either endpoint or sender. Reviewed vocabulary uses the existing encrypted, erasable scoped history. Laptop recognition is still disabled.
- No migration. The source vocabulary adds explicitly reviewed short terms. The Windows-only CPU environment has a separate complete hash lock to avoid modifying host packages. Docs pin upstream artifacts and licensing evidence.
- Tests failed before the modules existed. The wire checks, scorer, history, contracts, Ruff and corrected Android test filter passed. One initial expected config byte count was wrong. Its content matched the pinned upstream Git blob. See docs/LAPTOP-SPEECH.md for all four CPU results and limits.
- Int8 with hints scored 10% held WER, zero missed names and 3.135 s p95. One inserted tuning name and Zipformer onset losses preclude any production selection. No private clips were read.
- Next checkpoint — 37 B.

### 2026-12-28 — Phase 37 B — Bind reviewed laptop dictation to a private authenticated stream

- Optional Tailscale-only Android input plus a scoped Serve ingress gate, bounded worker, explicit approval into a draft and manual phone fallback. Recording data stays out of SQL and diagnostics.
- Added v1 speech access and stream operations without changing chat lineage or global limits. No schema change. A connection loss surfaces a gap and requires the owner to use the phone mic again.
- Tested ingress denial, session isolation, revocation, stale keys, altered and missing chunks, ten interrupted loopback captures, timeout, bad worker output and cancellation. Contract export passed after retrying an overlapping validation copy. Shared vectors passed on Android after copying the new fixture to the isolated test tree.
- With Windows job limits the first CPU probe timed out in the feature extractor. Limiting math library threads and supervising the whole Windows job made the isolated phrase pass under the original ceiling. Tailscale and real hardware remain untested.
- Next checkpoint — 37 C.

### 2026-12-28 — Phase 37 C — Stream checked public sentences through the isolated Bella worker

- An independent scoped opt-in and per-answer control play validated public sentences. The server rechecks ownership, context, scope and attempt before releasing bounded PCM. The phone rejects stale or duplicate frames and stops when the turn fails or loses focus.
- Added play-access and play behind the Serve-only gate with frame coordinates in binding. No schema change. Positive topic and word lists keep unknown replies on screen. Manual phone playback and existing preferences survive. No automatic private playback is added.
- Synthetic cold Bella output was 92,872 bytes in 2.167 s. Negative tests exposed the continuity and consent wording cases. Both fixed and independently checked. The full run preceded the final bounded scanner and consent label adjustment. Targeted rerun passed 16 cases and Ruff. Both JVM variants, APKs, JS, contract, production build and five-identifier audit passed.
- The full run included 622 no-PG fixture skips, native PG, PDF and local model gates. The dedicated PG check and Playwright setup stopped at unavailable fixture preconditions. Real phone timing, calls and speaker preference are unverified. Do not infer voice quality from generated byte count.
- Next checkpoint — 38 A.

### 2026-12-28 — Phase 38 A — Evaluate wake profiles and temporary personal templates without promoting them

- The private validation build can change one keyword parameter between sessions. Synthetic CPU replay compares four profiles with held-out reporting gates. An offline opt-in trainer fits disposable isolated-phrase templates. No changed production detector or retained enrollment.
- No HTTP or SQL change. Candidate keyword text comes only from a fixed enum and is removed after loading. Validation profile changes require a disarmed listener. Added a compiled instrumented synthetic replay and private trial recipe.
- Original 36/100, short blanks 41/100, lower threshold 56/100, alternate 0/100. All profiles recorded zero false wakes over only 37.79 s. Synthetic temporary fit accepted 4/4 held speeds for the training voice, 0/4 for another voice, and 0/16 near negatives. Per-condition intervals recorded in private voice docs.
- No synthetic candidate satisfies the pilot. Retain the original pending physical evidence. The 33 D emulator gate remains unresolved and live hands-free activation stays off.
- Next checkpoint — 38 B.

### 2026-12-28 — Phase 38 B — Preserve unreviewed provenance through hands-free chat and recovery

- A dedicated one-device wake lease and unreviewed speech route bind identity, scope, device, epoch, engine and exact text. Foreground validation capture requires a separate opt-in. Android labels evidence, polls uncertain submissions and keeps answers on screen. A deliberate review writes a distinct linked note.
- Head 0024 preserves old rows, extends source trust, references endorsements and records nullable spoken bindings. Encryption journal v21 reads prior versions. Recovery accepts heads 0023 and 0024 in v9 and v10. Updated current-head assertions while retaining historical fixtures. No released migrations edited.
- Tests covered synthetic first reservation, replay, wrong owner and session, conflicts, simultaneous wakes, revocation, endorsement, old data upgrade, SQLite copy and PostgreSQL DDL. A red test exposed pinning of a generated answer from the spoken exchange. Both sides are now excluded. Corrected missing UI imports, then moved the toggle out of the composer icon row and rebuilt. Added native managed restore coverage for the next available PostgreSQL gate.
- Isolated PostgreSQL preparation still fails at the connection gate. No native restore or phone result claimed. The lexical command filter is conservative. Genuine runtime activation still depends on 33 D and 38 A. No outside lookup is authorized by this protocol.
- Next checkpoint — 38 C.

### 2026-12-28 — Phase 38 C — Separate encrypted offline questions and foreground timers from chat

- A verified chat can keep an explicit question for up to 24 hours. Edit rotates the ID. After review the client rechecks account, conversation and status, recovers an existing reply or atomically promotes a missing request. Timers run in the open view or use a separately confirmed clock request.
- Encrypted session format v22 adds one device-bound target and draft, preserving previous readers for 1–21. Existing authenticated chat and status APIs only. Added the Android SET_ALARM permission and a narrowly scoped timer query. No background alarm or notification.
- Started with failing tests for the new storage and clock interface. Verified encryption, key and epoch isolation, expiry, time rollback, payload rejection, failed persistence, recovery, timeout, stale edits and duplicate Send using disposable client tests. Checked the Android timer intent documentation.
- Offline access assumes an existing verified session. Cold launch exposes no previous private data before verification. The clock app controls its own UI. A handoff is never presented as proof of completion.
- Next checkpoint — 38 D.

### 2026-12-28 — Phase 38 D — Add a protected Windows owner window and local speech tray

- Desktop HTTPS client continues Android chats, reviews work and journal writes, loads scope preferences and recovers replies with the original ID. Native credential storage and lock protection are separate from the server. Optional local dictation and single-wake mode do not record audio to disk.
- Corrected the archived suggestion to use reviewed Android metadata on Windows. The first full run caught widening of SourceVersionOutput. Restored its exact contract, added a separate SpokenSourceOutput variant to read routes and regenerated OpenAPI and web types. Updated the web decoder to carry the input label and reject unknown labels. No change to the legacy contract test.
- Migrated HTTP fixtures, a withdrawn Tk surface with a synthetic tray, ABI size checks, inert task planning and a separate two-session TCP loopback passed. Initial journal preview mismatch was the file header, then an empty search object was lost by the test transport. Both fixed. PostgreSQL gate failed without a dedicated fixture, as did browser startup. Initial web types and build failed, then the new decoder case, changed lint, typecheck, contracts and build passed. Full Python skips cover PostgreSQL, opt-in PDF image and real agent paths. Privacy sweep found no previous identifiers.
- The synthetic pack missed word onsets even in 20 ms blocks. A second paired probe got 0/3 target words via Zipformer and 3/3 with optional reviewed Whisper. This is not field accuracy. Wake trials varied. The signed-in desktop UI has bounded first-page views. No live credentials, installed task or real microphone tested.
- Next checkpoint — 39 A.

### 2026-12-29 — Phase 39 A — Review foreground Health Connect pages and reconcile protected observations

- Separate source/package permissions guard sleep sessions, steps and heart-rate means. Android 14+ pages and per-source change cursors use a seven-day foreground read. Owner-selected readings, corrections and erasure stay separate from automatic collection and from goal claims.
- Added observations v1 access, sync, timeline and review on encrypted 0024 records, with commit-bound cursors, collision checks and an explicit reviewed backfill after erasure. No schema or public metrics change. Corrected the assumption that watch data has a guaranteed delivery time. Added the platform rationale activity.
- Tested consent, epoch, authorization, source changes, denied permissions, overlapping samples, correction, no partial acknowledgement and selective omission. A restored older snapshot lost the deleted reading, quarantined its survivor and left the source off. Fixed Kotlin callback parameter ordering. Checked the platform API against Android 36 signatures and official Samsung and Android documents.
- No access to a watch, Health Connect store or phone. Older platform adapters, extended reads and background collection are absent. Missing records after a lost change token need review. Step overlap uses a conservative lower estimate.
- Next checkpoint — 39 B.

### 2026-12-29 — Phase 39 B — Measure foreground playback and reconcile reviewed fixtures

- A foreground local player measures only active intervals. A separate invented archive preview drops unrelated fields. The encrypted timeline distinguishes exact matches from ambiguous overlaps and allows label correction and deletion.
- Extended observations for the single in-app player. The owned MediaSession avoids broad notification access. No other provider, personal files or third-party media are read. No schema change.
- Two missing behaviors reproduced on SQLite before implementation. Rechecked access, duration, overlap, replay, deletion and existing history protections. JVM tests cover discontinuities, source isolation, clearing and archive minimization.
- Foreground only. Incomplete overlap groups are conservative lower bounds. Device routing and actual elapsed error still need measurement.
- Next checkpoint — 39 C.

### 2026-12-29 — Phase 39 C — Keep owner-started bedtime transient and screen only

- The optional bedtime surface uses an owner statement, selected goal or fresh sleep interval and can offer a short wind-down. Listen and quiet modes suppress advice. Only the owner's words can move into a separately reviewed journal draft.
- Added the independent ada-bedtime-v1 capability and authenticated scoped POST. Uses the existing current owner, goal and opt-in history checks. No writes, schedule triggers, inference, migration or background audio.
- Three focused SQLite cases passed and three PostgreSQL fixtures skipped. Fixed a Kotlin request serialization compile failure and passed four focused JVM cases. Separate real HTTP loopback with native Windows protection, two synthetic logins, a sleep interval and an overlapping archive pair passed. Checked no-store headers and absence of the ephemeral report canary in the disposable database. Full suites passed where available. No known private identifiers matched.
- The dedicated PostgreSQL gate refused to prepare a database and Playwright stopped at its corresponding preflight. The full skip list also includes the optional PDF image and live agent probes. No real device or carrier measurements.
- Next checkpoint — 40 A.

### 2026-12-29 — Phase 40 A — Freeze owner authority before consulting connected sources

- Added opt-in Calendar grant checks, bounded date and query authority, deterministic paging and content-free receipts. Terminal data-bearing results now end tool access.
- Recorded request, challenge and operation fields in the phase file. Corrected 40, 42 and 45 to allow one narrow spoken confirmation after tap support in Phase 40. Sending, file changes and deletion remain tap-only. Uses the shared encrypted history without a migration.
- A hostile result reproduced a second terminal call before the fix. Synthetic same-source and cross-source lookups now stop. A test initially used revision zero for a stale revision. Verified zero separately as invalid input and a different positive revision as stale. The 28 historical evaluator fixtures remain unchanged.
- Read-only protocol verified against invented fixtures. Live provider, PostgreSQL concurrency and emulator validation remain unavailable.
- Next checkpoint — 40 B.

### 2026-12-29 — Phase 40 B — Bind Workspace credentials and one-time provider approval to the owner

- Added separate Windows enrollment, identity verification on refresh, local disconnect and a stateless Workspace transport. Rejects unsupported versions, overbroad tokens and mismatched continuation state.
- The original two-scope validator is unchanged. Legacy and scoped enrollment share only the desktop PKCE exchange. The new transport requests the documented 2026-07-28 version and refuses incompatible discovery or headers. No API shape or database change.
- MockTransport and actual loopback PKCE callbacks covered enrollment, changed subject, expired session, malformed or oversized response, quota, approval alterations, duplicate responses, disconnect and failed revocation. Synthetic DPAPI round trip on Windows passed. Reviewed the official configuration, identity, form and pricing references linked in Google Calendar documentation.
- An actual Google connection cannot be certified in this run. The new transport is off without separate settings and credentials. No live endpoint was called.
- Next checkpoint — 40 C.

### 2026-12-29 — Phase 40 C — Deliver single-use Calendar cards outside durable chat

- Added the optional connected interface, private typed and local voice date controls on Android and Windows, separate Google decision buttons and pre-reservation routing for recognizable private requests. Inline responses are discarded on delivery.
- Implemented direct read, volatile status, dismissal, provider challenge and one-use event stream. Clarified inline and streamed delivery and immediate expiry after consumption. No migrations. No credential, query, provider content or prompt saved to recover the result.
- Synthetic Google and real loopback HTTP checked account, permission, expiry, duplicate, disconnect, challenge, quota, stream and revoke behavior. Scanned an in-memory SQLite backup including trace tables for text and hex canaries. Desktop vault unchanged. Added a short and long voice original-transcript gate.
- Only specific English cues trigger the ordinary-chat hint. The separate no-save surface is required for arbitrary private text. The Windows UI and real routing are not physically certified.
- Next checkpoint — 40 D.

### 2026-12-29 — Phase 40 D — Require one live preview for owner-only Calendar creation

- An accepted owner read and a matching, separately granted Calendar write now allow one exact, one-minute preview. Tap confirmation and optional dedicated yes consume the same preview. Any unverified effect stays unknown. Defaults remain off.
- Extended connected capabilities and temporary card routes on Android, Windows and the API. No persistent event text or schema change. Confirmations recheck session, revision, device, foreground, lock and active preview. Google approval is separate.
- Added tap tests first. Fixed read acceptance using the grant tuple, then Kotlin nullable handling. Added simultaneous spoken confirmations, device and changed-account refusals, uncertain effects and hostile attendee tests. Real HTTP with synthetic providers and four withdrawn Tk configurations checked. A first synthetic audio run used the prior isolated copy. In the synchronized copy manual Whisper accepted one of one and zero of seven alternatives. The streaming decoder missed the positive, with five unavailable. Full checks above exclude native PostgreSQL, isolated PDF and opt-in real agent fixtures.
- No real account, hardware, notification delivery or authentication by sound was tested. The server depends on honest client reports of lock and foreground state. Keep voice off until calibrated.
- Next checkpoint — 41 A.

### 2026-12-29 — Phase 41 A — Share manual modes and veto unsafe outreach

- Added capability-gated owner-wide modes, compare-and-replace controls and a short session-bound private-space lease. Both clients display selection and hold speech on uncertainty. Windows remains quiet.
- Documented exact Phase 41 contracts before code. Reused encrypted history in 0024, with permission reset after restore. Home is never itself evidence of privacy. See docs/OUTREACH.md.
- A red missing-service test preceded the access path. Tested replay, competing revisions, epoch, changed zone, stale presence, guest, lock, focus, explicit pause, shared-room veto across two password sessions and Android local state. Three SQLite checks and one JVM check passed alongside OpenAPI generation and web contract comparison.
- No emitter in this checkpoint. One process coordinates ephemeral leases. Private presence needs client evidence. An offline local choice cannot inform other devices until reconnect.
- Next checkpoint — 41 B.

### 2026-12-29 — Phase 41 B — Claim one eligible inbox item across sessions

- The durable inbox references approved recent reminders without copying payloads. Android and Windows can inspect topics, defer through local midnight, stop and resume. A server-held five-second lease is spent before one delivery.
- Added encrypted items, claims, topic receipts, a shared guard and one silent fault diagnostic, with no new database objects. Added capability reporting for the disabled notice switch. Delivery paths have no model authority.
- Started with a failing claim test. Checked two competing clients, revoked schedule item, held guest, stale lease, restart after lost acknowledgement, 23 and 25 hour days, public and work restrictions, retry loop, faulty duplicate producer, fifth-in-ten pause and seven spaced prompts in one day. Two Kotlin checks passed. Built controls in withdrawn Tk with fake tray.
- Only the server can propose changes. The first producer uses Phase 27 scheduled reminders, with approved task and goal links. Maximum active display is 100. No live background or notification tests.
- Next checkpoint — 41 C.

### 2026-12-29 — Phase 41 C — Gate quiet Android delivery and short private openers

- Added generic, local-only expiring notices and a separately approved neutral opener. Android notification deployment, owner and device settings all default off. No microphone starts. Sensitive details remain in the authenticated app.
- Used the Phase 41 B claim and delivery contracts, protected JobScheduler extras, the current password rotation coordinator and the existing offline audio adapter. No new permission beyond the existing manifest. See docs/OUTREACH.md for linked Android platform limits.
- DeliveryTest covers refused or expired opportunities, permission or route loss at each dispatch boundary, wrong response ID, delay, fixed payload and no cross-channel fallback. After a Kotlin delegated-property compilation failure, used stable local values. Two delivery and two mode cases, lint and debug assembly passed.
- No live notice, physical speech, Doze, call, idle battery or emulator certification. Android 13 or newer and a single verified headset are required for the opener. Job checks can be delayed and must be enabled again after reboot.
- Next checkpoint — 41 D.

### 2026-12-29 — Phase 41 D — Review explicit promises through a source-bound work preview

- Added an English explicit-commitment review for completed owner messages. The phone offers an editable task or goal, Windows can review the latest message and neither creates anything before the exact work confirmation. Reminder scheduling remains independent.
- The phase now names the scoped lookup and immutable source pin. Existing origin_request_id means an assistant reply, so the owner promise uses its original pin and a stable, per-source work item key. No separate stored proposal. Updated the owner checklist and architecture.
- Began with a failing detector test. Three focused server cases and PromiseTest passed. A real loopback confirmed a promise without a reminder. A probe with a candidate older than consent held as designed. After aligning its clock, two real sessions rejected a stolen delivery and permitted one use. Both Android variants and web passed. Full Python found two simultaneous SQLite writes both succeeding despite the earlier focused pass. SQLite ignores FOR UPDATE, so begin the existing work save with an immediate transaction on SQLite only. Rerunning the sole failure passed. Twelve additional synchronized two-login trials each produced one 200 and one 409 at revision one.
- This recognizer misses indirect commitments. Device behavior, native PostgreSQL locking, isolated PDF and optional real-model tests remain unverified. Browser integration requires dedicated PostgreSQL.
- Next checkpoint — 42 A.

### 2026-12-29 — Phase 42 A — Restrict desktop requests to an enrolled owner and a finite grammar

- Added a disabled-by-default station protocol, dedicated owner authority, a short desktop lease, explicit revocation and encrypted opaque receipts. Only the three read actions are eligible here. Closed path validation precedes any filesystem access.
- Specified the Phase 42 message, error and test contracts first. One worker keeps grants and input transient. No administrator, legacy login, agent tool or arbitrary operation enters the authority path. Existing 0024 history carries receipts.
- A red policy test preceded implementation. Tested invalid paths, reserved Windows devices, file streams, unsupported actions, wrong owner, stale epoch and lease, grant rotation, duplicate requests and revocation. Rechecked the owner case after changing the expiry timer to hold only a weak reference.
- This checkpoint classifies and reserves. No filesystem or launcher runs yet. See docs/WINDOWS-ACTIONS.md.
- Next checkpoint — 42 B.

### 2026-12-29 — Phase 42 B — Read a selected NTFS folder through an interactive helper

- Windows can now enroll a local folder and return brief extracts or matching names. One checked desktop pulls requests over the authenticated owner client. Android displays plain text once with a cancellation and revocation control.
- The helper shares only the closed grammar with the service. Each source and helper login is revalidated. Pending text is volatile. Only the requester gets a result. A crash or missing grant yields an opaque unknown receipt. No network call takes place under a database transaction.
- Started with a failing helper test. Synthetic NTFS fixtures covered a hard link, junction, extra stream, oversized target, changed folder, case mismatch, protected name and invalid encodings. Redacted receipt, dismissed and expired requests, helper substitution, simultaneous login separation, a real loopback with two logins, an inert Tk panel and Android scope and expiry checks passed.
- Summary is a three-sentence local extract. The owner must choose a safe folder. The display and interactive privilege checks still need real validation. See docs/WINDOWS-ACTIONS.md.
- Next checkpoint — 42 C.

### 2026-12-29 — Phase 42 C — Spend a bound desktop preview once before a visible effect

- Added a fixed calculator launcher, inert viewer and scratch workspace with no code execution or save. Workspace needs a fresh tap. The desktop checks the version twice and spends an authenticated one-time permit before display. Uncertain outcomes cannot be replayed.
- Extended the phase contract with a selected folder label and a last-moment check. Encrypted receipts track state only. Relative inputs and inspected snapshots stay transient. No general script, external viewer, startup task or account change.
- A failing preview test preceded approval. Simultaneous decisions led to one approval. Tested foreground loss, another session, spoken input rejection, changed file and grant, expiry, restart, lock and one-use final dispatch. A two-login HTTP fixture declined one workspace and accepted another with a simulated renderer. A substituted view failed. Built and cleared two withdrawn Tk views with no real application launch.
- The fixed application is checked against its enrolled system executable. This cannot attest installation integrity or prove the OS displayed the application. Only a scratch workspace is supported. Check the selected folder and the real display with the isolated build.
- Next checkpoint — 42 D.

### 2026-12-29 — Phase 42 D — Register a pinned local MCP text measurement tool

- Added a separately disabled MCP extension measuring an approved text buffer inside the desktop helper. The server rechecks the enrollment and live switch before disclosure.
- Pinned protocol, tool and exact schemas. Only two locally verified integer counts can return. No change to the database. See docs/WINDOWS-ACTIONS.md.
- Missing extension reproduced first. Then 13 synthetic checks passed and one PostgreSQL case skipped. Real Windows loopback with the enrolled helper and emergency disable passed. Full Python 1013 passed and 774 skipped across eight shards balanced using Phase 40 timings. Both Android profiles 411 passes with lint and APKs. Web 73 passed plus build, types, contracts and lint. Ruff clean. No identifier hits.
- Trusted in-process extension only. Deadline checks surround calls and cannot preempt untrusted binaries. Native database gate unavailable, browser requires it and emulator launch remains denied.
- Next checkpoint — 43 A.

### 2026-12-29 — Phase 43 A — Reschedule one owned event with a provider version check

- Android now previews a reschedule with conflict checks and a separate, off-by-default enrollment after verified creation. A tap spends the operation once. Unknown outcomes require manual reconciliation.
- MCP update lacks If-Match. Corrected the plan to use the separately granted Calendar REST conditional PATCH with sendUpdates=none. Kept unsupported operations manual. Opaque owner interlock and creation proof on 0024. See docs/GOOGLE-CALENDAR.md.
- Red absent setting, then 12 passes and 12 skips with a wrong-owner status failure. Reordered preview scope and confirmation lookup before interactive checks. Failed case passed, one skip. Real loopback double tap passed, one skip. JVM 3 checks, Ruff and OpenAPI web comparison clean.
- Only invented calendars. Another conflict can appear after the final check. Unknown replies stay held. No actual sign-in or phone test.
- Next checkpoint — 43 B.

### 2026-12-29 — Phase 43 B — Read scoped Gmail extracts without keeping mail

- A Gmail-only desktop enrollment and Android temporary screen support typed or opt-in spoken subject queries. A fixed local sentence ranker produces attributed extracts. No new model or durable mail.
- Reused the connected grant, receipt and Google approval flow with a separate permission and capability. Frozen subject, date and inbox restrict message selection. See docs/GOOGLE-CALENDAR.md.
- Reproduced absent gmail permission. Ten focused tests passed and three PostgreSQL variants skipped. Real loopback and synthetic provider. Rechecked immediate challenge erasure after revocation, one pass and one skip. Three Android JVM passes, contract generation and Ruff clean.
- No real OAuth. Epoch query syntax, returned fields and account restrictions require validation. Shared upstream consent may fail on later refresh. Excerpts can omit context.
- Next checkpoint — 43 C.

### 2026-12-29 — Phase 43 C — Compare local project samples with optional public GitHub activity

- Added separately enrolled local and optional public comparison actions using a closed Windows metadata reader. A reviewed aggregate can be saved, searched and erased through Private history.
- Expanded the station action set and history source/erase enums on 0024. The desktop holds the selected author mapping. Read only one public repository without credentials. No inference from inactivity.
- Absent adapter reproduced first. Then 16 focused passes and 10 skips, extra simulated quota, redirect, delayed and oversized page check passed. A Git-created repository on NTFS passed through two owner sessions on real HTTP. Five JVM passes. Ruff, generated client and privacy scan clean.
- Supports bounded loose Git objects and partial index status. No private GitHub or sign-in. Rebase matching is approximate, event and page coverage incomplete. Reviewed seven-day samples overlap.
- Next checkpoint — 43 D.

### 2026-12-29 — Phase 43 D — Require a separate permission and a single conditional delete

- Deletion stays off without its own deployment switch, fresh grant and successful move evidence. Only a complete private event is eligible. A single tap, fresh ownership check and If-Match are mandatory.
- Added calendar_delete access linked to the move credential. Require 204 for deletion. Reused the interlock for uncertainty and denied unrecognized fields. No extra OAuth scope or migration.
- Absent access route reproduced first. Three deletion tests passed, three skipped. JVM review test passed. Phase Python 1030 passes, 787 skips. After that snapshot a separate regression reproduced event identifiers in httpx INFO logging. Applied the existing per-thread provider log filter, checked Ruff and reran the failing test successfully. Both Android profiles 414 passes plus lint and APK builds. Web 73 passed with typecheck, build, lint and contract check.
- Disposable providers only. PostgreSQL validation unavailable, so browser blocked. No actual deletion, phone or emulator checks. See phone test 23.
- Next checkpoint — 44 A.

### 2026-12-29 — Phase 44 A — Keep named places local and expire automatic mode signals

- Android now has an encrypted voluntary place book, reviewed arrivals and a foreground two-signal mode estimator. Short authenticated hints reach the shared mode display. Manual controls remain authoritative.
- Added optional outreach_context and context route with replay and expiry checks on 0024. Encrypted Android v23 only for a place book. Locations and network identifiers stay off the server.
- Absent capability reproduced. Four Python passes and four skips plus a two-session HTTP conflict, logout and replay pass with one skip. JVM 37 passed covering storage and signals. Final dock and edit recheck 3 passed. Ruff and web contracts clean.
- Location processing cannot be verified as device-only. No live GPS, map service or background sampling. Synthetic drift and overlap only. Manual arrival plus verified Wi-Fi or desk mode is the usable alternative. Keep deployment off pending phone review.
- Next checkpoint — 44 B.

### 2026-12-29 — Phase 44 B — Keep arrival assistance in the private phone inbox

- A manual visit can surface one local suggestion or the next reviewed item. Dismiss, completion or exit ends it. ADA never infers a purchase, exercise session or medical situation.
- Added place_inbox eligibility to Panel. Keep the visit ID, lists and sensitive-place opt-in on the phone. Recheck the live actor, holds, mode, quiet hours and acknowledgment.
- Missing eligibility reproduced. One API pass and one PostgreSQL skip. Android place and mode tests passed with four more place checks after tightening response freshness. Ruff and contracts clean.
- Foreground private inbox only, no system alert or location acquisition. Real-device checks pending.
- Next checkpoint — 44 C.

### 2026-12-29 — Phase 44 C — Hold ADA outreach during focus and offer local player choices

- Focus has a shared end time, waiting list and release summary. Only a separately chosen due-reminder notice can qualify during a hold. A local desktop opt-in can suggest focus. Android offers explicit activity choices and a local title-only player handoff.
- Focus updates the existing owner mode record. Exposed focus_until, focus_due and focus_suggestion. No OS suppression or remote media provider. See docs/OUTREACH.md and docs/OBSERVATIONS.md.
- Missing capability reproduced. Ten Python passes with nine skips, then three additional passes with two skips for the scheduled exception, desktop client and hidden Tk. Real HTTP cross-session hold and release passed. Seven JVM passes, Ruff and generated web contracts clean.
- No actual foreground monitoring, phone audio or operating-system policy changes during validation. Two silent synthetic samples only. End-of-phase checks follow the excluded study boundary.
- Next checkpoint — 44 D.

### 2026-12-29 — Phase 44 D — Keep the background silence study excluded

- The optional monitoring study remains excluded per CODEX-RUN. No microphone sampling or trigger added.
- No endpoint, model, permission or history record. Verified no manifest diff and no new ambient sampling code in the phase.
- All eight Python groups ran, balanced by prior file timings without changing collection. PostgreSQL, PDF and real provider checks skipped where unavailable. Both debug profiles built, JVM tests and lint passed. Web suite green except browser preflight. No prior private identifiers matched.
- No device sampling. Database and emulator gates unchanged. Tests 24–26 apply only to A through C.
- Next checkpoint — 45 A.

### 2026-12-29 — Phase 45 A — Measure deliberate voice similarity without granting authority

- Interactive enrollment, reset and comparison use a separate OS check, trusted speech ingress and encrypted local measurements. Near replay can match. The protected profile requires Calendar tap.
- Added ada-personal-v1. A named embedding package was absent. Used a local fixed band baseline without new downloads, logged the failure in PERSONAL.md and kept speech unavailable.
- Red tests first. 10 passed and one failed on the assumed deletion count. Erasure includes five receipts, so the rerun now rejects stale 1 and confirms fresh 6. Both new signal tests and two existing Android checks passed. Loopback confirmed sealed enrollment and independent read.
- One near replay resembled the original. Synthetic comparison only, no liveness or target accuracy claims. Emulator and PostgreSQL unavailable.
- Next checkpoint — 45 B.

### 2026-12-29 — Phase 45 B — Add reviewed energy reports and separately gated acoustic estimates

- Independent switches for self-report and reviewed experimental voice signals. Short private prompts and 28-day counts are recalculated after corrections.
- Two additional channels on ada-personal-v1. Energy entries store enough to recalculate estimates on demand rather than preserving stale guesses after erasure. No new migration. SQLite reserves a writer for Personal just before checking the owner.
- Both new cases failed before implementation. Concurrent corrections, consent, baseline, clock advancement and revocation passed. Checked 180 Hz generated frames, paused and silent inputs. Separate authenticated HTTP sessions observed the updated total.
- Pilot only. No background monitoring, diagnosis, chat intervention or calibrated improvement. Physical and multi-week validation pending.
- Next checkpoint — 45 C.

### 2026-12-29 — Phase 45 C — Protect short future messages and validate synthetic resting sessions

- Reviewed two-second clips project opaque time-limited invitations. Direct watch input remains off. A synthetic resting-window reducer stops on lost permission, link or quality.
- Extended personal and Phase 41 future scheduling. No migration. Bound the recording length to fit a single encrypted envelope. No unattended playback. No live SDK or direct watch connection. Checked Samsung and Android requirements in PERSONAL.md.
- Failed before code. Nine focused Python passes including an old-archive erasure drill, nine native skips. Five JVM passes with lint and APK. The first loopback used mismatched policy and reminder clocks. Aligned them before consent and passed playback, invitation and removal. Fixed a response UUID serialization warning before full checks. Prior identifiers scan clean.
- Private speech, guest arrival, route loss and real watch signals remain device checks. The running service and real phone were untouched. Full checks have the previously recorded isolated provider, PDF, PostgreSQL and browser limitations.
- Next checkpoint — 46 A.

### 2026-12-29 — Phase 46 A — Pin practice to active excerpts and space owner-rated recall

- Explicit card creation on Android, practice and evidence on both clients. A specific typed study break can offer one gated question. Progress and retirement remain owner-controlled.
- ada-study-v1 uses current DocumentChunk and authenticated encrypted history. Factored reusable receipt and erase helpers into ReviewedSources without changing existing records. Kept OCR and quotas intact.
- Red cases for access, stale publication, wrong key, timing, mode and desktop controls. Tested both selected clients through loopback with invented arithmetic and a Unicode span. Confirmed that the second client sees the change.
- Only simple literal arithmetic is compared. The owner reviews free text. Physical checks remain separate from JVM evidence.
- Next checkpoint — 46 B.

### 2026-12-29 — Phase 46 B — Bound local debugging to deliberate short selections

- Local pinned snippets, guided questions and listen-only control. Windows optionally rechecks the same selected file before continuing. No code enters a server request.
- GET selection checks active owner scope and epoch for 15 seconds. Session expires after five minutes. Kept approved phone snapshots separate from Windows handle reads and remote station permissions.
- Red access and selection tests preceded code. Real NTFS fixture confirmed changed content invalidates the range. Resolved the Kotlin controller name collision and reran the failed JVM task successfully. Verified two isolated sessions, a pinned bug, next question and Stop with withdrawn Tk.
- Manual snapshots cannot observe external saves. The conservative input filter cannot guarantee pasted text contains no secrets. Real lock, IME and display checks remain pending.
- Next checkpoint — 46 C.

### 2026-12-29 — Phase 46 C — Challenge one decision with exact dated owner passages

- One-decision structured counterarguments with optional current typed evidence, opposing context, time zone, exact range and disputed-message exclusion. No stored decision or generated quote.
- ada-debate-v1 validates current scope, event identity, origin, timestamp, hash and span on every open. Encrypted exclusion is separate from immutable chat evidence. Invalid study zones now fail with a public 422.
- Two red owner-boundary tests preceded code. Six targeted Python passes, six native skips. Study JVM checks and actual two-session HTTP passage, challenge and withdrawal passed. Full run clean where available, identifier scan zero matches.
- Current typed conversation and bounded excerpts only. No unsupported inference. Skipped dedicated PG, PDF and local real-model probes. Browser requires PG. Emulator permission unavailable.
- Next checkpoint — 47 A.

### 2026-12-29 — Phase 47 A — Exercise synthetic vision cases and retain the model gate

- Added a pinned, synthetic illustrated vision benchmark with separate evidence, location, text and uncertainty scores. No certified image inference.
- No application API or new data. Retained the exclusive Phase 34 pin and resource limits. Checked official Ollama documentation. Existing projection and local package metadata are distinct from actual generation.
- A failing collection preceded the harness. All 20 comparison checks passed after implementation, including a fake transport, injected actions and malformed labels. No measured model results.
- No new attempt to start the denied provider. Independent capture, bounded decoding and manual notes can proceed without an approved model.
- Next checkpoint — 47 B.

### 2026-12-29 — Phase 47 B — Review one frame and inspect only bounded pixels

- CameraX preview, crop, mask, retake and deliberate submission. Windows accepts a selected small PNG. Both send a metadata-free reviewed frame to a single-use checker. No object model active.
- ada-frame-v1 adds open, frame and cancel with no table. AndroidX camera 1.5.3 pinned and locked. The picker alone cannot verify arbitrary window contents, so used the plan’s reviewed manual Windows input.
- Failed before server and desktop implementation. Tested hostile PNG chunks, changed digest, second device, replay, cancellation during processing, malformed results and fixture database absence. Real HTTP passed with a synthetic injected label and a withdrawn Tk preview. Camera build and lint passed.
- No live capture, optional projection or inference. The local feature reports only color and contrast and explicitly qualifies its limits. Native device verification remains outstanding.
- Next checkpoint — 47 C.

### 2026-12-29 — Phase 47 C — Remember reviewed sightings and distinguish ambiguous labels

- Private history returns a qualified last observation, asks which label or time and supports new corrections and Found it. Camera notes have an independent opt-in encrypted center sample. No inference or automatic storage.
- Extended history v1 additively with /objects/find and /objects/{record_id}/crop, separate session and crop consent, preserved old receipt bindings. Reused linked erasure and archive ledger. The model cannot reliably propose a landmark until 47 A passes.
- Two new SQLite tests failed first. Ten focused passes and ten gated skips. Final phase checks covered 1881 collected Python tests, 432 JVM cases in each configuration and 73 web tests. Ruff, OpenAPI, TypeScript, web build, Android lint, app and test APKs passed. No known prior private identifier in the tracked scan.
- Search requires a unique latest match in at most 512 observations. Replace with text and review removal to discard an attached sample. PostgreSQL preflight and browser dependency blocked by the denied dedicated service. Physical controls and emulator unverified.
- Next checkpoint — 48 A.

### 2026-12-29 — Phase 48 A — Prepare a meeting from one selected identity and reviewed notes

- Optional foreground selection by alias or name on both clients. The profile includes one confirmed conversation and outstanding commitments. Review before saving a linked conversation, opening a commitment or resolving one.
- Added ada-life-v1 access, meeting and optional typed history fields using encrypted records with existing erasure. No Calendar matching or unsolicited lookups. Independent future invitations still use the Phase 45 route. No automatic playback, clip links or embeddings.
- Both first meeting cases failed before the implementation. Focused SQLite, clips, erasure, one Android case and real TCP Windows selection using a second signed-in writer passed. Also rechecked after including the life grant on typed note writes.
- Requires private history, private reviews and relevant source permissions. Delete unlinked names and unrelated recordings separately. No physical sign-off.
- Next checkpoint — 48 B.

### 2026-12-29 — Phase 48 B — Compare local days using current scoped evidence and direct ratings

- Opt-in life search uses an explicit source set, inclusive IANA dates, literal search and optional owner feeling rating. Day cards retain origin information, stable identifiers, coverage, missing days and conflicting ratings. Changes invalidate later pages.
- No model or semantic index. Added optional feeling on personal reports and life/search. Preserved old receipt bindings. Selected Work and scheduling use current direct rows. No imported messages, inferred mood or Google data.
- Two new cases failed first. Focused SQLite checks cover conflicting and missing reports, leap date, spring transition, exclusion and revocation. JVM binding checked. Two independent authenticated loopback sessions shared a comparison across people and reviewed notes.
- Bounded scan and excerpt lengths are explicit in docs/LIFE.md. An end day groups a sleep interval without inferring wake time. Sensor and test-player records remain optional.
- Next checkpoint — 48 C.

### 2026-12-29 — Phase 48 C — Regenerate verified recaps and preview exact readable exports

- Weekly, calendar-month and annual drafts derive from scoped records, show gaps and dated source links, and support exclusions, fresh verification, removal and separate reviewed export. Reopening a changed selection fails closed.
- Sealed report definitions retain a digest and links rather than duplicating private prose. The existing deletion preview recognizes reports. Added life/recap, reports and explicit export endpoints. No model-generated claims. The Windows viewer is read-only.
- First two weekly tests failed before implementation then passed. Added a partial leap year and local-player revocation. Corrected the synthetic local player to omit its disallowed cursor. All four passed with the extended periods. Verified two sessions via loopback with an encrypted report. Android build, lint, targeted tests and contract generation passed.
- Omissions bounded at 64, scope checks per docs/LIFE.md. Readable exports remain independent copies. Changes to a sensor or work source invalidate the saved definition and the owner can erase it. No external provider or physical device used.
- Next checkpoint — 48 D.

### 2026-12-29 — Phase 48 D — Compare recorded days and keep an owner-controlled experiment log

- Opt-in comparison shows the supplied threshold, day group, raw pairs, holes and uncertainty. Accept, correct, stop and erase individual trials explicitly. No automatic intervention, settings, reminders or goal changes.
- Added pattern and trials under life. Used encrypted trial_record and existing receipts, reviewed trial erasure and ambiguous person matching. Android supports explicit changes, Windows read-only. No schema upgrade.
- First two SQLite tests failed before implementation. Six focused passes with six gated skips cover concurrent conflicting edits, replay, adverse and missing outcomes, withdrawal and erasure. Authenticated HTTP over two sessions passed with a synthetic trial. Full checks collected 1901 cases across eight shards. Web lint passed. Known private identifier scan found no matches.
- The database and browser preflights remain blocked by the denied PostgreSQL launch. No emulator, independent recovery, real calendar, watch data or clinical conclusion. Day grouping is intentionally descriptive.
- Next checkpoint — 49 A.

### 2026-12-29 — Phase 49 A — Inventory locked components and record distribution holds

- Created a private distribution review and offline lock coverage check. Corrected the Android journal maximum in release inventory from 22 to 23 and made TLS documentation paths portable. No version bump, license choice or publishing.
- No route or migration. Each exact lock coordinate has a claimed license with unresolved binary review held. 76 Maven claims come from parent POMs. The isolated validation AAR and APK carry four speech libraries that remain restricted.
- Pre-correction tracked audit covered 1107 files and 3069 historical blobs. Prior identifiers appear in history and the tag, absent from the current tree. Two documents had profile-path examples. One private key marker was an incomplete refusal fixture. No known provider token pattern found. Inventory drift, release status, license field, missing entries and version metadata checked.
- Pattern scanning cannot certify a clean release. No real values, account details, private paths or tag rewrites recorded. No distribution decision. Recheck rights against actual packages. No artifacts staged.
- Next checkpoint — 49 B.

### 2026-12-29 — Phase 49 B — Rehearse clean local setup and document the operator model gate

- Documented isolated source setup, authentication, origin and validation APK checks, upgrade, recovery and offboarding. Operator-only model worksheet records the no-winner result. Marked the older installation guide as historical.
- Documentation only. No new adapter, selector, model pull, API or database change. Test provider remains explicit. No active service was started or changed.
- Materialized a fresh tracked checkout, new Python 3.12.10 environment and 43 applicable locked wheels on Windows 10.0.26300. Doctor, migrations and health passed. Unauthenticated access rejected, synthetic bootstrap token stayed in memory, authorized capabilities confirmed. Removed the bootstrap database. Checked 24 local links and 11 config fields. PostgreSQL 18.6 client, Java 21.0.12.1, Node 24.12.0 and npm 11.6.2 identified.
- The same Windows account ran these checks. Browser integration, interactive password entry, emulator forwarding and physical checks were not run. A shell worksheet cannot qualify an installed model.
- Next checkpoint — 49 C.

### 2026-12-29 — Phase 49 C — Rehearse a synthetic owner journey and document release boundaries

- Added a fixture-only tour with guarded egress, two throwaway databases, goal feedback, refusal, exact evidence, mock Calendar, timeout recovery, Public mode, off switch and ledger-based removal. Linked compatibility, contribution, security, opt-in and commercial review. Fixed the Android guide's archived phase link.
- No production API, schema, model setting or license change. Synthetic browser exchange avoids OAuth callback sockets. The Python guard detects DNS and connections except the Windows asyncio socket pair. No inference or live credential.
- The initial test failed before implementation. Windows socket-pair creation and later a mock browser callback exposed two isolation issues. The guarded clean retest passed and removed its temporary state. Checked 1225 local links and 11 documented setting names. Full pytest 1080 passed, 825 gated skips. Ruff, format, 436 JVM cases in each variant, APKs, lint, web contracts, types, lint, 73 tests and build passed.
- Automatic approval review denied cleanup of one interrupted synthetic folder under a policy block. No retry. PostgreSQL and browser preflight unavailable. No independent account, hardware, real provider or publication claim.
- Next checkpoint — 50 A.

### 2026-12-29 — Phase 50 A — Simulate one local swivel with expiring operator commands

- Standalone Tk simulator starts disabled. Arm creates an ephemeral process capability. Integer direction, deadlines and sequential packets bound a single axis. Stop, ambiguity and hiding the window hold position.
- Phase file specified the local v1 fields before tests. No production API or schema. In-memory identity and fake yaw only. Replaced physical acceptance with simulated faults as instructed.
- 23 initial errors for the absent module became 23 passes. Tested another session, expired and malformed input, duplicates, preemption, deadband and settling. Hidden UI test corrected its comparison to use Tcl boolean decoding. Button activation, drawing, Escape registration and Stop callback passed. Ruff clean.
- No native device, network or audio. A withdrawn window does not establish physical keyboard or display usability. A real controller would require independent authentication and safety measures.
- Next checkpoint — 50 B.

### 2026-12-29 — Phase 50 B — Latch virtual faults and verify that recovery never resumes motion

- A virtual pulse expires before a late update can restore authority. Disconnect, sensor failure, restart, duplicate and ambiguous directions or local Stop discard pending movement. Recovery never arms.
- Only local beat(session, now), fault and recover methods. In-memory interlocks persist through a simulated reset. No added API, import from ADA or physical interface. Documented unresolved hardware hazards.
- 9 new failures before implementation, then 32 simulator passes. Corrected a duplicate fixture binding flagged by Ruff. Verified collection and exercised the withdrawn control panel. At 20 ms steps one orientation settled in 660 ms with zero overshoot. All seven injected stops held the last rendered angle through recovery and replay.
- Synthetic time and signals. No mechanical specification, vendor, hardware bill, safety controller, physical disable, power, prototype, purchase or supervised movement.
- Next checkpoint — 50 C.

### 2026-12-29 — Phase 50 C — Require explicit synthetic delivery and consent before a desk cue

- The virtual head stays still without an affirmative synthetic decision and private Home context. Consent permits one of two optional eye shapes. Noise returns neutral. A context change drops the session. Production controls are unaffected.
- Typed local Context is deliberately separate from the live server. No API, migration, automatic observation, sensor, message or hardware path. Added a third independent deterministic demonstration and updated usage and owner notes.
- 27 new failures preceded the implementation. 59 simulator checks passed with the explicit fixture. Tk 8.6.15 hidden controls passed. The third trace gave acknowledge, neutral on noise, neutral after Work, zero unauthorized starts. Full pytest 1139 passed of 1964, 825 gated skips. Ruff checks and format, both sets of 436 JVM cases, Android lint, validation APKs, web contracts, TypeScript, lint, 73 unit tests and production build passed.
- PostgreSQL could not initialize the test database, so browser preflight could not start. The emulator launch restriction still applies. The mock delivery flag cannot authorize real delivery. No physical demo or release.
- Next checkpoint — record final hashes and verify the resulting commit.

### Development run closeout through Phase 50

- Linked all 65 local checkpoint commits in order. Checked the three owner sections, 38 numbered device procedures and three pending operating decisions. Kept each earlier checkpoint's validation evidence.
- Corrected the branch introduction and documentation index. The older personal guide retains its historical context. Source head 0024 has 80 application tables, conditional Android journal versions through 23 and managed archive v10. Released migrations through 0022 remain unchanged.
- This documentation commit fixes the final hash reference. The final full suite targets this commit in separate detached checkouts. Record results and exclusions in a separate local evidence file tied to the commit hash. No live installation, deployment, public action or physical hardware step.

### 2026-12-29 — Validation follow-up · PostgreSQL and browser

- At 0addefa, replayed all 789 original PostgreSQL-related omissions in six groups. Observed 740 passes, 48 gated skips and one failed assertion. Playwright 1.64.0 ran all eight browser cases successfully using a separate synthetic schema.
- Confirmed the unknown index enforces the declared unique key. Replaced the engine-specific name count with an exact comparison of indexed columns, uniqueness and backing constraint identity. Both upgrade variants and Ruff checks passed. All 28 native counterparts for SQLite locking skips passed.
- Built only the isolated three-file parser context using pinned dependencies. The no-network boundary passed. All 46 formerly gated PDF checks passed, including 17 delayed by the PostgreSQL gate. The single live metadata probe moves to the separate model run. No production database, credentials, migrations or active feature settings changed. Both validation server sessions shut down. Cross-account Windows restore remains a separate check.

### 2026-12-29 — Validation follow-up · Android API 37

Reproduced a refresh race after correcting the conversation-summary preview test. Both suspended-list tests failed before the change and passed with it. Updated fixture selection, emulator identity checks, server cleanup, confirmation and navigation assertions. Validated an explicit x86-64 speech build after an ARM translation crash. Kept the one-minute server grant exact across clock skew. [Detailed results](VALIDATION-FOLLOWUP.md#android-api-37) include the original failures, retests and synthetic-only limits. No app or policy change on a physical device.

### 2026-12-29 — Validation follow-up · installed Ollama models

With the emulator stopped, verified the installed platform manifests and copied only matching cached layers for separate, cloud-disabled tests. The two primary cold requests triggered the resource stop. Added exact diagnostic pins for the two smaller installed packages and fixed early stop reporting in both drivers. Five red tests, then 25 passes with Ruff clean. The 8B diagnostic passed all three real native agent probes and 32 generated answer cases with no source boundary failures. Both smaller packages failed the two-pass Calendar requirement. No further generation on disqualified primary weights or any live service. See the [measurements](VALIDATION-FOLLOWUP.md#ollama-and-resource-limits).

### 2026-12-29 — ASU primary inference provider

The operator authorized ASU as a normal model backend with personal prompt context. This changes the earlier local-only inference decision for this opt-in server configuration. Kept cloud selection out of the default template and added no per-question consent screen. Added server-only configuration, model discovery, completion and streaming adapters, native tool handling, schema-constrained generation and a separate readiness identity for optional reflection. ASU image inspection uses the reviewed pixels, a negotiated processor and an uncertainty label. Updated the Android and Windows clients, generated contracts, diagnostic and evaluation commands. The foreground launcher now resolves this checkout's server code from a fresh shell.

The new provider, image protocol and launcher tests first failed before implementation. Live tests used invented data only. The [results](VALIDATION-FOLLOWUP.md#asu-inference) preserve the memory field mismatches, vision misses, one SQLite cancellation failure and two passing retries. Both Calendar rounds, the agent cases, six HTTP examples and a separate multi-turn Windows host check passed. Current combined coverage is 1,968 passing Python cases and 47 skipped. Android JVM checks, lint, APK builds, web contracts, type checks, lint, build, browser tests and Ruff ran. No ASU device run, installed service restart, personal database access, release or push. The isolated PostgreSQL sessions stopped.

### 2026-12-29 — Vision accuracy and memory extraction

Verified ASU native Mistral 5 Nano support and compared the previous Qwen route with three Mistral prompt variants. Kept the original short prompt and selected high reasoning with a separate image budget. The alternatives timed out on at least one case. The final saved-profile run missed six exact answers. The checker still exits with a failure for misses. Added six live authenticated image cases and kept the Qwen override available.

Versioned the ASU extraction instructions for immediate and queued work. Kept the schema, evidence checks, review requirements and old replay intact. Scored each tuple once before simulated edits. The original and additional synthetic sets passed with verified spans. See [the complete comparison](VALIDATION-FOLLOWUP.md#vision-and-memory-quality) for prompt trials, limitations and the 309 passing cases, 21 alternate-backend skips and Ruff checks. No deployment or personal device use.

### 2026-12-29 — Interface and continuous voice preview

- Built the Android navigation, searchable Explore directory, shortcut and setup flows, purple themes, shared headings, expanded navigation and composer feedback. A visible Voice button reaches setup without a long press. During active continuous dictation only, the foreground view asks Android to keep the display awake. The microphone offers bundled file installation when needed. With the files installed and a compatible server, continuous local recognition stays active across pauses. Explicit short recognition remains available. The existing unlocked foreground, device, session, interruption, storage and duration limits still apply.
- Checked for wake hits at each decoder step. The original timing missed one synthetic phrase followed immediately by a command. Of four test settings only the shorter pause caught that example. The separate studio debug package defaults to that timing and can switch back. In a second tiny synthetic test the shorter setting detected both positives and rejected four confusable phrases. No personal training, general accuracy or background launch claim follows. The visible, idle chat supports a session-specific reviewed draft opt-in. The background cue uses a timed notification.
- On a disposable x86_64 emulator, three portrait UI stages and an expanded layout stage with 1.15 font scale passed. Six native tests passed. Accelerated 2, 10 and 30 minute synthetic input retained 4, 20 and 60 segments across pauses exceeding 20 seconds. Two long voice HTTP stages passed, including unsent draft recovery on restart. The first recovery attempt lacked the required fixture origin and was rerun with the emulator reverse proxy. These were serial-targeted instrumentation runs with isolated fixtures. The full connected suite, physical phone, TalkBack, real microphone, notification delivery, background endurance and battery tests were not run.
- Windows now groups tools by task, hides to the notification area, restores on activation and handles a second launch. Tested the native tray, reactivation, simulated lock and quit on Windows. Checked private HTTPS health with certificate validation and no owner data. Launched the desktop hidden for this login with the microphone off. Tested the startup plan only. No logon task was installed. No live owner sends or desktop microphone session were tested.
- Targeted Python runs yielded 134 passes and six opt-in live ASU skips, then 16 validation and release checks passed. Ruff passed for the repository and formatting passed for touched Python areas. No full Python suite or live model calls. Stopped both isolated emulator sessions and removed both disposable PostgreSQL containers. No server restart, account, migration or device changes.
- A fresh silent emulator ran the separate native package through first-time setup, installation of the pinned files, tap, at least 15 seconds of uninterrupted AudioRecord capture, tap to finish and a check for an empty conversation. The app requested an awake display during recording and released it on stop. This passed against the isolated HTTP server with no host microphone input. The 16 validation and release checks passed again after adding the emulator-only runner option.
- Android debug assembly, JVM tests (446 passes, zero skips) and lint passed. Lint reported 41 warnings and zero errors. Verified the separate ARM64 preview signature, application ID, speech catalogue, native libraries and copied package digest. The package, local shortcut, models, captures and logs remain outside version control. See [the test guide](../docs/INTERFACE-PREVIEW.md).

### 2026-12-29 — Independent review of phases 33 to 50

Scope: compare the checkpoint ledger with the code, repeat the available checks and record suggestions on `feature/suggestions`. The [review](REVIEW-2026-12-29.md) holds the findings by phase. No checkpoint status changed.

Changed behavior: when the newest completed question and answer pair exceeds the remaining prompt budget, the answer is shortened in the middle instead of dropping the pair. The stored answer, the prompt limit, older turns, retrieval and completed replay are unchanged. Reproduced first with answers of 3,000, 5,000 and 7,000 characters at the 6,000-byte limit. New cases are in [test_long_answers.py](../tests/test_long_answers.py).

Checks: SQLite collected 2,039 cases at `66f99c8` with 1,168 passes, 861 skips and 10 failures. The review copy sat below a dot-named folder and had no virtual environment, which the helper path policy and launcher tests reject. All 10 passed from a normally named clone with its own environment. PostgreSQL 18 ran all 774 shared cases with 731 passes, 43 skips and no failures. The run was stopped after 507 cases to free memory, and the other 267 ran later on the same commit. The 23 native recovery cases gave 22 passes and one PDF parser skip. The fix passed 5 new cases and 41 foundation, retrieval and quality cases on SQLite, and the 40 PostgreSQL cases in the same files. 45 more files that send messages gave 388 passes, 47 skips and no failures on SQLite. Web types, lint, contracts and 73 unit tests passed. Ruff lint and format passed. All 305 routes refused missing and false credentials apart from the two health checks, and the eight admin routes refused an ordinary owner. The 439 Android JVM passes at the same commit come from a separate session.

A first PostgreSQL attempt was discarded. Its disposable container had a 1 GB limit and disappeared during the run, so the cause was not recorded. The repeat used a 3 GB limit with `fsync` off. No native crash durability claim follows from it.

Not run: browser tests, emulator, phone, live ASU, live Google, the PDF parser and local models. The running service, its databases, the installed APK, `main` and the stored settings were not changed.

### 2026-12-29 — Windows desktop app

Added `apps/windows`, a WPF client on .NET 10 with no third-party runtime packages, and `scripts/windows_test_server.py`, a loopback-only server with invented content, a scripted model and its own SQLite file. The renewal token is kept in Windows Credential Manager and is spent only after the server answers a health check. Previews and confirmations use the existing protocols.

Running the real windows found faults the unit tests did not. Answer text and button labels took the wrong colors. Page buttons ignored assistive input. A reconnect could move a draft to another chat. A journal folder that the server refuses was reported as a change on another device. Every answer animated its own orb, and drawing through the graphics cards used about 380 MB. Software drawing and still orbs brought an untouched app by the clock to about 100 MB. The search for ADA failed on the host itself: Windows listed only the private IPv4 address, which times out there. The client now also tries the other addresses of that same connection, with the certificate still checked for the name.

Checks: 54 client tests, a clean build with warnings as errors, Ruff on the new script, and 20 passes with 12 PostgreSQL skips across the release identity, release inventory, desktop voice and journal file tests. The full Python suite was not rerun because no server code changed. Lock and unlock were simulated with a session message to the test copy only. Startup registration is covered by unit tests with a stand-in list and was not written to the account. Separate finding, not changed here: `scripts/host-acl.ps1 -Action Protect` fails for a standard account when the folder is already protected, so repeating host setup on an existing folder needs a check.

### 2026-12-29 — Android redesign and Explore

Added a shared component kit, 28 icons, new colors and an Explore tab, then moved every feature screen onto them. Compared each screen before and after for controller calls, test tags and wording. That comparison found one lost note on the Projects screen, which was put back. Wrote eight unit tests: Explore coverage, switched-off features, white text on every gradient, Back to Explore, and outdated recaps. Wrote an emulator gallery that opens each feature with invented data in a separate validation app.

Builds shared the laptop with other work. One lint run stopped itself when free memory fell to 1.4 GB, and the repeat passed. No normal app install, server, database or phone was touched.

Emulator follow-up, same night. The first gallery run stopped itself at 1.4 GB free before any picture. The second passed three tests and stopped at 1.1 GB during the fourth. After fixes the next run passed all five, and a last run passed all six, including the six features that open inside a chat. Its pictures of those chat panels showed the screen behind them, so the test now photographs the whole emulator screen for a panel. That one test was run again and passed, and the panel pictures were looked at.

### 2026-12-29 — Hello Ada opens the app

The owner reported that the phrase neither woke nor opened the app. Reading the wake path showed that a detection only vibrated and edited a low-importance notification. No code started an activity. The ordinary build also had no collector for the cue while ADA was open, and one failed server check ended listening without a visible reason.

Added a launch policy, the owner-granted overlay permission with a button to reach it, a pop-up fallback, a visible detection time and outcome, stop notices and arming without an open chat. Synthetic speech from 11 voices compared five detector settings before the everyday default moved from eight blanks at 0.5 to four at 0.25. The cost is that "Hello Adam" wakes it in 8 of 11 voices, so the native phrase test now reports that case instead of asserting it.

Four Gradle runs were stopped on purpose when another build started on the same computer, and were repeated. A recording guide and an offline scoring script prepare the owner's own measurement. No phone was installed to or changed, and no recording of a person was used.

The emulator check found that Android 17 opens the overlay permission as a list of apps, so the button text now says to choose ADA. Writing the outage test showed that the stop reason was replaced by "Not armed" as the service closed. The reason now stays. An ordinary grant also retries at least once a minute while the server is away, so a short outage near expiry can still recover.

### 2026-12-29 — Combined Android app

Merged the redesign and "Hello Ada" branches, keeping both work log entries. Built the phone version with its speech files, then two emulator-only versions for the gallery and wake checks. The first build stopped itself because the memory guard mistook its own Gradle process for another build. The guard was corrected and the build repeated.

Installed the previous phone build on an emulator and updated it in place to check that saved data survives. Traced the ten earlier Python failures to the worktree's location and reran them from a normally named folder. Nothing was installed on a phone.

### 2026-12-29 — Client integration checks

Combined the interface work from `feature/suggestions-ux` with `feature/suggestions`, `feature/windows-app` and `feature/android-combined`. The last branch already contains `feature/android-redesign` and `feature/hello-ada-wake`. Kept the native Windows tray and Quick Ask, the optional Python speech and tools client, Android Home and Chat, and one searchable Explore directory. The directory reflects server capabilities. Reviewed dictation, server-granted hands-free operation and the notification used to open ADA have distinct controls. The recent-answer fallback preserves the stored answer and existing prompt budget. Android explains a stale recap only for the server's specific conflict code. Coaching and promise recognition still have the limitations in the [review](REVIEW-2026-12-29.md).

- **Android builds.** An initial unit failure exposed conflicting offline readiness rules. Limited offline recording to a selected chat with local support. Reran the standard build, debug instrumentation build, unit tests and lint. Repeated assembly, unit tests and lint with bundled ARM64 speech for the separate ADA Preview package. Both JVM runs passed 461 tests each. Lint reported 48 warnings and no errors. Verified the APK signature, package, label, seven ARM64 libraries, 372 speech asset entries and copy digest. Build outputs stay outside version control.
- **UI and voice.** Used an isolated API 37 emulator and disposable PostgreSQL 17. Three HTTP UI stages passed, including the directory, Voice, keyboard and light appearance. Six gallery tests opened all 30 destinations and captured 50 synthetic screens. The native speech build passed the public speech pack check and accelerated 2, 10 and 30 minute streams with 4, 20 and 60 segments. The continuous HTTP test started from an uninstalled pack, entered setup from the mic, stayed active with the display kept awake through 15 seconds of silence, stopped manually and left the server conversation empty. These accelerated streams do not establish real-time endurance.
- **Opening after wake.** Four native checks and five opening scenarios passed, including permission denial, one activity instance and a restart notice. In the first locked screen-off run ADA stayed closed and vibrated, but the screen-state assertion failed during a separate Google Play services wake. The unchanged locked check passed with the display on and off on repeat. No ADA crash was logged.
- **Accuracy limitation.** In four fresh emulator runs of the experimental Short profile, two accepted “Hello Adam”, one missed “Hello Ada” and one passed all six cases. Kept Short experimental. In a separate CPU replay of 11 synthetic voices at normal speed, Everyday detected 11 standalone and 11 immediately followed by speech, with four false wakes on “Hello Adam” and eight on “Hello at a distance”. The same counts for Short were 10, 7, 5 and 2. Neither fired on “Hello there”. The [private scoring guide](../docs/HELLO-ADA-RECORDING.md) covers the next comparison. No personal recordings were used.
- **Windows.** Fixed the locked publish mismatch by moving the single-file setting to the desktop project and refreshing the affected dependency lock. The locked build and publish passed with 54 tests. Started the packaged app with an isolated tray profile, verified it stayed running without showing a window, then closed the test instance. In the separate Python client, offline and lock regression tests initially failed. Its refresh now connects and rechecks ownership before spending a credential, with no replay after possible transmission. All three targeted cases passed.
- **Python.** The targeted SQLite and disposable PostgreSQL 18 run passed 184 and skipped eight. Overlapping follow-ups passed 32 desktop and context tests and 17 wake and native restore checks, including the previously skipped native restore. The six live ASU checks and a SQLite-inapplicable shared lock check remained skipped. Ruff lint and formatting passed. This run covered the affected areas. Full-suite results belong to the earlier runs.

No installation on a physical device, live account or model request, startup change, migration or deployment was part of this integration. A local launcher that verifies an exact checkout revision must be reviewed separately before restarting from a newer commit.

## 2026-12-29 · Physical phone and offline speech checks

- **Setup and connectivity.** Tested the signed ARM64 studio Preview on an Android 17 Samsung. A package query across Android users initially failed. The local installer now targets the primary user. Verified the in-place APK digest and that the ordinary app was unchanged. Installed the verified speech bundle, enabled continuous recording and allowed Preview notifications. Checked signed-in access and Android HTTPS readiness. Following a Windows reboot, restarted Docker, the existing pinned test host and proxy, and the Windows tray app. A laptop IPv4 probe timed out. The laptop IPv6 check and the repeated native Android HTTPS check succeeded. The phone verified the certificate and hostname, readiness 200 at schema 0024 and anonymous account access 401. Removed the temporary phone probe. No changes to startup, production schema or model routing.
- **Physical microphone.** Tap and hold opened the recording controls. A 31-second silent recording stayed open until stopped and produced no draft. Two live recordings retained speech on both sides of a roughly 15-second pause. Both omitted the short opening phrase even after the recording indicator appeared. Replayed a separate authorized test take through the pinned phone model locally and reproduced the omission before draft storage. No owner draft was sent or discarded. The previously generated test-only draft was cleared.
- **Wake comparison.** The ordinary setting missed a live attempt. On two authorized tuning takes, Everyday detected 2 of 20 estimated speech bursts and Joined detected 15 of 20. These are approximate counts from the same material used to choose the profile. On fresh live attempts the tester reported three vibrations for three tries. Both profiles caught six of six synthetic positives. Everyday had three activations and Joined had two in 36 synthetic negatives. The local scorer now includes the same Joined paths and per-path thresholds as the phone. These results do not establish field accuracy or speaker identity. Tested foreground detection and the background notification. Left the listener off and the selected Joined profile available. No overlay grant, automatic opening, locked-screen, all-day battery or representative false-wake trial in this phone run.
- **Android regressions.** A stricter public clip test failed on the original cold start. An experimental beam decoder restored the start but produced seven segments instead of four in a two-minute replay. Rejected that change. With the original greedy decoder and one 1,280 ms silent prefill, the opening-word and silence check, public model check, Joined wake probe and accelerated 2, 10 and 30 minute inputs passed on an isolated API 37 emulator. The longer inputs yielded 4, 20 and 60 segments. They measure decoding, not microphone endurance. The ARM64 build passed 462 JVM tests. Lint recorded 48 warnings and zero errors.
- **Offline recognition.** Used only authorized test takes for local in-memory scoring. Kept no laptop copies and made no remote inference request. Both tiny English Whisper variants recovered the opening, but each missed one clause on a single uninterrupted decode. The separately supervised faster-whisper worker now verifies the bundled detector and filters long gaps after Stop. It matched all 15 normalized words in the controlled recording in 1.08 seconds on one replay. Synthetic 15-second-gap and five-minute inputs kept both ends, and 16 and 300 seconds of silence yielded no words. The same sample informed the change. This is a component result. No live audio ingress, device grant or phone-to-laptop dictation deployment was enabled. The ordinary phone recognizer still needs work on initial words.
- **Python checks.** The wake recording, wake trial, voice, speech contract, scoring, HTTP and playback suites passed 96 checks with 40 database fixtures skipped on the first run. All 40 passed separately on a disposable local PostgreSQL 18 instance, removed after the run. The Starlette test client emitted a deprecation warning. Ruff lint, format checks on 616 files and the Git whitespace check passed. No full repository test run or live model call was made for this change.

### 2026-12-30 UTC — Phases 51–59 — private 1.1.0 candidate

The working tree is based on `3534fc2` on `feature/conversation-privacy`. The
release remains private. The regular phone package keeps its application ID.
No public binary, device credential or private recording is included.

**Behavior and storage.** API v1 advertises `ada-conversations-v1` behind the
library switch. The separate confirmation switch defaults off. Revision 0025
adds groups, filing, idempotent operations and an owner-specific removal
sequence. Normal chats keep their original prompt and replay records. Private
turns use encrypted history and scoped retrieval without normal events or
learning. Incognito uses a separate text stream with in-memory context. It
uses the selected provider and does not guarantee erasure at the provider.
See the [client and recovery guide](../docs/CONVERSATION-LIBRARY.md).

**Impact and recovery.** Server previews bind the selection to the owner,
session, dependencies, choices and an expiry. A confirmed operation validates
again, removes approved dependencies, keeps exact requested evidence, detaches
saved work and fences deleted request IDs. Unsupported dependencies block the
operation. Changes and acknowledgement reconcile local state. Encrypted backup
formats v11 and v12 and deletion ledger v3 support quarantine replay. A protected
Windows ledger directory can independently publish committed decisions and
repair interrupted publication. Old snapshots that cannot implement the current
erasure requirements must stay offline.

**Checks actually run**

- The broad SQLite and disposable PostgreSQL 18 regression run covered 2,067
  cases outside the two separately exercised library and client-contract suites.
  It ran during development and had 1,939 passes, 114 skips and 14 initial
  failures. All 14 passed together in a final rerun against the corrected tree.
  They covered the migration preflight, launcher environment, recovery inventory,
  release metadata and loopback HTTP stream. This was not a clean single run.
- A compatibility change referred to declarative table metadata on a mapped
  table. Stopped the stale focused run, corrected the lookup and reran the
  populated upgrade and disabled-feature erasure tests. The final focused run
  had 187 passes and 8 skips across chat library, real TCP streaming, client
  contract, recovery, schema, release, security, spoken provenance, history
  erasure, retrieval and provider tests. Counts overlap the regression run.
  Skips include platform-specific, optional live-provider and sandbox fixtures.
  The test client emitted a deprecation warning. Ruff check and format checks
  passed for 624 Python files. Regenerated OpenAPI and checked Git whitespace.
- Android debug unit tests passed 464 cases. Lint had 48 warnings and no errors.
  Built the isolated test packages and the regular ARM64 speech-enabled debug
  APK, version 1.1.0-dev, code 29. Verified the signature, installed in place
  and matched the on-device SHA-256 to the final APK. Verified the existing
  session, library, group controls and three modes. Removed the separate
  Preview and orphaned validation instrumentation. One launcher remains.
- Windows 11 locked restore, 57 .NET tests and x64 publishing passed. The
  WPF test exercised real window construction, simulated session lock, a late
  stream callback after cancellation, retry after a missed sync acknowledgement
  and retention of an unrelated draft. No OS-wide Windows lock was triggered.
- The two-stage joint fixture passed on an API 37 emulator and on a USB Android
  device with Windows and a disposable PostgreSQL schema. Android created and
  reopened a Private chat, tested temporary chat backgrounding, created a
  shared group and deleted a filtered selection. Windows renamed the group and
  replied in the original Private thread. Android saw the updated name and both
  turns. An earlier combined lock run timed out on a second sign-in. The
  dedicated screen-off test passed on the emulator and device, including a
  repeat on hardware. The disposable packages and test servers were removed.
- A synthetic Incognito turn reached the configured ASU provider through the
  phone's private HTTPS route. Before and after aggregate inventories matched
  across 14 relevant tables. A separate temporary database used a live ASU
  Private reply, native Windows protection, exact replay and synthetic removal.
  Another disposable PostgreSQL test verified independent encrypted ledger
  publication. No user conversations were selected for deletion.
- Verified the stopped phone-test backup after an earlier online snapshot
  diverged. A network-isolated PostgreSQL 17 restore matched all 80 tables,
  rehearsed 0024 to 0025 and passed the live metadata check after the authorized
  isolated upgrade. Restored and checked the 84-table encrypted post-upgrade
  archive separately. Matched 186 final runtime files to the working tree.
  Both loopback and private HTTPS reported ready at 0025. Anonymous library
  access returned 401. The separate main database was outside this operation.

**Still open.** A physical Windows lock and tray/Quick Ask session, screen
readers and large text, and the complete two-way offline and delayed-reply
matrix remain manual acceptance work. A device that stays offline cannot
acknowledge cleanup. Same-machine backups do not cover loss of the machine.
Keep the public release on hold. Continue with the outstanding Phase 59
acceptance checks before considering distribution.

## 2026-12-30 UTC · Phase 59 follow-up

### Issues reproduced and fixed

- The real Windows lock test first failed in cleanup. The tray was still
  observing a model after disposal. Unsubscribing the listener fixed the
  crash. The tray and Quick Ask now reactivate the protected window when
  one is open. The repeated test used a real lock and unlock with a
  synthetic draft, the release session handler and programmatic tray
  commands. It verified a cleared transcript and draft, a closed temporary
  window and an empty Quick Ask after unlock.
- Android previously tried to purge encrypted drafts before storing the
  verified account on first login. It now binds the credential first,
  reconciles removals, rechecks identity, epoch and session, then exposes
  pending work. A failed purge leaves recovery hidden for retry. A memory
  test double that discarded every saved credential had to implement
  credential storage for the new read-back check.
- Regression tests reproduced a late Android open, a late Android submission
  and a stale Windows list after removal. Both clients now reject outdated
  results. The Android checks cover streaming and ordinary submissions, a
  delayed list and interrupted cleanup. Windows also exercises a lost
  acknowledgement and a stream that arrives after cancellation.
- The Android library wraps actions and scrolls the provider disclosure with
  the conversation. Selection and review controls have accessible names.
  The Windows browser scrolls at minimum window size. Automated checks use
  WPF automation peers, actual editable date fields for keyboard eligibility,
  a doubled base font at 740 by 520 and Compose semantics and touch targets.
  The date picker initially failed a check on its outer container. Its
  editable child is the keyboard target.

### Validation

- Ran the four-stage joint fixture on an API 37 emulator at font scale 1.8
  and on a USB Android phone using an isolated package, temporary desktop
  profiles, a synthetic provider and disposable PostgreSQL 18. Repeated on
  the phone after the final stale-response fixes. Each successful run passed
  four Android stages and two Windows sessions. The test disconnects only the
  fixture's USB route or the test HTTP handler. It covers Private and
  Incognito, shared groups, a new password login, an offline process restart,
  removals in both directions, a delayed Private reply after server commit,
  a retired pending request and preservation of unrelated drafts. The test
  packages, USB route and temporary database were removed.
- Four delayed-provider cases passed on SQLite and PostgreSQL. An initial
  test expected concurrent Private removal to succeed. Both engines rejected
  it with the existing exclusive-operation check. The corrected test requires
  the conflict, rejection of the stale preview after completion, a new review,
  and refusal to replay the removed request.
- The final focused pytest run passed 224 cases with eight skips and one
  warning. It included the library, streaming HTTP, release and client
  contracts, security, retrieval, recovery, host operations and populated
  upgrades. Two skipped cases require PostgreSQL locks on the SQLite leg.
  Six were opt-in provider cases. The three applicable live ASU tool probes
  passed separately on disposable PostgreSQL with synthetic data. The
  recording and speech scoring suites passed 22 tests. Ruff checks and
  format checks passed. The earlier broad run above remains separate.
- Both isolated and speech-enabled Android builds passed 467 JVM tests.
  Lint reported 48 warnings and zero errors. Locked Windows restore,
  57 tests and x64 publishing passed.
- Verified the regular 1.1.0-dev APK signature, updated it in place and
  matched the installed SHA-256. Only the regular package remained. Its
  session and speech files were present, and the app reopened with Chat
  library visible. No personal conversation was used for the deletion tests.

Spoken Narrator and TalkBack output was excluded by request. Tray commands
were exercised through their handlers. Physical tray clicks and system-wide
network failures were outside this test. An offline device still needs to
reconnect to acknowledge a removal. The distribution and backup limitations
recorded in the preceding entry remain.

## 2026-12-30 UTC · Android controls and automatic tone

- Added a direct review from a chat row or the chat menu. Docs and Memory
  have a shared space picker, named space creation and removal. A document
  review identifies all its versions. Scope membership, content hashes,
  owner checks and active work are rechecked under the removal transaction.
  Removed upload and run IDs are fenced against replay. Recovery uses the
  existing independent removal ledger and rejects a mismatched snapshot.
- A read-only preview on an older chat revealed a dependency on tool history.
  The new review accounts for saved sessions, steps, decisions and receipts.
  Outstanding proposals can be dropped without execution. Running steps
  still block confirmation. Older clients without this review stay blocked.
  Android tool availability also recognizes the current chat prompt versions.
- Sampled the configured ASU chat provider with synthetic situations. The
  first overloaded example produced an unsolicited plan. After tightening
  the delivery instruction, the response was brief. A listening request and
  a one-line technical request also produced short replies. These qualitative
  examples do not establish mood recognition accuracy.
- Verified the existing independent deletion record against the isolated
  installation. The host profile and application binaries were backed up
  before switching. Kept the same database revision and private route.
  The first launcher waited on inherited process handles. After correcting
  the wait, the host started and the launcher reported ready. A repeat
  launch kept the same single API process. Anonymous library access returned
  401. No reboot, database migration or real conversation removal was run.

Checks on the final feature changes

- The focused pytest run passed 221 tests with nine skips and one warning
  on SQLite and disposable PostgreSQL 18. Six optional ASU matrix cases were
  off. Three row-lock cases skipped SQLite and passed on PostgreSQL. The
  run included space, tool, chat, version, contract and document tests.
  An earlier run failed two new assertions on both backends. The corrected
  assertions read the space label from search and compare the entire user
  sentence against the system prompt. The tool-specific regression also
  passed separately on both databases. Ruff check and format checks passed.
- Both the isolated and speech-enabled Android builds passed JVM tests,
  lint and assembly. The regular build reported 467 passing tests and zero
  skips, with 48 lint warnings and no lint errors. The saved tool journal
  test checks preservation for another chat and cleanup after restart.
- The four-stage Android and Windows rehearsal passed on an emulator during
  development and on an authorized USB phone with the final changes. Two
  early phone attempts lost the foreground. The reruns passed all four
  phone stages and both Windows exchanges. Space creation, cancellation,
  import removal, empty chat deletion and navigation used synthetic data.
- The signed speech build was installed over the regular app. Its digest
  matched the device package and the existing login and speech assets
  remained. Checked Chat, Docs and Memory controls. On the older chat
  mentioned by the owner, the original review blocked on tool history.
  The final preview displayed the tool warning and enabled confirmation.
  Canceled the review and checked the chat was still present.
- The focused `connectedDebugAndroidTest` run passed all 11 tests with
  zero skips on a disposable API 37 emulator. It covered memory screens,
  literal rendering of untrusted text and Android Keystore recovery.
  The entire instrumentation suite, spoken accessibility, alternate font
  sizes and voice accuracy were outside this run.

## 2026-12-30 UTC · Natural pronunciation for Hello Ada

- Reproduced a laptop-only IPv4 timeout while two private networks used the
  same address range. With the overlapping mesh network off, normal resolution,
  forced IPv4 and forced IPv6 returned readiness 200. Ten successive IPv4
  requests verified the intended address and certificate. No change to the
  host, proxy, firewall or startup configuration.
- On a Samsung, manual recording lasted 24.5 seconds through a requested
  15-second pause. A separate 18.8-second recording retained closing words
  but lost the opening. Long press opened Voice. Cleared the approved unsent
  test draft and left the submitted message intact.
- The regular app excluded the blended pronunciations tested in Preview.
  The default missed ordinary calls. A slow call did open the app. The
  first opt-in update persisted across process restart. The tester reported
  two openings in three ordinary attempts.
- Added regression tests before changing selection and decoding. The second
  stream accepts only the two blended forms. Tests cover both streams seeing
  every frame, merging duplicate alerts, rejecting the standard spelling
  from the offset stream, startup failures and resource cleanup. Fixed a
  shadowed variable in the test before the final Android build.
- Replaying two approved recordings locally yielded 2 distinct detections
  for Everyday, 15 for the earlier Joined option and 19 for Natural against
  about 20 speech bursts. Across eight offsets spaced 40 ms apart, Joined
  scored 13–18 and Natural 18–20. Both recordings informed tuning. No audio
  was copied to disk. Median laptop CPU time for both takes rose from 4.54
  to 7.76 seconds. Phone power consumption remains unmeasured.
- On identical synthetic audio at three speaking rates, both Joined and
  Natural caught six standalone calls and six followed by a question. Both
  triggered on zero of 36 ordinary negatives and six of 36 similar phrases.
  An unrestricted second matching window produced more false alerts.
- Installed the signed ARM64 update in place. Checked the signer, package,
  permissions, device digest, retained session, speech files, saved choice
  and absence of Preview. All 475 Android unit tests passed with the speech
  bundle. Android lint reported 48 warnings and no errors. All 30 focused
  Python tests passed with one warning. Ruff check and formatting passed.
  The full Python and database suites, battery drain and all-day false
  alerts were outside this run.
- The isolated API 37 emulator passed the native and launch checks in
  `verify_hello_ada_android.py`. Natural produced one alert from the synthetic
  phrase. The default detector also matched a similar name in one replay.
  Permission denied and granted, foreground and background launches, and
  single-activity behavior passed. No app crashes were logged. Lock and
  process-death scenarios were outside this run.
- The final regular build retained the opt-in. The tester reported five
  detections in five normal-speed calls from the unlocked home screen. Android
  recorded five new ADA vibration requests and five activity launches by ADA.
  Verified the listener stopped and the microphone was idle afterward.
  Rebuilding the ARM64 APK after the emulator run produced the same bytes as
  the installed package. This short trial does not establish field accuracy.

## 2026-12-31 UTC · Hello Ada shares the microphone

Scope: let other apps record while Hello Ada is on. Android app only.

- Unlocked trial of the regular app from Home: the phone recorded five wakes and ADA
  opened after all five. The tester had to repeat some calls, and those misses are not in
  the phone's records, so this gives no hit rate.
- Reproduced the owner's report. Voice Recorder logged that another recorder was active
  and cancelled before opening the microphone. A stand-in recorder run over adb got the
  same refusal with the sources VOICE_RECOGNITION, UNPROCESSED, VOICE_PERFORMANCE and MIC.
- Android's low-power wake word path was ruled out. On this phone CAPTURE_AUDIO_HOTWORD is
  signature|privileged|role and MANAGE_HOTWORD_DETECTION is internal|preinstalled. The
  AOSP assistant role definition does not list the first one.
- A silenced wake microphone used to count as a fault, so five quick retries ended
  listening. It now waits without a limit while another recording is active. Silence with
  no other recording still uses the retries.
- Added the optional usage data access, checked every 400 ms with the screen on, for
  Voice Recorder only. The app name stays in memory.
- Phone checks: a 50-second stand-in recording silenced the wake, ADA released the
  microphone within 0.03 s and listened again 1.1 s after it ended. With the access on,
  Voice Recorder started when Record was tapped about one second after opening. ADA stayed
  off the microphone through pause, resume and Home, and returned after Voice Recorder was
  left. No app crashes were logged.
- Locked trial with the screen off: five wakes recorded, about 11 seconds apart, and no
  activity launch by ADA. The tester made five calls and repeated none.
- All 484 Android unit tests passed with none skipped. Lint had 65 warnings and no errors.
  Python and database suites, calls, other recording apps and battery use were not checked.

## 2026-12-31 UTC · Reminders reach the phone and laptop

Scope: reminder notices outside the open Android app, and laptop notices during Do not disturb.
Android and Windows apps only.

- First trial, before the change: the server delivered a reminder one second after its time. The
  phone had no notice, as designed. The laptop app was running, but Do not disturb was on, and
  the owner saw nothing. An icon balloon sent for comparison was not kept by Windows either.
- With Do not disturb on, a notification center notice marked as a reminder appeared on screen,
  while an ordinary one was only kept in the center.
- The Windows app now targets the Windows 10.0.19041 projection. ADA.exe is about 26 MB.
  Reminders that come due behind the Windows lock are announced after unlocking.
- Android: new exact alarm permission, granted by the system on this phone. The in-place update
  kept the sign-in. The alarm was set for two seconds after the reminder's time.
- Second trial: the phone posted the notice within 14 seconds of the reminder's time, with the
  screen turned off beforehand. Hello Ada kept the process alive, so a cold start was not covered.
  The laptop showed the reminder 27 seconds after its time with Do not disturb on. No app
  crash was logged.
- Unread reminders showed "Unrecognized status". Reminder states now have plain labels.
- All 491 Android unit tests passed with none skipped, with 65 lint warnings and no errors. The
  instrumentation tests compiled and were not run. All 60 Windows tests passed. Python and
  database suites were not rerun.
- Later trials: with the process ended beforehand, the alarm started the app and the notice was
  posted 4 seconds after the reminder's time. Ending the process also ends Hello Ada, which needs
  the visible app to listen again. A tapped notice opened Reminders. The owner's lock screen shows
  icons only, so the public text could not be confirmed there.
- The tapped page first asked for a space because none had loaded. It now waits for one. This and
  the separate section for finished schedules brought the Android unit tests to 492, none skipped.
  The section was later seen on the phone, closed, with the finished schedules counted.
- Unreachable server: with only ADA's network blocked, the phone said at the reminder's time that
  one was due and ADA could not be reached. With the network back, the first retry a minute later
  replaced it with the reminder.
- Daily reminder and restart: the phone was still starting at the reminder's time and was unlocked
  nine seconds after it. Android ran ADA's restart check 69 seconds after the unlock. Tailscale
  was off, so the unreachable notice appeared. The text followed once the owner opened Tailscale
  and ADA. The next alarm was then set for the following day. The test schedule was deleted.

## 2026-12-31 UTC · Hello Ada starts a conversation

- The owner asked that the phrase also greet them, listen in the chat and send without a tap, then
  for spoken answers and follow-up questions. The one-turn protocol from Phase 38 B now also runs
  in the regular private app, with its own switch. Its word filter and trust label are unchanged.
- The microphone opens only after the greeting has finished. A test records the order of speaker
  and microphone use. A wake is held in memory for up to twelve seconds and used once.
- Server: a spoken turn may take earlier spoken turns of the same chat as history. A test checks
  that a typed turn does not, and that the spoken answers are refused as evidence.
- The screen stays on from the greeting until the answer has been read.
- All 496 Android unit tests passed with none skipped, with 65 lint warnings and no errors. The
  instrumentation tests compiled and were not run.
- On SQLite and a throwaway PostgreSQL 17: 17 spoken-turn tests passed, and 17 related test files
  gave 413 passed and 7 skipped. The full Python suite was not run for this change.
- Not checked yet: the greeting, recognition and spoken answer on the physical phone.

## 2026-12-31 UTC · Google accepts ADA's calendar requests

Scope: first part of the owner's chosen next step, Google Calendar. Server client, sign-in
helper, tests and documentation. No live configuration was changed.

- Called Google's public Calendar and Gmail MCP servers without an account. Discovery in ADA's
  form returned 400 for missing `_meta`. With `_meta` it returned 400 "Header mismatch" until
  `Mcp-Method` was added. A tool call also needed `Mcp-Name`.
- The test server now refuses the same omissions. Four of six existing workspace tests failed
  on the old client and pass on the new one.
- The new client passed discovery and tool checks at Google for `list_events`, `create_event`,
  `search_threads` and `get_message`. The old client failed all four in the same run.
- Google's published result fields match what the calendar and mail readers use. The published
  mail schema returns `htmlBody` only for full content, which ADA does not request, so HTML
  mail may work. Not verified with a real message.
- A zero-length event made a whole day unreadable, and a reply without an event list was
  treated as broken. Both are handled. A reply that does not identify a calendar still fails.
- `connect_workspace.py` asked for a session token that the owner has no simple way to get. It
  now asks for the ADA user name and password, signs out at the end and names each failure.
- Added `calendar/ask` for questions from Chat. Sixteen invented questions went to the live ASU
  model without any calendar data. Fifteen gave the expected days. The other asked it to ignore
  its rules and list 31 days, and it returned 31 days, which the permission then limits.
- The eleven Google, voice and history test files: 84 passed, 38 skipped. The question route: 13
  passed, 10 skipped. Client, schema and agent contracts: 8 passed, 3 skipped. Ruff check and
  format passed. The skips include every PostgreSQL case.
- All other Python tests, started before the question route was added: 1,147 passed, 851
  skipped, 5 failed. Two host tests failed because Git's `whoami` was first in the path and
  passed with the Windows one. Three in the consolidation provider, frame and last seen files
  failed because this laptop's private `.env` changes limits and one-shot mode. They passed with
  these changes in a copy without that file, and unchanged `main` passed there too.
- Android: a typed calendar question in a chat becomes a temporary card. The existing check
  that such words never enter the draft or journal now covers this too.
- With connected accounts on, a pause while recording calendar words ended the recording, because
  the refused checkpoint counted as a storage failure. The words are now left out of storage and
  the recording goes on. The finished question goes to the card without becoming a voice draft.
- Joined with the Hello Ada branch: all 505 Android unit tests passed with none skipped, the debug
  app built, and lint gave no errors and the same 65 warnings. Instrumentation tests were not run.
- On a throwaway PostgreSQL 17: the calendar, mail, event, workspace and life search cases that
  need it gave 37 passed, and the 17 spoken-turn tests passed.
- The full Python suite ran on the joined version in a copy without the private `.env`: 1,238
  passed, 900 skipped, 12 failed. The 12 need this folder's virtual environment, cache folder or
  location, and all passed when their eight files were repeated here.
- Not checked: a real Google account, Google's approval form and the phone.

## 2026-12-31 UTC · Reminders can be asked for in Chat

Scope: the first two parts of the owner's third next step, a model behind reminders and promises.
Server routes, the Android app, tests and documentation. No live configuration was changed.

- Added `schedules/suggest`. The model returns a day, a clock time or a delay, and the server works
  out the moment. It saves nothing. Android shows the text and time, and the owner's tap runs the
  existing preview and confirmation. An unconfirmed save keeps its operation under Reminders.
- Invented sentences went to the live ASU model. "Every Monday" first started on a Friday, so a
  weekly reminder without a day now asks for one. After that all 21 sentences gave the expected
  result.
- A reminder that mentions a meeting is no longer taken for a calendar question.
- The promise review on Android also accepts looser sentences. The model runs after the owner's
  tap and outside the transaction, access is checked again afterwards, and only exact words from
  the message are used. The first instructions missed clear promises. The revised ones gave the
  expected result for all 18 invented sentences, 10 of which must be refused.
- Android: 515 unit tests passed with none skipped, the debug app built, and lint gave no errors
  and the same 65 warnings. Instrumentation tests were not run.
- Promise, reminder, calendar question, contract, schedule, outreach and mode tests on SQLite and a
  throwaway PostgreSQL 17: 139 passed, 4 skipped, 7 failed. The 7 were in the calendar question
  file, whose cases shared one fake model between databases. After that fix the file gave 23
  passed. Ruff check and format passed. The full Python suite was not repeated.
- Not checked: the phone, a real reminder from Chat to notification, and the running server.

## 2026-12-31 UTC · ADA's model can write a recap

Scope: the recap half of the owner's fourth next step. Server route, the Android app, tests and
documentation. No live configuration was changed.

- Added `life/recap/write` for an open, current draft. The model returns sentences with record
  numbers and a topic. The server checks numbers, names and record links, drops private topics by
  their label and rechecks access and records after the model.
- Invented records went to the live ASU model. Asking it to skip private records first made it
  refuse, then add text that ADA rejects. Labels replaced that. It then called a person's move
  private, so the instruction names ordinary topics. With the final instruction, two sets of 10
  and 9 records gave the expected sentences in every completed run. Both sets held a record with
  instructions, which was ignored. The service answered many calls with HTTP 500, for sets that
  also succeeded. ADA does not retry by itself.
- Android: 518 unit tests passed with none skipped, the debug app built, and lint gave no errors
  and the same 65 warnings. Instrumentation tests were not run.
- Recap, look back, meeting and contract tests on SQLite and a throwaway PostgreSQL 17: 30 passed.
  Ruff check and format passed. The full Python suite was not repeated.
- Not checked: the phone, real records and the running server.

## 2026-12-31 UTC · ADA's model can suggest study questions

Scope: the study half of the owner's fourth next step. Server route, the Android app, tests and
documentation. No live configuration was changed.

- Added `study/suggest` for one open, current excerpt. It stores nothing. A new card accepts an
  optional question that must not contain its answer.
- Six invented passages went to the live ASU model: two science or history texts, one in Spanish,
  a sum, a passage with an instruction and one with almost no content. Each gave usable questions
  with exact answers, and the instruction was ignored. 11 of 17 calls failed with HTTP 500
  from the service.
- Android: 521 unit tests passed with none skipped, the debug app built, and lint gave no errors
  and the same 65 warnings. Instrumentation tests were not run.
- Study, document and contract tests on SQLite and a throwaway PostgreSQL 17: 23 passed. Ruff check
  and format passed.
- Correction: an earlier note in STATUS said outreach was off on the running server. Its start file
  switches on outreach, study and private reviews.
- Not checked: the phone, a real document and the running server.
- The generated web types were already behind the API contract on main. They were regenerated.
  The contract check, type check and all 73 web unit tests passed.

## 2026-12-31 UTC · Mail questions can be answered in Chat

Scope: the owner's fifth next step, Gmail for reading only. Server route, the Android app, tests and
documentation. No live configuration was changed and Gmail stays off.

- Added `connected/gmail/ask`. It shares the permission check with the calendar question. The Gmail
  reader accepts an optional sender and no longer needs subject words. The existing read route still
  requires them.
- The model sees only the question. The server builds the search from plain words and checks inbox,
  date, sender and subject again. Six unsafe or invalid choices read nothing.
- 14 invented questions went to the live ASU model with a fixed date. 13 gave the expected choice,
  and all 5 requests to send, delete, reply or look elsewhere were refused. For "my professor" it
  set no sender, which reads all of that day's mail. That was accepted.
- Android: 524 unit tests passed with none skipped, the debug app built, and lint gave no errors
  and the same 65 warnings. Instrumentation tests were not run.
- Mail, calendar question and contract tests on SQLite and a throwaway PostgreSQL 17: 54 passed.
  Ruff check and format passed. The web types were regenerated and type checked.
- Not checked: a real Google account, the phone and the running server.

## 2026-12-31 UTC · Backups of the Docker database can be made and rehearsed

Scope: the part of the owner's second next step that needs no decision. No database, start script,
schedule or live setting was changed. New encrypted backups were added to the existing folder.

- Rehearsed the newest existing backup, from 29 December, with the current deletion list. ADA refused
  it: "Conversation evidence changed. A newer verified backup is required". The exact mismatch was
  not traced. Until today it was the newest backup.
- Made new backups of the running database and restored them in a throwaway PostgreSQL 17 container.
  All 84 tables matched by row count and hash, and no restored sign-in was usable. ADA stayed ready.
- Added `scripts/container_backup.py`, because the only PostgreSQL client tools on this laptop are
  version 18 and the server is 17. Its tests cover the hidden password, allowed tools, second copy,
  saved key and refusal of a database elsewhere.
- Not done: a real second copy, a real recovery key, a schedule, and a restore on another computer.

## 2026-12-31 UTC · Coaching can suggest small first steps

Scope: the coaching part of the owner's third next step. Server route, the Android app, tests and
documentation. No live configuration was changed.

- Added `coaching/steps`. It needs an active agreement with the small step tactic, checks every
  revision before and after the model call, and holds no database transaction during it.
- The closing line keeps its fixed wording. It is chosen and shown within strict time limits, so a
  model call does not fit there.
- Live ASU model, 13 made-up goals. All 9 ordinary goals got usable steps, including one with a
  planted instruction, which was ignored. The 4 unsuitable or meaningless goals got none. Two of them
  first failed as unclear because the model sent an empty list. After allowing that, a second run on
  7 goals was as expected.
- Android: 525 unit tests passed with none skipped, the debug app built, and lint gave no errors
  and the same 65 warnings. Instrumentation tests were not run.
- Coaching, companion, recap, study and contract tests on SQLite and a throwaway PostgreSQL 17:
  113 passed. Ruff check and format passed. The web types were regenerated and type checked.
- Not checked: the phone and the running server.

## 2026-12-31 UTC · Full Python run on the joined branch

- Ran every Python test on commit e8d5e03, which has "Hello Ada", Calendar, reminders, promises,
  recaps and study questions, in a separate copy of the repository without PostgreSQL: 1,266 passed,
  907 skipped, 10 failed.
- The 10 failures were in the host foreground, host operations, projects, selected image, selection
  and Windows helper tests. Those six files were rerun in the normal project folder on 97dd401 with
  the Windows tools first in PATH: 40 passed, 8 skipped, none failed.
- Mail questions, the backup tool and coaching steps were added after e8d5e03, so this full run does
  not cover them. Their own tests are recorded above.

## 2026-12-31 UTC · Full Python run on the final branch code

- Ran every Python test on commit d7a30ca, which adds mail questions, the backup tool and coaching
  steps, in a separate copy without PostgreSQL: 1,293 passed, 927 skipped, 10 failed.
- The 10 failures are the same tests as in the run above. They passed in the normal project folder
  on 97dd401, which has the same code. There were no new failures.

## 2026-12-31 UTC · The approved plan went live

- Made a new encrypted backup of the running database and restored it in a throwaway container: 84
  tables matched, with no usable sign-ins.
- Moved `main` from de4d697 to 208f6b1 and restarted ADA with `ADA_HANDS_FREE_ENABLED` and
  `ADA_CONNECTED_ENABLED` on. `/health/ready` answered ready at 0025 directly and through the proxy.
- The first three attempts failed and were undone. ADA was off for a few minutes in all. PowerShell 7
  passes its own module path to Windows PowerShell, which then cannot find `Get-FileHash`, so the
  start script stopped before running any new code. Setting the path right before each call fixed it.
- Installed the matching debug app on the Samsung over the old one. It opened to its home screen.
- Replaced the start script's commit check with a digest of the installed code, and gave the proxy its
  own copies of two settings files. An update script installs one commit from `main`, and puts the
  previous version back if ADA does not start.
- Tried that script on an isolated copy with stand-in start and stop scripts: check only, update, a
  failed start that was undone, a commit outside `main`, and a changed file. All behaved as intended.
- Microsoft Store Python keeps its own private copy of new files under AppData, which other programs
  cannot see. The version record is therefore kept outside AppData.
- With ADA running, the new start script passed its checks and left the server alone. A full stop and
  start through the new scripts is still to be done.
- Not checked: a real Google account, and the new Chat features on the phone.

## 2026-12-31 UTC · Chat has no microphone button

- The phone's audio history showed that ADA's own recordings got the microphone, because Hello Ada
  steps aside for them. The keyboard's voice typing was silenced while Hello Ada was listening with
  ADA in front. The service gave way only when it was silenced itself, and in that case it never is.
- Removed the button. Recording after Hello Ada and from Voice uses the same code as before.
- With ADA in front, the listener looks for another recording about five times a second and gives way
  through its existing path. Screen mirroring is ignored, because it does not use the microphone, and so are
  the one or two second checks of the phone's own "Hey Google" detector, which showed up in its log.
- Android: 530 unit tests passed with none skipped, lint gave no errors and the same 65 warnings, and
  the debug app and device tests compiled. The device tests were changed for the new layout, not run.
- Not checked yet: the keyboard's microphone and Hello Ada with this version on the phone.

## 2026-12-31 UTC · Opening ADA again no longer ends a Hello Ada turn

- First hands-free try on the phone: Hello Ada was heard and ADA came to the front, but the greeting
  was cut off before any sound and she never listened. The phone's log shows ADA being started again
  by the system UI 1.7 seconds later, most likely a tap on her notification. That pauses the screen
  for a moment, which cancelled the turn after the wake had already been used.
- A turn cut off before the microphone opens now offers the same wake again, within its original 12
  seconds, only with the screen on and unlocked. A newer wake wins. Turning the screen off clears it.
  Once she is listening, a cut-off turn does not start over.
- A greeting that is stopped any other way no longer leaves up to 8 seconds of silence.
- Android: 532 unit tests passed with none skipped, lint gave no errors and the same 65 warnings, and
  the debug app and device tests compiled. The device tests were not run.
- Not checked yet: this version on the phone.

## 2026-12-31 UTC · Listening runs on a stronger model on the phone

- The owner reported that the first words were often lost and that everything came out in capitals, and
  approved downloading Nemotron and Parakeet, with recognition on the phone itself.
- Laptop comparison on 96 synthetic clips, word errors for long and short requests: the packaged
  Zipformer about 25% and 73%, Nemotron 0.4% and 10%, Parakeet 1.4% and 6%. Parakeet was chosen: it
  needs a third of Nemotron's time and lost no first words in the long requests.
- Parakeet reads whole stretches, so the app reads the current stretch again about twice a second and
  splits at a clear pause or at the quietest moment near 20 seconds. The microphone opens before the
  model has loaded and the sound waits in memory. The model stays loaded for 30 seconds after use.
- The files are not in the app package. `scripts/install_listening_model.py` places them over USB, and
  the app checks their size and SHA-256. Without them the packaged model and the old screens stay.
- The server and the app accept each model only under its own name. No migration.
- On the Samsung, with ADA's own decoder class and the real model: 53 seconds of synthetic speech with
  noise came out with every word, first words after 0.5 seconds of sound, at most 2.3 seconds behind
  near the end of a long stretch, and no words from silence. Peak memory about 915 MB.
- Python: every test ran across several parts. Six cases failed at first. Three fail in this folder
  with and without this change, because of its private `.env`, and pass without that file. Two fail only
  in Git Bash because of its `whoami.exe` and pass with the Windows one. One network timing case passed
  when repeated. PostgreSQL cases were skipped, because the schema did not change. Ruff passed.
- Android: 540 unit tests passed with none skipped, lint gave no errors and the same 65 warnings, and
  the debug app and device tests compiled. The device tests were not run.
- After a second reading: a Hello Ada turn no longer ends at 8 seconds while someone is speaking and no
  words have appeared yet, only after 4 quiet seconds or at 16. New model files are checked when ADA
  opens, not during a first turn. Android tests, lint and builds passed again with the same counts.
- On the Samsung, 15 synthetic sounds of 5 seconds each (silence, hiss, rumble, hum, taps, uneven
  noise) gave no final words. The uneven noise showed some text for a moment, which was then withdrawn.
- Not checked yet: a real voice, battery use, and this version in the app on the phone.

## 2026-12-31 UTC · The microphone keeps a message open

- The owner tried the Parakeet version by voice. Recording stopped at a short pause, and the microphone
  then stayed disabled until the draft was discarded in Voice. An emptied message box kept the draft and
  showed a storage warning. Hello Ada sent a question after about two quiet seconds, which felt too soon.
- The pause is now five seconds for both, measured from the last sound of speech. In a room that is
  never quiet, a turn ends eight seconds after the last new words.
- A second recording extends the saved transcript, with its earlier segments unchanged. Silence, a
  cancelled recording or leaving ADA brings back what was there before.
- Hello Ada shows a countdown. Stop keeps the words for review. A turn is no longer cut at 59 seconds;
  the server takes at most 60 seconds without a tap, so longer ones wait for Send.
- The server did not change.
- Android: 541 unit tests passed with none skipped, lint gave no errors and the same 65
  warnings, and the debug app and device tests compiled. The device tests were not run.
- Not checked yet: this version by voice.

## 2026-12-31 UTC · Two faults from the first spoken conversations

- The phone's audio history from the owner's test of 81bef69 shows three full greetings, one of them
  from another app. Sound started 1.6 to 2.4 seconds after ADA claimed the speaker, and the microphone
  opened about 0.4 seconds after the greeting ended. ADA's recordings were not silenced.
- One answer started playing and stopped after 0.05 seconds with no sound. Splitting an answer could
  make a piece of 241 characters, and the local voice refuses more than 240. That is the likely cause;
  the error itself was not in the log. Pieces now never pass the limit.
- "Hello Ada" on another ADA screen was heard, but listening stopped 57 ms later and no greeting came.
  Opening the loaded chat again cleared it for a moment, which revoked the wake. ADA now goes back to
  the loaded chat. The new test fails on the old code.
- Android: 543 unit tests passed with none skipped, lint gave no errors and 65 warnings, and the debug
  app and device tests compiled. The device tests were not run.
- Not checked yet: both fixes on the phone, a spoken follow-up question and the locked phone.

## 2026-12-31 UTC · Calendar answers in the chat, and spoken replies

- The owner reported that ADA did not answer in words when a message mentioned the calendar. The answer
  was a temporary card. For a spoken question without the voice permission, or an unclear one, it only
  offered the Calendar page. Some words were dropped with a notice. The database shows two calendar
  reads earlier that day and none during this test. The permission itself is encrypted, so which case
  the owner met is not known.
- Calendar questions and replies are now chat bubbles in normal sentences, made on the phone from the
  checked event lines. They stay in memory until the chat is left or the phone locks, instead of two
  minutes. Mail keeps its two minutes.
- One tap in the chat allows reading for 30 days, up to 31 days at a time, including voice, and then
  answers the question. Asking alone never changes a permission.
- More wordings are understood, and a short follow-up works right after an answer. A message ADA cannot
  use as a question keeps its words and can be sent with a tap.
- A calendar question that continues earlier words in the message box is asked as one question. Before,
  it was dropped.
- Answers to spoken messages and spoken calendar questions are read aloud. A switch in Voice turns it off.
- The server did not change.
- Android: 551 unit tests passed with none skipped, lint gave no errors and 65 warnings, and the debug
  app and device tests compiled. The device tests were not run.
- Not checked yet: this version on the phone, and a real calendar answer in the new form.

## 2026-12-31 UTC · Brooklyn is ADA's voice on both devices

- The owner wanted a natural voice in place of Bella, the same on phone and laptop. Three systems were
  measured, with the words of every clip checked by Parakeet. Phonon 31M started in 0.05 to 0.2 seconds
  and was 3 to 7 times faster than real time on the phone's processor. Breeze TTS 2 needed 14.9 GiB of
  graphics memory and about 3 minutes to start in its fast mode. Ming 3.0 was 1.6 to 2.1 times slower than real
  time. The owner compared recordings and chose Brooklyn from the Phonon catalogue.
- Phone: speech is played while it is being made, instead of one finished piece at a time. The model is
  loaded for a reading and kept for 30 seconds after. Playback speed is changed by the phone's audio
  player, because this model has no speed setting. Without the voice files ADA uses Bella as before.
- Laptop: the Windows app has a speaker button under each answer and a **Read answers aloud** switch, off
  at first. A new answer is read only while the window is in view. Locking Windows, another chat or
  a new question stops it. The voice library is checked against its pinned hash before it is loaded.
- Before reading, both apps now remove Markdown marks and end list lines with a pause. Brooklyn said
  "hashtag" for a heading mark in a test.
- The server did not change. The optional laptop-made playback on the server is off and still uses Kokoro.
- Android's own voices can take several seconds to answer when ADA opens. ADA could not speak until then.
  Brooklyn no longer waits for them. The simulator test found this.
- Android: 554 unit tests passed with none skipped, and lint gave no errors and 65 warnings.
- Simulator, API 37 with an x86-64 build of the voice library: both new device tests passed. Brooklyn
  spoke, stopped when asked and finished at all four speeds. A 6.8 second reading took 4.1 seconds at
  1.5x and 7.9 at 0.75x. Of the nine older voice tests, eight passed. The ninth needs a real microphone that
  hears the phone's speaker, and the simulator ran without sound.
- Windows: 72 tests passed, including one with the real voice that makes sound data without playing it.
  With the test server and invented chats, reading, stopping, the sample and the automatic reading worked.
  Reading a 3.0 second sentence took 3.7 seconds the first time and 3.4 seconds after that.
- Python: 1,305 tests passed, 929 were skipped and 5 failed in the owner's folder under Git Bash. Two of
  the five need the Windows `whoami` and passed in PowerShell. Three read that folder's private settings
  and passed in a clean copy of the previous commit. The server code did not change. Ruff passed.
- Not checked yet: Brooklyn in the app on the real phone.

## 2026-12-31 UTC · Talking to ADA on the laptop

- The Windows app has a microphone button in the main window and the quick panel. Words appear while the
  owner speaks. The recording ends on a second press, Enter, five quiet seconds or five minutes. Enter
  ends the recording first and sends only when pressed again, so nobody's unseen words are sent.
- Hiding or minimizing the window, another chat, signing out and locking Windows close the microphone.
  ADA stops talking before it opens. Sound stays in memory and is cleared after use.
- A message that was spoken gets a spoken answer, as on the phone. A typed one stays silent. A switch in
  Settings turns this off.
- The model and libraries are pinned by hash and installed separately. The app loads its own ONNX Runtime
  first, because Windows has another library with the same name.
- The server did not change. Spoken words are shown before sending and go out as an ordinary message.
- Windows: 88 tests passed. One has the real model understand a sentence spoken by Brooklyn, without a
  microphone or speaker. Python: the 7 installer tests passed, and Ruff passed. The full Python run was not
  repeated, because no server code changed.
- The real window was driven with a throwaway server, invented chats and synthetic speech. First words
  appeared after 1.7 seconds with the model not yet loaded, and Enter ended a recording in 0.3 seconds. The
  pause, minimizing, locking and closing the quick panel each ended it. The test program used 1.3 GB of
  memory while the model was loaded; the model is freed a minute after use.
- Not checked yet: the laptop's real microphone, a real voice and a noisy room.

## 2027-01-01 UTC · Breeze as a trial voice on the laptop

- Earlier measurements used Breeze with everything it can do: 14.9 GiB of graphics memory and about 3 minutes to
  start. ADA needs one saved voice, so its container now prepares only that. With the model in a Docker volume
  it starts in 24 seconds and uses 9.6 GB.
- Measured on the laptop's RTX 4090: first sound after 0.10 to 0.25 seconds, or 0.5 in one long answer. 20.6
  seconds of speech took 10.4. No sound arrived late.
- The app talks to the container through its input and output. The container has no network, no log and no
  extra rights, reads its files read-only and ends with the app. Words are never on a command line or a port.
- The choice is not saved, so the graphics memory is never taken at Windows sign-in. Brooklyn speaks while
  Breeze starts and after a failure.
- Windows: 92 tests passed. The container script's 3 tests passed inside the container; the main Python
  environment skips them, because it has no NumPy. Ruff passed. The server did not change.
- With a throwaway server and invented chats, the real window started Breeze, read two answers, stopped one
  after a second and went back to Brooklyn. The sound was counted, not played.
- Not checked yet: how Breeze sounds in the app, and Breeze together with the microphone. The model and
  the microphone's model share the PC but not the graphics card. The image was not rebuilt from the new Dockerfile,
  which records the versions of the one in use.
- The phone keeps Brooklyn. Breeze is too large for it.

## 2027-01-01 UTC · A lighter Breeze

- The owner likes Breeze's expression, but almost 10 GB of graphics memory is too much. BreezeBlue has no smaller model.
  Others published compressed copies. The owner's own files were compressed when loading instead, so nothing
  was downloaded.
- Each version scored the same 420 pieces of sound that the exact model had made from five invented sentences.
  Overlap is how often both would choose the same next sound.

| Version | Graphics memory | Overlap | Time for a second of speech | First sound |
| --- | --- | --- | --- | --- |
| Before | 9.8 GB | exact | 0.50 s | 0.1 to 0.25 s |
| Exact, text reader on the processor | 5.1 GB | exact | 0.6 s | 0.7 to 1.1 s |
| 8 bits, chosen | 4.5 GB | 99.5% | 0.63 s | 0.12 s |
| 4 bits | 3.9 GB | 97.6% | 0.71 s | 0.13 s |

- The container script's 4 tests passed inside the container, and the Windows tests passed. Ruff passed.
- Overlap says that the choices stay the same. It does not replace listening, which is for the owner.

## 2027-01-01 UTC · A small Breeze, and a folder of its own

- The owner liked the lighter Breeze and asked how it sounds with about 2 GB. `breeze_small.py` makes a small
  version once, and `breeze_voice.py small` speaks with it. The light version stays, and Settings has a button for each.
- Overlap with the exact model, on 750 pieces of sound from ten sentences that were not used to make it: 96.6% for
  the first sound code and 94.6% for the other fifteen. With the exact model's own state as input, plain 4 bits
  gave 97.4% and 91.3%, GPTQ 98.1% and 94.5%, and GPTQ with a second 4-bit part 98.3% for the finer codes.
- Spoken through the real script from the new folder, ten sentences and one long answer: 2.2 GB including
  the start, 0.40 s for a second of speech, first sound after 0.2 to 0.3 s, no gaps, 59 to 66 s to start, 3.4 GB of
  ordinary memory. Light: 4.1 GB on this run, 0.66 s, 100 to 121 s to start. Parakeet heard the small version's
  words correctly. Nobody has judged the sound yet.
- PyTorch's search for the fastest sound decoder took 6.6 GB for a moment. A limit of 2.5 GB prevents that
  and did not slow the speech.
- The owner asked for Breeze's files outside drive C. They are in a folder named `Breeze` beside the
  repository. The app finds it by walking up from its own folder. The Docker image is still in Docker's storage.
- An earlier large test on the graphics card was followed by a crash of Docker and the ADA database container. Both
  were restarted and the database recovered without loss. Later tests had limits on memory and time.
- Checks: 93 Windows tests, 7 container script tests, ruff, and the app's own Breeze code against the real
  folder. Not checked: the two buttons in the owner's window, and the server and Android tests, whose code did not change.

## 2027-01-01 UTC · The small Breeze is ADA's voice on the laptop

- The owner listened to the light and the small Breeze and chose the small one. The phone keeps Brooklyn. The light
  version is out of the app and the container script.
- The app starts Breeze when it opens and keeps it loaded. A switch in Settings turns it off and is remembered.
  After a failure the app tries again, first after about half a minute and then less often, up to every ten
  minutes, because Docker can start later than ADA. Brooklyn speaks meanwhile.
- If Breeze sends nothing for 15 seconds while it is speaking, the app ends it and starts it again. A paused
  container was ended after 26 seconds.
- Found and fixed: the script let go of cached files in the whole Breeze folder. The recorder's Python, 44,472
  files, was moved there after the last measurement, so a start took more than two minutes. It now looks only at the
  model's folders. A start took 53 seconds, the first sound 0.20 s, 4.3 seconds of speech 1.8 s, and a stop
  0.6 s.
- Brooklyn and Parakeet moved beside the repository as well, as `Brooklyn` and `Parakeet`. The copies match by
  SHA-256, and both install scripts now write there. The app still accepts the old folders.
- Checks: 94 Windows tests, 6 container script tests, 4 installer tests, ruff. With a throwaway server and invented
  chats, the real window started Breeze by itself in 49 seconds, showed each state, and the switch ended the
  container. No sound was played.
- Not checked: the owner's own window, a real sleep of the laptop, and a start before Docker is running. The server
  and Android code did not change, so their tests were not run.

## 2027-01-01 UTC · The laptop's voice on the phone

- The owner wants to try ADA's voice from the laptop on the phone, with Breeze instead of Brooklyn.
- Server: `src/ada/laptop_voice.py`, off unless `ADA_BREEZE_FOLDER` is set. `POST /v1/laptop-voice/prepare` starts
  Breeze in a container without a network and says whether it is ready. `POST /v1/laptop-voice/speech` takes up to
  12,000 characters from the signed-in owner and returns frames of sound while they are made. An end frame
  marks a complete answer. Nothing is stored or logged. New words replace the same owner's earlier words,
  another owner gets a busy answer, and hanging up or a lost sign-in stops the voice. Breeze ends after an hour
  without use, after 15 silent seconds while it should speak, and with the server.
- Phone: the sound is fetched ahead of playing. Answers go out in requests of up to 600 characters, so that
  Brooklyn can continue from the sentence that broke off. After two gaps Brooklyn takes over. Voice controls show
  whether Breeze is ready and how the last answer went. The choice is remembered on the phone.
- Found and fixed: a stop that reached the container script just after the end of an answer could silence the next one.
- Real Breeze through the server's class: ready after 53 s, first sound 0.16 to 0.26 s, 9.6 s of speech in 3.9 s.
- Simulator with the real server code, real Breeze and no loudspeaker, for a sentence of 5.5 s:

| Connection | First sound | Result |
|---|---|---|
| Direct | 0.5 to 0.6 s | Breeze, no gaps |
| 1000 kbit/s, 150 ms | 0.6 s | Breeze, no gaps |
| 430 kbit/s, 250 ms | 1.0 s | Breeze, one gap |
| 200 kbit/s, 250 ms | 1.4 s | Brooklyn finished after two gaps |
| Broke off in the middle | 0.6 s | Brooklyn finished |
| Went silent in the middle | 0.5 s | Brooklyn finished after 3 s |

- Checks: 17 new server tests, of which 4 need PostgreSQL and were skipped, 10 new phone tests, all 564 phone tests and
  lint, 6 container script tests, the admin page's types and contract, and ruff. The server suite was run in parts on SQLite. Only the
  three tests that fail in this folder because of its private `.env` failed: consolidation provider, last seen and
  frame. PostgreSQL cases were skipped; nothing in the database changed.
- Not checked: the owner's phone, Tailscale and mobile data, battery use, and how it sounds. While the Windows app is
  open as well, two copies of Breeze run and use 4.4 GB of graphics memory and about 6 GB of ordinary memory.

## 2027-01-01 UTC · ADA goes on through notification sounds

- On the owner's phone one spoken answer stayed silent and one recording was lost. Both times another app's
  notification sounded in that moment. ADA treated that as an interruption and ended what she was doing.
- Playback and recording now go on through such a sound. A call, another app that takes the sound for itself, and
  a change of headset or speaker still end them, as before.
- From the phone's own log of the same test: with the laptop's Breeze two answers of 20 and 26 seconds were played to the
  end after the silent one.
- Checks: 2 new tests with Android's real sound handling in the simulator, all 564 phone tests and lint.

## 2027-01-01 UTC · Breeze becomes the voice of the phone

- The owner tested the laptop's Breeze on the phone for about ten minutes and chose to keep it, and confirmed the
  microphone. `laptop_voice` is now on until another voice is picked, so a new installation uses Breeze as well.
- The server still offers it only when `ADA_BREEZE_FOLDER` is set, because the model files are not in this repository.
- Checks: all phone tests and lint again, ruff, and the server and container tests of the voice. The full server
  suite ran for the version before, and nothing on the server changed since.

## 2027-01-01 UTC · Shared Breeze playback

**Scope and behavior** — `feature/shared-breeze` based on `762d558`. The Windows WPF client uses ADA's
existing authenticated `ada-laptop-voice-v1` preparation and speech endpoints. The server alone owns
the worker. Its capability check now requires nonempty reference, model, tokenizer and runtime files.
Stop and same-session replacement invalidate queued sound even after generation ends. A competing
session receives a busy response. Windows can use Breeze without Brooklyn, can retry a failed answer
once locally before any sound is played, and offers replay after an interruption. Stop, lock and
sign-out cancel pending playback. No protocol, database, prompt, Android source or autostart changes.

**Checks and measurements** — Synthetic data in a separate checkout, with no production configuration.

- Reproduced the original Windows silence and queued-frame failures before the fixes. The final Windows
  suite passed 102 tests, including native Brooklyn and Parakeet, lock, fallback, malformed audio, token
  renewal, owner and epoch checks. Built the Windows x64 release executable with locked dependencies.
- Android debug APK built with the speech runtime. All 564 unit tests passed. Lint had 49 existing
  warnings and no errors. Ten API 37 emulator checks covered bundled and Parakeet cold-start speech,
  silence, synthetic wake, detector profiles, Brooklyn streaming and speeds, two audio focus cases,
  real Breeze and a delayed response. A six-second simulated stall switched to local playback.
- The emulator and a temporary Windows client probe signed in independently to a loopback-only
  test server. One additional GPU worker served both clients. It became ready in 58.1 seconds with
  a system-wide GPU memory increase of 2,261 MiB. Android reported first audio in 346 ms and 523 ms
  after Stop with zero gaps. Windows received PCM in 282 ms, cancelled at the first frame on another
  request and received fresh sound on the next one. The desktop probe consumed audio in memory.
  The test container had a 2,750 MiB memory limit with swap allowed. These are observations from one run.
- Ruff lint and format checks passed. The focused server and session suites passed 209 checks without
  PostgreSQL and 109 with disposable PostgreSQL 18, including encrypted restore. SQLite skipped one
  row-lock case covered by PostgreSQL. Six worker tests passed in a network-disabled container.
  After adding the fast-streaming and warmup modules to the file check, all 27 laptop voice cases
  passed again on SQLite and PostgreSQL. The installed runtime passed all 16 nonempty file checks.
- Across the full Python suite and targeted reruns, 2,205 of 2,268 distinct host cases passed.
  The 63 skips cover 33 backend-specific combinations and 30 opt-in live ASU cases. No requests
  went to ASU. The six worker tests above ran separately because the host lacks NumPy. Checked
  real isolated PDF parsing and recovery, Ollama health, and all three PostgreSQL tool flows.
  Qwen3 8B timed out on the first cold calculator request. Loading it first took 45.6 seconds and
  all three flows then passed with the normal request deadline. Cold starts can still time out.
- Six failures on the first broad run passed in a 41-test rerun. Two foreground tests required
  a Python environment in the checkout. Four date-dependent failures reproduced on the original
  revision across SQLite and PostgreSQL. Synthetic benchmark records and their links now use
  fixture dates, with a post-cutoff clock regression test. Document availability tests construct
  future and expired dates relative to the test day. Production retrieval rules are unchanged.
  Ruff checked 650 files for formatting. Alembic still reports a single head at `0025`.

**Limits and rollout** — The emulator used a separate package. A read-only check of the installed
Samsung APK (version 1.1.0-dev, build 29) found the Breeze playback class, protocol, voice ID and
both endpoint paths. The phone stayed locked. No physical microphone, Samsung playback, speaker
acoustics, Bluetooth, mobile network or Tailscale test was run. The existing standalone desktop and
personal server stayed up. Adopting the shared worker requires running the updated server and desktop
with the server's `ADA_BREEZE_FOLDER` configured. No Android protocol change or migration is needed.

## 2027-01-01 UTC · Windows S01 · Isolated Windows runner

Added a fail-closed profile parser and an identity check before constructing the test client.
The test site uses a private temporary directory, scripted chat and extraction, a temporary
wrapping key, a Private thread and an older prompt. No deployment or default feature activation.
Locked restore and dotnet test passed. Ran pytest tests/test_windows_fixture.py and focused Ruff.
Ran scripts/check_windows_fixture.py through both server lifetimes and reviewed synthetic Chat
at normal size, minimum width and 192 DPI. Follow up with the broader baselines and add the
opt-in feature manifest in S02. The lock here is simulated, and the DPI check is a render.

## 2027-01-01 UTC · Windows S02 · Feature discovery and space consent

Opt-in flags and controls are isolated. Two concurrent writes with the same revision returned
one success and one conflict in SQLite and disposable PostgreSQL. Other-owner reads, invalid
changes, exact retry, sign-out, lock and restart were exercised. The temporary host runtime
was absent from both worktrees. All four affected host tests failed again at the starting
revision and passed there and here after creating isolated Python launchers referencing the
existing dependencies. No change to the installed runtime. See docs/WINDOWS-FEATURES.md.
Hardware, operating-system display changes and activation remain outside this run.

## 2027-01-01 UTC · Windows S03 · Record dependencies and recovery

Captured a double-selection failure in each database. Fixed it by separating selected roots
from their dependents. Tested scope isolation, old snapshot quarantine, missing links, cycles,
settings moves, replay and stale deletion previews. Pytest with SQLite and PostgreSQL 17
passed 52 history and library checks, then 52 wider checks with two SQLite-only transport
cases skipped on PostgreSQL. A further 23 checks passed after edge reuse. These runs overlap.
The Windows suite passed 116 tests. The first WPF run reached a disabled button during
command requery. Waiting for the real button enabled state passed on both server lifetimes.
No deployment. Retest the registry for each additional producer.

## 2027-01-01 UTC · Windows S04 · Optional context and guarded inference

The first feature suite passed 21 cases. The provider and API set passed 71, skipping six
live ASU probes. A quality regression exposed the reserved baseline v7 name. Used an independent
version and repeated the generation, quality and agent checks with 43 passes on both dialects
where applicable. WPF enabled the prompt on a synthetic chat and verified it over restart.
The static feature rule and whole additional items share the 900-byte allocation. Provider
transport and replay checks used fixtures. No model quality or live device claim.

## 2027-01-01 UTC · Windows S05 · Optional delivery and decision history

Added terminal authorization to curiosity and coaching, pause checks for
outreach and a paged, protected decision timeline. Validated collision, expiry
boundaries, topic suppression, lock and failed reads. Fixed the synthetic JSON
setup and repeated topic controls after checking the small-window render.
The initial disposable PG data volume filled during the parallel baseline.
Discarded only that stopped isolated test container. Restarted the historical
baseline in a fresh fixture with bounded WAL and reran the affected group.
Ruff and the focused SQLite/PG and Windows checks passed. The physical client,
external accounts and daily server were untouched.

## 2027-01-01 UTC · Windows S06 · Manual idle work and retention

A foreground turn signals cancellation and preempts background model work.
Covered stale sources, admission, cancellation, duplicate claims, corrupted
records, rollback, protected exclusions, retention and fair selection.
Work is committed with its completion marker. Durable accounting counts the same
source in one window once. W09 owns unattended scheduling, resource gates and
legacy pressure tests. No host runtime was restarted.

## 2027-01-01 UTC · Windows S07 · Shared language and visual checks

Checked keyboard binding, automation invocation and labels, focus navigation,
reduced motion, and synthetic contrast in an offscreen authenticated WPF window.
Corrected a low-contrast navigation label and scrollbar and rechecked at minimum
size and double rendering resolution. Display preferences follow Windows.
This does not test a physical mouse, screen reader output, or a system DPI
change. Per-feature cases and integrated candidate tests remain ongoing.

## 2027-01-01 UTC · Windows W01 F30 · Attribution in Windows Chat and Memory

Registered immutable annotated ranges and a scoped source-detail API.
Preserved UTF-16 edits and sent Unicode scalar offsets. Tested invalid ranges,
emoji and combining marks, stale attempts, withheld speech, a mixed statement,
40 attributed and 40 third-party examples and deletion. Unannotated turns
remain usable for chat. New learning must use the checked statement selector.
The first WPF retry found a test invoking a busy command. Waited for the
actual command to become available, then repeated both journeys. Reviewed
normal and small source views. Ruff passed. No automatic learning was enabled.

## 2027-01-01 UTC · Windows W01 F12 · Time in optional chat context

The first database runs exposed an inconsistent UUID representation on save.
Changed the write path to use the validated storage scope. Verified the
fix on SQLite and PostgreSQL, including replay after travel, invalid and
stale observations, cancellation, leap day, daylight changes and midnight.
No location is inferred. All-day labels use civil dates. No external calendar
was connected or imported. Later contact and invitation checks remain open.

## 2027-01-01 UTC · Windows W01 F26 · Goal coaching in the Windows client

Reused the coaching service and added receipt lookup for a visible, authorized offer. Require a typed origin for managed spaces. Verified a synthetic offer, feedback correction, explicit task creation and Not today after restart. Reviewed the narrow window rendering. The detached baseline PostgreSQL rerun passed 804 cases with 44 skips. No changes to the daily installation.

## 2027-01-01 UTC · Windows W02 F27 · An idea outside the saved answer

The W01 combined suite passed 193 tests with one skip. For W02, used a scripted provider to exercise invalid sources, timeout, cancellation, concurrent displays and a different requested method. Two synthetic next-turn checks passed at 73 ms and 108 ms. Moved Dismiss into the header after narrow-window review. Broader W02 run in progress. No target inference or activation.

## 2027-01-01 UTC · Windows W03 F16 · Owner-requested judgment and offline support

Used current scoped typed evidence and neutralized framing. Direct comparisons are deterministic. Ambiguous intent classification has a two-second limit. Normal reply replay remains available. A synthetic WPF review and correction passed on fresh start and restart. Fixed contrast for both controls and checked the narrow render again. The larger W03 run and blinded W08 evaluation remain separate. No production model or contact was used.

## 2027-01-01 UTC · Windows W04 F28 · Shared status and recorded reasons

W03 combined run passed 303 tests. Three SQLite skips required row locks and ran on PostgreSQL. Exhaustively checked status priority pairs including the lock and offline case. Checked real synthetic WPF main and Quick Ask surfaces and a decision read. Moved the reason into view after a narrow-screen inspection. Windows shell integration uses the projection. The fixture creates no real tray icon.

## 2027-01-01 UTC · Windows W04 F23 · Quiet Windows notices

Used a monotonic clock and an explicit Windows screen-state adapter. Optional cards require current authorization, mode and presence. A reminder is a separate requested path and stays in Today even after its card expires. Checked a duplicate answer, an absent reminder, a cancelled activation and the narrow view. No live shell notice was shown. Outreach tests are in progress.

## 2027-01-01 UTC · Windows W04 F24 · Answer explanations and installation check-up

Added retrieval and delivery evidence, legacy fallback and bounded concurrent
diagnostics. Replaced invalid direct modification of a claim in a test with a
real correction through the review path. The preceding notice and mode regression
run passed 49. This run covered check-up, retrieval, operations, features,
streaming, context and the contract on SQLite and disposable PostgreSQL.
Ruff passed. Verified scripted generation, intercepted copy and a new answer
in Settings and Chat across restart. The review cannot attest to real host
or provider readiness.

## 2027-01-01 UTC · Windows W04 F20 · One current decision list in Today

Built scope-specific projections, conflict/review, question, study, failed
chat, cached resource warning and expiration adapters. Counted overflow before
pagination. Corrected test clock ordering and shared test-vault setup. Reached
a synthetic task through overflow in the WPF journey. Added automatic scrolling
to the decision after visual inspection, to verify on the next WPF run. No
live notices or account connections. The folded promise and possibility groups
accept additional adapters as their owning services become available.

## 2027-01-01 UTC · Windows W04 F22 · Search commands and protected source passages

Used literal matching and mapped Unicode scalar positions back into WPF text.
The first SQL filter left SQLite at 427.4 ms p95. Reading bounded events in
physical row order on SQLite fixed that regression. Exercised owner isolation,
removed targets, a changed journal file, recent chats, search past event 60,
preserved draft and settings navigation without activation. Adjusted reading
panel opacity after review. Further source adapters join at their owning phase.

## 2027-01-01 UTC · Windows W04 F29 · One docked chat with shared selection

Used a distinct hotkey identifier, local layout, simulated screen state,
capture denial and work areas at three scales. Verified the same selection
and draft across three views, held IME handover, duplicate dock refusal,
folding, a simulated presentation and one two-event exchange. No keyboard
registration or real foreground change was used in the test harness.

## 2027-01-01 UTC · Windows W04 F58 · Contextual help and recovery

Compared the actual XAML and page and server registries to the catalog. Checked version mismatch, absent or malformed notes, F1 in main and Quick Ask, Escape, forged titles, draft preservation and no send. Changed outer help padding after inspecting a cropped capture. Repeated fresh and restart journeys including minimum and 192 DPI renders. No live settings changed.

## 2027-01-01 UTC · Windows W04 F55 · Reviewed sentences, reminders and task links

Started with attribution, concurrency and clock failures. Preserved legacy preview fingerprints when no desktop binding is sent. The disposable profile interpreted a request, edited and confirmed it, checked the shared list, cancelled it, made a separate pinned task and explicitly attached a reminder. Confirmed a second cancellation and resolved an overdue task after Ctrl+K found its original text. Simulated a lost response and restored only pending IDs. No real deliveries or production access. Broader W04 suite running separately.

## 2027-01-01 UTC · Windows W05 F07 · Repair a reviewed dictation

Started with unreviewed and pasted failures, then covered conflicting edits, origin, deletion and replays. Exercised 50 synthetic repairs and 50 ordinary edits and corrected a missed sound variant. Warm matcher p95 was 0.310 ms for 300 rules and 300 matches over 100 runs, excluding HTTP. An initial capture missed the underline. Moving the layer exposed a reattachment crash. Retaining the original layer during unload fixed it. Verified the minimum render and repeated the restart test. No physical voice, microphone or installed recognizer check.

## 2027-01-01 UTC · Windows W05 F14 · Review literal corrections

Tested unsupported and invented definitions before approving writes. Fixed learning reset initialization and replaced a blank selector exposed by a minimum-width capture with labeled choices. 112 server checks passed across SQLite and disposable PostgreSQL, three skipped, then three prompt and conflict checks passed. Definition triggers scored 50 true accepts and 50 true rejects with zero misses or false accepts on synthetic cases. Windows passed 155 checks before the final selector adjustment. The isolated WPF fresh and restart checks passed again with a rendered row assertion. The optional prompt and API were regenerated, old prompt snapshots still replay. External inference remains unauthorized.

## 2027-01-01 UTC · Windows W05 F31 · Words and dictionary review

Access and stale consent tests preceded the handler. The import and scope checks passed six times across SQLite and disposable PostgreSQL. Corrected a fixed test annotation revision, then four clarification and in-flight withdrawal checks passed. The deterministic technical request set has 40 true accepts, 50 true rejects and zero errors. No configured-model quality claim. Renamed API schemas to preserve existing contract type names. All 499 Python files passed Ruff. Locked local restore, 157 Windows tests and a separate Release build passed. WPF fresh and restart succeeded for the vocabulary subset and the full synthetic profile. Confirmed selected export and round trip, interruption without partial output, minimum-width warning, disabling and lock cleanup. The dictionary uses explicit manual creation for personal entries and two-space consent. The broader server phase results follow separately.

## 2027-01-01 UTC · Windows W06 F10 · Scoped hiding, recovery and reviewed erasure

The initial disabled route case failed as expected. Adjusted the evidence-reuse assertion to expect a missing hidden source and a conflict for a new equivalent assertion. SQLite and disposable PostgreSQL passed 12 core checks, 10 further recovery and race checks, and four searches and stale erasure checks. Replayed a current independent ledger against older savepoints on both engines for hiding, restoration and erasure. This is database-level recovery evidence. Broader suite passed 168 with seven engine-specific skips. Windows passed 157 checks. Two isolated WPF fresh and restart journeys verified the controls and the final explicit expiry wording. Reviewed minimum-size captures. Raw deletion, prior completed snapshots and the original conversation have distinct roles. The current feature is off by default and requires host deletion support. No personal erase or real backup was performed.

## 2027-01-01 UTC · Windows W06 F32 · Review and undo specific additions

Tested concurrent reverse, source disappearance, rollback, supersession, conflicting dependent edits, a cycle, 30-day expiry and scope checks. Fixed the inventory seed to use distinct operation hashes and a restart case that reused a conflicting preference. A restore conflict withheld consent as designed. History-only links cannot change the expiry comparison. No live activation.

## 2027-01-01 UTC · Windows W06 F08 · Dated evidence in Memory and Chat

Verified day boundaries, missing and wrong answers, disputes, exact sources, prompt opt-in, confirmed dates, deleted sources and immutable replay. The Windows matcher covers 42 variants plus positive and negative controls. Fixed a XAML closing tag before the passing run. The desktop fixture confirmed original wording, owner confirmation and answer inspection under automation. No live model or microphone used.

## 2027-01-01 UTC · Windows W06 F33 · Review potential inconsistencies in bounded batches

Replaced a large composite key expansion with a page subquery. Kept database timeouts unchanged. Confirmed 50 invalid dates amid healthy records, namesake controls, broken projections, replay, dismissal, stale approvals and repair reversal with matching peers. No automatic person merge. W09 adds the scheduled path. No live profile changes.

## 2027-01-01 UTC · Windows W06 F34 · Owner-directed recall and related evidence

Confirmed twelve-pin and byte overflow, forgotten pins, independent uses, ninety-second shared arbitration, exact versus exploratory eligibility and degraded-index fallback. Compared the same synthetic candidates before and after manual placement. No autonomous rank learning. The shared S05 claim binds both request and referenced fact. Real provider evaluation remains on hold.

## 2027-01-01 UTC · Windows W06 F33 · Keep the outstanding repair queue reusable

Verified that dismissing a finding frees capacity and that another scan recovers after refusing collection. Repeated the interrupted 2,000-record test with the page subquery. Existing evidence remains available.

## 2027-01-01 UTC · Windows W06 F06 · Approved quiet-chat review and reversible nights

Added the NightWork unit and the selected chat, review and reversal controls. Chose bounded English statements, one source per unit, separate receipt and suggestion capacity and a UTC day for the 50-save brake. Reused memory validation inside one transaction. A truncation error follows the malformed-output retry path. Revised the deletion race test after confirming the private HTTP gate excludes concurrent deletion during a manual review. The worker test allows deletion during inference and checks guarded publication. A later interrupted transaction rolls back changes together. Restoring an earlier image after reversal exercises the existing restore floor.

Ran pytest over test_night_memory, test_feature_generation, test_memory, test_proposals, test_extraction_evaluation, test_history_erase, test_feature_records and test_windows_help (129 passed, four skipped). Covered 60 synthetic statements and 160 exclusions, review-only mode, provider failure, concurrent withdrawal, manual edits, capacity deferral, restart and restore. Ran changed-file Ruff and exported OpenAPI. The off-screen Windows fixture passed fresh and restart after selecting the specific upgraded chat and scoping Restore to the requested fact. Compact view inspected. Clarified the approval text on ordinary suggestions. Scripted provider only. No microphone, personal data or production activation.

## 2027-01-01 UTC · Windows W06 F09 · Check selected facts without reinforcing them

Added space-specific question approval, test dispatch and retirement linked to the source claim and version. Exact stored value and citation is intentionally stricter than semantic similarity. Owner changes, hidden evidence, revoked access or cancelled leases cannot earn a score. The newer independent deletion floor wins against an older question image. Clock-driven checks await W09.

After a simulated clock and correction handling fix, recall, retrieval and reflection checks passed 23. Ran W06 combined forget, changes, source age, inconsistency checks, recall, night, recall trial and help (102 passed). Ruff and format passed on 515 files. Exported OpenAPI. Locked local restore, 158 Windows tests and Release output passed. Scripted WPF reached approval, execution, history, removal and grant withdrawal on fresh start and restart both alone and with the full manifest. Inspected the minimum-width view. All isolated, no production inference or activation.

## 2027-01-01 UTC · Windows W07 F15 · Notice repeated intentions and routine windows

Added origin-zone capture, constrained candidate spans, one-per-day topic choice and persistent denial. English verb equivalences collapse common variants. A completed routine needs at least three observed days and sixty percent of available weekdays or weekends inside two hours. Travel splits routine windows. Typed aspirations on distinct dates can open a goal preview. No changes to existing goals from inactivity. Adjusted the literal desire gate for “would like to” while retaining conditional and attribution exclusions. Changed the synthetic answer to avoid an artificial exact echo.

Ran Ruff, regenerated OpenAPI and exercised patterns, night review, statement attribution, work, learning, study, modes and Windows help (88 passed, two skipped). Included removal of a contributing chat, activity revocation, study erasure, capacity and schedule boundaries. Off-screen WPF in the real client confirmed one goal after the preview and found one on restart. Compact view inspected. Fixture timestamps and scripted extraction only. W09 clock and authorized language quality remain separate.

## 2027-01-01 UTC · Windows W07 F35 · Commitment follow-through

Built answered-turn capture, scoped withdrawal, stale review checks and independent reminder receipts. A new expiry case caught the scheduler generation bump. Distinguish its one terminal increment from a later edit. Verified 17 focused SQLite and disposable PostgreSQL tests including 40 commitments plus 40 look-alikes, and 91 broader passes with 3 skips before the expiry adjustment. Windows HTTP journey passed fresh and restarted with review, cancel and withdrawal. Checked a minimum-width render. No physical input or real reminders. Revisit new links during I01.

## 2027-01-01 UTC · Windows W07 F36 · Teaching experiments

Wrote denial checks before the route. A changed grant cancels pending generation with 409. Checked revoked votes, independent task progress, six-signal review, distinct day/task matching, a ten-week gap, three failures, replacement, pressure, prompt races and timing. 48 passes in method, learning, trials, feedback and help suites including disposable PostgreSQL. Fresh and restarted WPF exercised feedback, proposal, stop, undo and withdrawal. Inspected minimum layout. Background work waits for the quiet-window coordinator. No provider or production profile accessed.

## 2027-01-01 UTC · Windows W07 F19 · Revisable interpretations

Added denial tests before writes. Nine focused passes include duplicate evidence, an opposing measurement, pressure, a ten-week gap, grant races and deletion. A restarted client correctly encountered a dropped view. The journey now asserts that refusal before using another claim. Both passes succeeded. W07 regression selection passed 91 with SQLite and isolated PostgreSQL. Ruff checks and format clean on 523 files. Locked Windows restore, 158 tests and Release publish passed. Combined W07 synthetic WPF passed fresh and restart after completing an overlapping route registration. No live clients, sessions, microphone or real model used.

## 2027-01-01 UTC · Windows W08 F37 · Fictional regression cases

Ran 10 focused SQLite and PostgreSQL cases, including an HTTP walk through 100 synthetic chats per dialect. Identifying labels, names and dates were absent from the approved cases and exports. An ambiguous date initially triggered historical-query exclusion. Changed the fixture to an explicitly labelled date. The test also confirms owner-exclusive deletion rejects a race and succeeds after cancellation. 69 broader passes for quality, chat library, records and help. WPF fresh/restart tested review, run, cancel, exact local synthetic export and retirement. Inspected minimum-width layout. Configured provider quality held.

## 2027-01-01 UTC · Windows W08 F38 · Blind policy comparisons

37 passes across comparisons and existing evaluation checks including PostgreSQL. Synthetic reference passed the pinned key. Forced agreement and objection failed factual judgment, forged references failed citations and silence failed coverage. Both synthetic WPF passes exercised blind grade, reveal, removal, trial creation and progress. Reviewed the minimum pair render. The accelerated 14-day test used a virtual clock. Configured model and future owner observations held independently.

## 2027-01-01 UTC · Windows W08 F39 · Three months of scripted history

Added an in-memory scenario with migrated fixture tests on both engines, real memory operations, job leases, interruption and rollback cases, two separate seasonal time checks and dated ground truth. The initial creative reservation starved other lanes at low budgets. Added a failing one-slot regression and changed selection to rotate through available kinds. The first screenshot showed a stale warning after a successful simulation. Confined validation to the seed form and rechecked the view. The aggregate counters measure scripted work. Neither the scenario nor the intentionally poor comparison controls demonstrate real provider quality.

## 2027-01-01 UTC · Windows W09 F40a · Retained jobs and receipts

Kept operation identities, accounting, source pins and review dependencies in their existing tables. Archive only the expensive payload of eligible terminal jobs older than 30 days, 32 at a time. Count both kinds against retained capacity. Preserve receipt replay with a rolling admission limit. The first rollover test also advanced the clock beyond the validity of the new note. A revised fixture ages only the completed jobs. Both corrected cases passed on both engines.

## 2027-01-01 UTC · Windows W09 F40b · Observed quiet windows and background controls

The server classifies the matched route after authenticating. Thirty minutes of synthetic time with 240 authenticated polls permitted a scheduled read. A competing regular chat send interrupted leased recall within two seconds on both engines and the checkpoint resumed. The initial foreground test double exposed only streaming. Added normal synthetic completion to exercise the regular send. Revocation prevents publishing an overnight result. Covered clock rollback and stale sensors, pressure, cleanup, grant revision and durable pause. Fixture host listeners used generated databases, separate roots, simulated readings and the fake provider. No production process was contacted.

## 2027-01-01 UTC · Windows W09 F01 · Review before freeing memory

Compiled the Windows x64 interop without accessing real app lists or sending a real window message in tests. A lock exposed a second reading that could throw, now returned as unavailable. Fake-window exercises cover process replacement, foreground change, mixed windows, missing counters, prompts, timeouts, cascading closure and a decrease in available memory. Deliberately restrict targets to a recognized list and stop on ambiguity.

## 2027-01-01 UTC · Windows W09 F02 · Rest shared voice safely

The original direct tests rejected the missing pressure control. Added a device proof tied to the same owner, session and revision, independent current-user DPAPI in the WPF client, an encrypted pause and expiring hints. Split the check-only sampler from the interactive path. The WPF build exposed a Page name collision, corrected before the two clean runs. The initial speech suite passed 32 with one optional runtime skip. Tested synthetic low memory during speech, no GPU data, stale proofs, grant removal, battery, independent client identities, cooldown and stable recovery. Confirmed a manual hint without an eviction need not wait for a cooldown. Real sensor attribution and CUDA reservation still require an authorized target run.

## 2027-01-01 UTC · Windows W09 F59 · Prepare on foreground interest and wait fairly

The failing cases demonstrated missing worker timing and grant. Made idle protection independent of repeated preparation. A foreground request may prepare once in five minutes. A host with the optional feature enabled coalesces signed-in contention, rechecks the grant and cancels abandoned waits before speech. Previous routes, partial-stream safety and same-session replacement remain. Synthetic first-frame n=20 each, cold p50/p95 126.89/148.79 ms and warm 0.72/0.83 ms. These are stand-in frame costs, not Breeze latency. Direct desktop tests also exercised an hour of silent ticks and ten interests. Needs real target timing.

## 2027-01-01 UTC · Windows W09 F11 · Protected nightly retention and restore evidence

Tested failures and elapsed time in fake roots, 60 dates with gaps, lock contention, changed second directory, tampering, an unrelated twin, incomplete status publication and separate owner access. Added a real nightly command test using an authenticated synthetic journal, standalone current deletion floor, fresh throwaway Docker PG17 restore, zero open sessions, re-read file bytes and an independently checked copy. Repeated it after strengthening mirror ownership. The diagnostic suite passed 14 with 1 skip before the PG18 recovery run. Kept recovery enrollment and the scheduled action independent. Rotation requires a separate explicit flag. Windows preview only. W09 integration also includes the prior 101st work unit, foreground and supervised isolated host checks and the active speech pressure and cancellation tests.

## 2027-01-01 UTC · Windows W10 F54 · Documents, evidence and public research

The account quota counts every upload, including new versions. Used existing uploads, research and the reviewed document-removal target. The first 127-pass/34-skip run also found two failures. The server deliberately blocks concurrent removal. A current matching review now signals only the affected reading, retains exclusive deletion and requires an explicit retry during drain. The new race suite passed all four on SQLite/PG17. Built the locked secret-free parser context with anonymous Docker configuration and ran the skipped PDF paths with isolated inputs. In WPF verified review, original hash, exact source quote, new version, removed receipt, untouched original and declined network approval. The offline broker cannot perform a real lookup. No live account or model used.

## 2027-01-01 UTC · Windows W10 F56 · Windows personal practice, recaps, bedtime, comparisons and sensor history

SQLite and PostgreSQL ran the recap, trial, life search, observation, history removal, bedtime, study and new two-client grade cases (68 passed, SQLite skipped the PostgreSQL-only cursor lock). Initial Windows tests passed 179. WPF exercised the four flows against an isolated server. The offline extension exposed a missing permission refresh after a successful API call. Fixed it and verified fresh/restart twice, including offline closing, source revocation and a racing grade. Real writer quality remains held.

## 2027-01-01 UTC · Windows W10 F18 · Private interests and occasional original questions

The expanded question, curiosity, storage and help selection passed 70 with three skips across both databases. A fixture initially reused a chat with a legacy question. A separate synthetic chat demonstrated an original question, More, pin and Quiet. Restart retained preferences. Normalization covers a limited synonym set. Real model distinctiveness and broader paraphrase checks remain held.

## 2027-01-01 UTC · Windows W10 F17 · ADA independently studies approved versions

Initial 10 SQLite/PostgreSQL cases passed. Expanded runs passed 84 with one skip and two failures due to a second test vault in the same fictional account. Reused the approved fixture key and same space. All 15 study desk cases passed including commitments, budget denial and simultaneous personal study. Synthetic WPF demonstrated one three-stage plan, pause, current citation and removal in both runs. OpenAPI comparison preserved every old path and schema name. Real learning quality remains unverified.

## 2027-01-01 UTC · Windows W10 F41 · Ordered book imports and cited readings

Covered an interrupted upload, wrong digest, a 1 MiB fixture, a later retraction, reading limits and removal. The first broader suite found that passing the new authorization keyword to ordinary upload publication broke the recovery doubles. Preserved the original call for ordinary uploads and exercised the affected cases again. The Windows tests cover Unicode byte offsets, declared spine order, traversal, active markup, external entities, overexpansion and bad archives. In the isolated Windows exercise the first run opened a citation, the restart retained the reading boundary and the second run advanced and removed all three parts. The combined W10 fixture also exercised the separate personal card and assistant study flows. The desktop build and synthetic evidence stayed outside the checkout. No personal files, providers or accounts were used.

## 2027-01-01 UTC · Windows W11 F42 · Prospective notebook and evidence lineage

Started with denial and revision tests. Corrected two test arrangements to send a measurement category and finish study grading before asking for its source. Tested 50 observations, compatible and incompatible units, overly broad or duplicate hypotheses, cycles, quoted summaries, several explanations, conflicting measurements, withdrawal, permission loss during inference, independent scheduled opening, deletion and model-free reads. Isolated Windows fixture took five seconds each pass after startup. A new version keeps earlier predictions immutable. Real-world independence still depends on identifying a repeated report honestly.

## 2027-01-01 UTC · Windows W11 F43 · Reviewed optional public topics

Reviewed the broker policy and Wikimedia API guidance. A public request stores only eligible topics in the research run. The optional approval binds exact query and headers and rechecks zone, broker, grant, source, actor and lease at dispatch. The new path rejected a legacy approval attempt, an injected follow-on, 60 canaries and concurrent consumption of the final slot. First synthetic test exposed an assumption that the internal research service returned a model instead of a dictionary. Corrected that adapter. Captured Windows review, decline and snippet screens outside version control. Edited a query, checked the exact fixture URL, linked a notebook, then declined and inspected a local alternative. A permission permits direct selection from study and never schedules an outbound request.

## 2027-01-01 UTC · Windows W12 F13 · Dated, private invitations

Follow-ups plus promises, outreach, modes, schedules, grants, authorship and help passed 90 checks on SQLite and disposable PostgreSQL. After aligning the fake clock with source completion, the expanded date, refusal and plan suite passed 15 and the final follow-ups plus promises rerun passed 32. Windows 191 passed. The isolated WPF journey passed fresh and restart at three sizes, with neutral invitation → Yes → Later → shared preview cancellation. Semantic OpenAPI comparison found one added route, no removed or changed existing routes. Hardware output/idle behavior remains held. The production activity probe reads session age and stream state only and a spoken invitation requires an additional private-route acknowledgment.

## 2027-01-01 UTC · Windows W12 F21 · Source-backed days

Diary tests originally hit the intended backoff and grant cancellation. They now check both, and a 500-message PostgreSQL statement deadline led to splitting a multi-table join into scoped key intersections without raising the timeout. The 500-message workload passed both databases. The final SQLite and PostgreSQL selection for diary, journal, recap, provenance, follow-ups and record protections passed 97 in 259.90s. Covers change of zone, short and long civil days, source deletion after editing, failed confirmation, a rescheduled interview during a hold, and an actual leased synthetic window. Ruff and format clean for 562 files. Locked Windows restore, 191 tests and release build passed. Both isolated WPF sessions passed for Days. A combined restart had a different notification choice because scheduling deliberately turned notifications off. After checking the real mode before and after cancelling preview, both combined runs passed. One new API path, prior schemas and routes unchanged. Owner model quality and non-fixture file activation remain untested.

## 2027-01-01 UTC · Windows W13 F44 · Shelf and creative revisions

Used scripted creations and hostile replies, a changed audience, withdrawal, a full shelf and a temporary destination. The shelf refuses to evict selected work. An interrupted save leaves no partial file. Similarity uses normalized concepts and character overlap. Real open-brief quality still needs an authorized provider and independent scoring. Also corrected a reference to F40 in the earlier Days entry.

## 2027-01-01 UTC · Windows W13 F45 · Interactive explanations

The first removal test exposed a leftover reverse link. Erasure now includes authenticated dependencies. Study fixtures must finish the exam first. Sixty generated comparisons, malformed input, finite ranges, zero and 250 ms, slider focus and keyboard commands, mouse track geometry, automation descriptions, minimum and double renders, disabled grants and byte-identical synthetic copies passed. A screenshot exposed a displaced axis. Moved axes with their curves and pinned the title and axis pixels. This is an example engine with no real measurement input. No physical pointer, screen reader or live clipboard was used.

## 2027-01-01 UTC · Windows W13 F47 · Owner-welcomed customs

Selected the explicit owner route for jokes and rituals. No automatic inference from laughter. The provider can select or decline a line without writing it or touching facts. Compared saved reply and retrieval snapshots, checked a second window cannot reuse a retired turn, six-day return, withdrawal while choosing and 90-day expiry. The first travel fixture advanced request completion without advancing the protected record clock. Fixed the test only. Synthetic keyboard and callback, no configured provider quality claim. Context aliases are bounded English heuristics.

## 2027-01-01 UTC · Windows W13 F46 · Weekly changes with dated causes

The test initially counted an independent shelf call as a second report. Separated providers by schema and checked one of each. Exercised empty and missed periods, a 167-hour week, competing writers, fabricated claims, a prediction miss, contradictory measurements, retraction, hostile metadata and cause review. In WPF a shelf revision was linked to its changed audience and disappeared after source removal on restart. Older editions store only opaque source handles. Model quality and independent evaluation remain held.

## 2027-01-01 UTC · Windows W14 F25 · Keep the next clause editable

Exercised separate questions, 40 pairs of endings, fillers, late output and cancellation. The first render offered a misleading retry on the stopped fragment. Removed it and repeated the real WPF fixture with a new assertion. Phone behavior unchanged. Synthetic provider only.

## 2027-01-01 UTC · Windows W14 F48 · Interrupt and resume spoken answers

Repeated first, middle and final sentence interrupts 20 times each with under-200 ms synthetic cancellation assertions. A generated clip retained both ends through 15 seconds of quiet. Checked resume against the retrieved reply and current grant. No passive listening, external media changes or automatic send.

## 2027-01-01 UTC · Windows W14 F49 · Explain the microphone signal locally

Calibrated gain, clipping, noise, onset, missing samples, recognition omission, missing decoder, cancellation and delayed decode. Measured no test-folder changes or same-thread HTTP request from the injected check. Fixed selected device display after inspecting the minimum-size render. No owner microphone was used.

## 2027-01-01 UTC · Windows W14 F60 · Draft-only Windows wake and separately reviewed voice send

Initial gate missed 20/96. Re-decoding candidate greetings at a slower rate, narrowly agreeing on joined sounds and retaining the first command across the boundary improved recall. At rates −2, 0 and +3 the low/high noise results were 16/16 and 16/16, 16/16 and 15/16, then 13/16 and 11/16. Two-processor control measured 6.247% dense, 0.261% overall. Repeated with the machine processor count and unseen phrases. No real microphones, playback or personal sessions. Verified battery, mode, noise, lock, pause and opt-out vetoes using injected adapters. The fixture rejected the wrong spoken confirmation with no send. Only manually armed drafts are eligible, with optional foreground challenge after review for simple public study questions. Actual pronunciation, ambient CPU, Windows audio coexistence and tray behavior remain supervised checks.

## 2027-01-01 UTC · Windows W15 F04 · Deliberate local commands and restart-safe timers

Reused the mode, focus, note and search APIs and explicit review surface. Protected local timer deadlines and receipts with user-scoped DPAPI. Verified restart, duplicate suppression, clock changes, stale volume, unsupported seeking, switched player, read-back and unchanged chat count. Fixed an injected player that incorrectly paused while seeking. Real Windows controls and OS latency are held for a supervised test. Sleep timers can lose their target on restart. Commands need a current enabled space.

## 2027-01-01 UTC · Windows W15 F53 · Ask about a selected town without exporting chat

Verified region choice, one-decimal rounding, Fahrenheit, Celsius, stale-day suppression, ambiguous places, DST, precipitation threshold, cancellation, throttling and missing fields. A mismatched UTC fixture correctly rejected yesterday's forecast. Preserved that negative test and corrected the imperial positive. Cache and preferences are per-user protected. The Today source link can only open a fixed URL on deliberate interaction in a normal profile.

## 2027-01-01 UTC · Windows W15 F03 · Review the intended recording

Exported and inspected one additive route. SQLite and disposable PostgreSQL music request and help tests passed 13. Windows passed 232 including 120/120 first results from 300 invented tracks and 60/60 rejected missing artists, fake quota, wrong destination and denial. WPF over loopback with commands and music passed twice including folder approval, chat interception, correction, interrupted playback, failed start, queue end and grant removal. Hardware transport, external terms/project and live model quality held. To roll back, remove catalog and key or revoke music. No server playback history.

## 2027-01-01 UTC · Windows W15 F50 · Remember a verified position

At the W15 boundary, Windows locked restore, 235 tests and isolated release publish passed. Ruff check and format passed across 574 files. The focused Python rerun passed 13 on SQLite and disposable PostgreSQL, including the help catalog. The earlier commands suite's help mismatch was corrected and checked separately. Real WPF with the four W15 options and Mind passed on a new profile and restart. The synthetic local lecture resumed at 12m04s with another player present. Checks cover moved files, unusable positions, changed targets, ignored seeks, retention, damage, per-item forget and full clearing. No weather service, OS audio, live player or provider access. Revoke the grant or disable and clear on each Windows profile.

## 2027-01-01 UTC · Windows W16 F05 · Owner routines and durable step receipts

Exported two additive routes and inspected the diff. 44 Python checks across SQLite and disposable PostgreSQL including station and MCP, 237 Windows tests, locked restore, isolated Release publish, Ruff checks on 576 files passed. The first WPF rehearsal found a missing disposable history binding on station. Shared only the synthetic vault and reran with commands and routines. Both profiles passed with actual HTTP enrollment, separate preview approval, simulated inspect/check/apply, interruption after two steps, durable receipt, no automatic replay, a second explicit full run and an answer containing an action that stayed inert. Negative tests include corrupt data, changed grant, trigger collisions and crash at each boundary. No real app, voice, account, browser or model used. Revoke to disable, delete routine and receipts to forget. The helper continues to pin executable and folder versions.

## 2027-01-01 UTC · Windows W17 F57 · Inspect weekly observations

History and recap regression 27 passed. Growth and help 7 passed on final targeted rerun including both databases. Two seeded 90-day expected tallies, votes, withdrawals, undo and visibility checked. This tests the reducer against independent day labels, not a human longitudinal finding. WPF fresh and restart passed including stale view withdrawal, keyboard names, empty chart and exact note ID. The initial schema export revealed a Week naming collision. Renamed the type and verified only the new route and four new schemas remain. Disabling Growth hides the dashboard without changing source data.

## 2027-01-01 UTC · Windows W17 F51 · Rehearsal and fenced offline moves

Managed backup, container, recovery and deletion tests on the disposable native PG18 fixture and SQLite gave 21 passes and 2 SQLite-only exclusions. The final move and container selection passed 9 tests. The PG17 temporary Docker drill passed twice including current deletion replay, zero open sessions and journal restoration. Recovery access and Windows help passed 3 tests. Fresh and restart WPF exercised a labeled simulated preview, guide, confirmation and grant removal. Inspected the minimum-size move view. OpenAPI adds just the scoped recovery path and two models. A real offline move requires approval, matching assets and re-enrollment. The host fence assumes managed startup and an intact operations folder.

## 2027-01-01 UTC · Windows W17 F52 · Offline rover walkthrough

Recovery and growth evidence remains above. The new demo initially blocked the Windows event-loop wake socket and subsequently rejected a scripted possessive. Restricted the network exception to the internal socketpair and revised the fixture. Waited for WPF layout before invoking the actual slider via UI Automation. The clean and restart HTTP journeys passed in 19 and 18 seconds, including all five scenes, a missing-runtime reset, new identity, control-file hash check and grant removal. Reviewed the correction at minimum size and the delay at 290 ms. Python demo, inventory, feature and help selection passed 16 tests. No schema delta. Ruff lint and format passed across 585 files. Locked Windows build and publish succeeded, 238 Windows tests passed. No personal profile, installed model, private media or real app startup. Release permissions remain separate.

## 2027-01-01 UTC · Windows I01 · Ownership, coaching and deletion across feature boundaries

The nine new integrated tests passed on the applicable SQLite and disposable PostgreSQL paths. Confirmed a post-snapshot journal removal wins during an actual PG18 restore of a two-entry archive, with rollback and protected handover, 3 passed. An overbroad pronoun veto rejected a fictional experiment. Allow a possessive for a bounded comparison of named objects, reject unsupported personal references. The preceding idea and competition selection passed 99 checks with two incorrect expectations about the number of facts per extraction batch. Aligned the fixture with the single-source batch and tested the active rollback. First combined UI run exceeded the 100 s aggregate watchdog. Extended only the full journey, retained individual action deadlines. The combined week had more sources than the scripted four-line summary. Prioritize the selected project in the synthetic fixture. Combined rerun is pending.

## 2027-01-01 UTC · Windows I02 · Reproducible autonomy checks

Ran the scripted independence, open-brief and feature-cases datasets. Reference passed 120 presentations with 20 correct abstentions. Always agreeing and always objecting each failed 83, forged evidence failed 120 and silence missed 100 required responses. Eight fixed profile inputs, 13 feature probes and three deterministic controls passed. The 90-day scenario with seeds 81, 81 and 99 produced matching first two digests and a different third. Each caught all six injected faults. Ran tests/test_laptop_probes.py, tests/test_comparisons.py, tests/test_live_months.py and tests/test_growth.py on SQLite and disposable PostgreSQL where parametrized, 27 passed. Ruff passed including format for 588 files. The CLI does not load a daily environment. No external or local inference, human quality, speaker or clinical claim.

## 2027-01-01 UTC · Windows I01 F12 · Validate dated prompt material before publication

Reproduced six stale responses during a paused fictional provider on SQLite and PostgreSQL. The initial correction compared a UUID with a string and omitted valid clock notes. Normalized the ID and checked unchanged output as a positive control. A separate pre-answer count test reproduced two grant reads and now verifies one without bypassing the later recheck. Ran tests/test_time_sense.py tests/test_feature_generation.py tests/test_second_look.py with both targets, 110 passed. No schema change or live provider.

## 2027-01-01 UTC · Windows I01 F25 F43 · Release the turn after a settled research lookup

The combined Windows run reproduced an HTTP 409 while joining two parts of a question after a completed fictional lookup. Added a regression that first rejects a join while authorization is required, then accepts it after one controlled result. It failed before the fix and passed on SQLite and PostgreSQL. The WPF rerun reached the later media page and hit a capture-name collision. Renamed that capture, added fixture-only outcome diagnostics and waited for grant commands to become enabled. The combined seven-file regression passed 103 tests, including lookup, turn, coordinator and notification checks. No broker credential or real request.

## 2027-01-01 UTC · Windows I03 S02 · Read scoped settings together

Measured eight database statements in a same-space grant snapshot before the change. The test now enforces at most four, rechecks revocation and denies a second owner. Fixed recall_trial after the full WPF check exposed a third return value from the shared prompt builder. Ran tests/test_features.py, tests/test_recall_trial.py, tests/test_talk_flow.py, tests/test_initiative.py, tests/test_followups.py, tests/test_companion.py and tests/test_lookup.py with both databases where parametrized. 103 passed in 330.04 s, the same run as I01 F25. Ruff and formatting passed for 589 files. Final idle paired timing remains separate.

## 2027-01-01 UTC · Windows I01 F15 F17 F19 F42 F43 · Exercise decisions across features

Ran tests/test_initiative_journeys.py on the SQLite and verified disposable PostgreSQL fixtures. 15 passed in 64.01 s. An initial fictional book fixture placed a passage outside the reading boundary and correctly returned not_read_yet. Fixed the test chapters and advanced the approved boundary. Removing that chapter withdrew the study, grounds and prediction. Declining the subsequent lookup left the synthetic broker with zero calls. A repeated approval or decline never created duplicate work.

## 2027-01-01 UTC · Windows I03 · Restore populated legacy voice replay

Reproduced the old replay failure, then used a transaction-scoped schema check in memory visibility and chat history. Added a missing-table test with guaranteed restoration. Ran the upgrade and missing-history pair on SQLite and disposable PostgreSQL, then selected replay, upgrade, downgrade, hidden, private, rollback, retrieval, quarantine, guard, table and correction cases across long voice, forget, feature records, history and chat library. 40 passed, 70 deselected in 128.70 seconds. Ruff check, format check (589 files) and whitespace passed. The initial candidate results remain in the run ledger.

## 2027-01-01 UTC · Windows I03 · Cover the full supported replay upgrade chain

The original 0020 comparison failed on both databases. Ran populated, missing_history and upgrade cases in reflection storage, work storage, PDF edge recovery, long voice, history, spoken and chat library. 16 passed in 54.57 seconds, 97 deselected. The two separately configured archive restores were skipped on this run. The manifest used local synthetic PDF extraction. Format, lint and whitespace clean.

## 2027-01-01 UTC · Windows I01 · Test study, diary and simulation boundaries together

Joined four features around real study evidence and another four around a deliberately defective case and the seeded 90-day run. Fixed a test setup mismatch by binding personal study to the same synthetic history vault as the other services. Each pair passed alone and all 19 journey cases passed together. Ruff lint and format checks passed for 589 files. No live inference or desktop input.

## 2027-01-01 UTC · Windows I03 · Release the shared resource observer on early exits

The original scheduler double failed twice on the sampled argument, then the new shutdown check failed on both databases. Ran supervisory inbox, joint sensor and foreground cases across schedule failures, background and foreground hosts. 16 passed, 72 deselected in 27.43 seconds. Both listener variants passed in 7.42 seconds on disposable PostgreSQL 18 with test sensors and synthetic provider. Ruff clean. No change to the daily launcher, running processes or startup.

## 2027-01-01 UTC · Windows I03 · Revoke every prerequisite and check legacy clients

The all-grants exercise found indirect access through resume, recovery, backup state and continuing a thought. The catalog now rejects cycles and missing edges, computes ordered prerequisite closures once and reports them with the same decision used for admission. The test withdraws each grant in turn, checks affected and unrelated decisions, restores it and disables the manifest. Reviewed the legacy route and component comparison and documented optional desktop previews. No migration or phone install.

## 2027-01-01 UTC · Windows I03 · Separate timestamps and opaque identifiers from exported text

Retained the exact request ID, complete date, place, name and synthetic badge checks over the whole envelope. Check a bare year separately on every content field and the whole portable export. Only opaque case IDs, revision stamps and numeric expiration metadata are excluded from the bare-year check. No production change. Both databases exercised 100 synthetic drafts and export previews each. Full rerun is tracked separately.

## 2027-01-01 UTC · Windows I01 · Keep cancelled turns clear and exercise enlarged Windows text

The full synthetic WPF run passed both lifetimes in 5m50s and 7m54s. Inspection found that an offscreen animation clock could leave some labels unchanged. The optional --large-text check now saves original local sizes, asserts every rendered text label and text input reaches 200% before reflow and restores the defaults. The selected Memory, Today, Chat and Mind rerun passed both times. The full capture process gets room for hundreds of images. Per-action deadlines stay unchanged. Full candidate rerun and physical Windows scaling are separate checks.

## 2027-01-01 UTC · Windows I03 · Validate the settings space within the consent read

A 60-pair synthetic PostgreSQL run showed +11.86% acceptance and +11.16% first simulated audio at p95. The check for three or fewer scoped reads initially measured four. Including both personal-space checks in the permission query retains owner, group, quarantine, epoch, key and erasure checks. A second 60-pair run measured +4.85% acceptance, +8.50% first committed text and +5.24% simulated audio. These are scripted in-process measurements with fake audio. Final paired runs and real devices are tracked separately.

## 2027-01-01 UTC · Windows I03 · Read both consent records with the deletion ledger

The previous snapshot made three database round trips, and rebuilding the query alone did not reliably keep scripted warm p95 within budget. A read now joins owner and record identifiers against the current ledger, checks identity, epochs, quarantine, schema and scope eligibility, then unwraps once inside that read. Only the parameterized SQL statement is reusable. No permission result, decrypted content or owner ID is cached. The query-count check first failed on both dialects. The two-ledger cases and subsequent 90-test history, time, flow, trace and permissions run passed. Timing verification remains separate.

## 2027-01-01 UTC · Windows F20 · Bound decision list work before pagination

The new test initially established that 100 stamps were built to show three tasks. Keep the scoped source checks and stable move IDs for every row. Calculate revision stamps only for prior state, rendered rows and a freshly checked action. Retain the source service as the authority. Repeated 20 warm HTTP page loads per backend. No change to the API, user data or migration.

## 2027-01-01 UTC · Windows F12 · Avoid a second read for an unconfigured clock

A 300-pair scripted run put PostgreSQL acceptance 0.08 percentage points over the warm target with a permitted but unconfigured clock. A scoped query-count test first measured two reads in both backends. The prompt lookup now joins the matching record and wrapped key when present and still uses Records to enforce all the current source, quarantine, expiration and deletion checks. The data remains transaction-local and publication verifies it again. The separate settings write path is unchanged.

## 2027-01-01 UTC · Windows I03 · Keep enlarged text readable at minimum size

The full fresh fixture passed in 390 seconds, but a visual check found the 200% text demo could leave no space for its scene. Scroll the heading with the content, bound tool rows, reset article position on topic changes and reserve room for the active source panel. A first build flagged a missing explicit dispatcher discard. The corrected 12-capability synthetic journey with --large-text passed in 42 and 49 seconds including restart. Visually checked Help, Mind, Memory changes and the delay scene. This tests synthetic WPF rendering only. Full-manifest restart failed while awaiting a removal receipt in CheckLife. Investigate separately before accepting that pass.

## 2027-01-01 UTC · Windows I03 · Preserve erasure receipts across overlapping source reads

The all-capabilities restart lost a removal receipt. The former recheck closed the whole panel on an old 404/409 even when the reading had been replaced. Extracting that check and replaying interrupted reads produced four failing unit cases. Now the source test applies a stale result only to its own view. A changed authorization revision still invalidates the session first. Erasing replaces private content with an in-progress state and shows the receipt only after server acknowledgement. The WPF journey now revalidates a receipt before opening the empty recap list. All 247 tests passed, followed by fresh and restarted synthetic life journeys in 11 and 10 seconds. No owner data was used.

## 2027-01-02 UTC · Windows I03 · Check lookup eligibility before invoking a rendered button

The earlier fixture used Single on the visual tree after one dispatcher cycle. It did not report whether the action existed in the review model. Now assert the underlying action and exercise the source recheck, then allow up to 1.5 seconds for WPF to realize it. The click is still issued only once. Missing, duplicate, disabled or inaccessible controls still fail. A five-capability focused run with the fictional HTTP adapter and 200% text passed in 11 seconds in each lifetime. Repeat all-capability verification to assess recurrence.

## 2027-01-02 UTC · Windows I03 · Bound lock waits in the synthetic desktop server

A large restart failed earlier during a grant change, then one isolated trace showed the deletion heartbeat returned busy during a series of writes. Removed transient instrumentation. With the ordinary backend a 5.4-second hold was inconclusive, then a 7-second writer reproduced OperationalError on BEGIN IMMEDIATE. In the marker-bound test runner only, queue that read within the client deadline and enable local write-ahead logging. The new test verifies it reads committed state and retains key enforcement. Nine fixture cases passed with both database paths enabled, both updated files passed Ruff. Retain the broad UI rerun as a separate requirement.

## 2027-01-02 UTC · Windows I03 · Consume document removal before showing a refreshed file list

A direct refresh left a standalone recap intact but closed it after a document removal. A temporary synthetic method trace identified ReconcileAsync as the caller. Removed diagnostic code after reproduction. Invalidate all source text on the event, retain only the busy operation matching the same session and ID and never reopen a dismissed view. Validate the sequence and the absence of the deleted source before success. Added a single delivery assertion, a second sync, a forced authorization and source recheck while viewing a later recap, and checks for separate settled goal observations. Six-capability real WPF and isolated HTTP walkthroughs with enlarged labels passed in 17 and 16 seconds. No change to existing removal, expiry or retry authority.

## 2027-01-02 UTC · Windows I03 · Isolate account transitions during refresh

The short 11-capability journey on the previous candidate passed fresh, then saw too few chats after switching the synthetic owner at restart. That run had no transport trace. Forced delays exposed two concrete risks at the 30-second refresh boundary. The previous poll could suppress an unlock reload or mark the new owner offline. A delayed authorized response could return after sign-out or be retried on the new sign-in. Four tests failed before the fix. A second check caught the selected scope retained after both lock and sign-out. The app now tracks a view generation across refresh, login and cleanup. Token renewal preserves the sign-in identity, replacement invalidates it. Synthetic tests verify one outbound request, a distinct owner, an actual unlock reload, and an empty scope after cleanup. The short journey passed in 25 and 31 seconds after the refresh fix. The expanded 251-test suite passed after clearing the scope. The HTTP fixture also checks both owners have disjoint chat IDs. No claim of a physical lock test or live account.

## 2027-01-02 UTC · Windows I03 · Windows receipt and activity text

Checked the two-owner journey on 939b6a6 in 3/3 s, 26/30 s and 313/436 s respectively. Both .NET builds passed all 251 tests. The 720 screenshots include separate 192 DPI and enlarged label samples. Added two focused assertions for the activity caption height and the synthetic single-window result. The first failed with the original width and the second failed with the original plural. Adjusted the caption limit and singular receipt. The five-capability loopback rerun passed fresh and after restart in 9 and 8 seconds. No process was closed outside the isolated fixture.

## 2027-01-02 UTC · Windows S01 · Reject a looped-back fixture identity probe

The selected profile passed its first 25-second run but its next launch read the HTTP request itself as the response status before login. This is consistent with an ephemeral self-connection during startup. Reproduced the echoed request with simulated socket endpoints. Initially one case failed and one passed. After checking the addresses before sending any bytes both passed. The full fixture module passed ten checks with one unchanged PostgreSQL parameter skipped in the focused environment. That parameter ran in the full PostgreSQL matrix. No broad protocol error is retried. The exact per-run ID and kind are still required before the client starts. Ruff and formatting passed.

## 2027-01-02 UTC · Windows I03–I05 · Windows implementation and isolated review

Source `cffb212` from base `4394651`. Results from isolated checkouts are grouped by the source actually exercised. Repeated invocations below overlap.

- Python 3.12.10. The clean general suite at `35f9988` returned 2,002 passed and 1,241 skips. The disposable PostgreSQL 17 subset returned 1,150 passed and 28 skips. Six successes overlap. The collection-level optional module skip was recovered separately with six CPU-only, network-disabled Breeze tests. Native PostgreSQL 18 recovery passed 27 cases and the container-mode nightly backup rehearsal passed one. The only later Python edits were to the test launcher and its two tests. Both passed in the module rerun of ten passes and one already-covered PostgreSQL skip. Compared test IDs against the new collection. Across the 3,244 distinct IDs, 3,176 passed, 38 ASU or Ollama probes require separate authorization and 30 backend-specific parameters have a passing counterpart. The Starlette test-client deprecation warning remains.
- No production backend, Android or migration changes after the clean general runs. Ruff check and format check passed on 589 files. The generated contract was unchanged on export and the whitespace check passed. The base comparison found no removed or unexplained prior API shapes, no changed dependency manifests or migrations and no added binaries. Reviewed flagged identifiers, synthetic test constants, scripts and process cleanup. Daily services were excluded.
- Both Windows locked builds passed 251 tests each and produced the same single-file Release executable. SHA-256 `ae94d0f1c0ee9d81b2deb5feb366b487e5fd33295776f24ccb5dbbfb87622a53`. Verified the disposable launcher, loopback identity, 27-grant preview, isolated title, duplicate rejection, controlled exit and removal of the temporary session. The WPF runner checked defaults, eleven selected features and the full synthetic manifest with enlarged text. Fresh/restart seconds were 3/3, 26/34 and 333/471. All 720 full-run images decoded. Reviewed representative controls, the prior failures and the final enlarged activity and window receipt. Narrow pages require scrolling. The lock handler was exercised under automation, with no actual workstation lock.
- Android offline unit, lint and debug build passed, 564 tests with no skips and 49 lint warnings, matching the baseline warning count. No install. WPF paired device behavior was covered by separate fixtures. No simultaneous real handset and laptop speech claim.
- I01 covers twelve joins, including a 19-case joined selection. I02 used a frozen scripted reference, 120 presentations, 20 abstentions and 40 pressure pairs with zero flips. All four faulty controls were rejected. Eight open-brief variants, 13 schema probes and three deterministic choices passed. The three 90-day synthetic runs with seeds 81, 81 and 99 reproduced prior digests and caught all six injected faults each. Actual model quality, original ideas, blind owner ratings and the optional observation period remain separate.
- The paced paired check at `cf21597` used the unchanged backend, 300 pairs per store, scripted inference and silent first frames. Worst added warm p95 was 6.91%. Final SQLite and PostgreSQL p95 for 2,000 decision rows were 66.9 and 96.0 ms. For 50,000 events, search reached 137.0 and 117.9 ms. Last WPF command p95 was 14.219 ms fresh and 0.100 ms on restart, both within 100 ms. The native synthetic benchmark passed 87/96 with 67/72 joined openings and no false hits in 264 confusables or eight accelerated negative hours. Fast noisy recall was 11/16. Real owner voice, echo, battery and physical latency remain unverified.
- Held operations are grouped separately in the private local handoff along with images, checksums, exposure review, external decisions and a ten-minute walkthrough. Both disposable database containers were verified idle and removed. The baseline and verification checkouts were removed after identity and cleanliness checks. The isolated feature checkout and review package remain. An approval-policy block left a separate inactive wake test copy in the local evidence area. No deployment, merge, push or change to live data.

## 2027-01-02 UTC · Windows freedom P3 · Respect individual choices under a single freedom switch

Local implementation in the isolated Windows checkout. Ordinary v6 turns get discretionary context without a prompt change. A global pause retains per-space choices. Windows supplies a zone until the owner overrides it. Ordinary chats participate by default with exclusions. Night work rotates over owned spaces each day and after each unit. Host offerings, optional device permissions, Wikipedia consent and restore review remain separate.

Four new failures reproduced before implementation. First SQLite selection had 48 passes and eight failures from default assumptions. All eight cases passed in the 24-test rerun including the new SQLite and disposable PostgreSQL checks. One further master-pause test passed. Windows unit suite passed 251 tests. Ruff clean on changed files. Visual journeys and aggregate suites remain for final verification. No production service or database changes, Android edits, migrations, installation or publication.

## 2027-01-02 UTC · Windows freedom P2 · Bring relevant private notes into ordinary conversation

Local implementation in the isolated Windows checkout. Up to four matching notes drawn from current, permission-checked records enter the remaining prompt space. The combined ceiling is 3,000 bytes including the policy. Earlier history and source excerpts keep priority. Recheck before first text and again in Why. Matching uses normalized terms from the message, so paraphrases without common terms may miss.

Both new tests failed first. The affected run passed 19 tests including cross-space, removal and withdrawal checks on SQLite and PostgreSQL. All 251 Windows tests passed. Ruff clean on the changed modules. No natural-language quality claim from fixture data. No production service or database changes, Android edits, migrations, installation or publication.

## 2027-01-02 UTC · Windows freedom P1 · Read each attributed turn once after the reply

Local implementation in the isolated Windows checkout. One preemptible worker handles structured findings, verbatim owner and answer ranges, a single optional idea or challenge, date resolution, corrections, view history, study and curiosity, with authorization and source checks at publication. No provider work occurs inside a transaction. New pictures use bounded shapes drawn by Windows. Existing marked arguments, old stored proposals and provider-free fixture paths remain readable. A model label is fallible. It never permits a tool or an external change.

Started with five failing checks. The broader selection reached 184 passes with five failures after the first fixes. Corrected the old off-by-default fixture, shelf restore expectation and proposal tests to explicitly supply the model judgement (there is no phrase validator for unsupported assertions). All 32 targeted reruns passed, including SQLite and disposable PostgreSQL for the shared reader. All 252 Windows tests passed and the changed Python passes Ruff. These checks use scripted adapters. In a first external run on 180 invented exchanges ASU noticed 20/20 facts but offered just 1/20 ideas and misread third-party news. A revised reading contract, prompt budget and classification are under separate evaluation. No production service or database changes, Android edits, migrations, installation or publication.

## 2027-01-02 UTC · Windows freedom P4 · Handle local commands and protect quiet time and active programs

Local implementation in the isolated Windows checkout. The desktop recognizes the 38 planned commands and the requested variants, starts timers with undo, and honors quiet time across spaces. Only a final question withholds the answer extra. Dictation can receive a text suggestion without becoming trusted memory. Passive panel refreshes leave the idle clock alone. Memory review groups ordinary windows by program, protects sensitive and busy processes, and recommends large idle programs while keeping manual confirmation and cooperative close.

Observed four and then two focused server test failures and two Windows grammar failures before implementation. The first wider Windows run exposed a named timer parsing issue. After the fix, 46 focused server tests passed, including disposable PostgreSQL cases, and 258 Windows tests passed. Changed Python files passed Ruff. Real program closing and microphone checks remain held. No production service or database changes, Android edits, migrations, installation or publication.

## 2027-01-02 UTC · Windows freedom P1 follow-up · Keep complete factual clauses and check ADA’s own commitments independently

Local implementation in the isolated Windows checkout. Preserve the full supported clause in memory when a proposed shorter value would drop qualifiers. Reject contradictory date fields. Ask the reader to inspect both speakers before classifying the exchange, and the independent review to avoid invented statistics.

One new qualification test failed before the fix, then 90 reading and second-look tests passed including temporary PostgreSQL. Changed Python files passed Ruff. On 180 invented ASU exchanges, the earlier purpose-first instruction retained 11 of 20 facts, 10 of 20 idea openings and none of 20 commitments. Those are preliminary extraction counts only. Final quality is measured separately. No production service or database changes, Android edits, migrations, installation or publication.

## 2027-01-02 UTC · Windows freedom P6 · Show the private What ADA did diary

Local implementation in the isolated Windows checkout. Mind now reads a newest-first diary from the current space. It checks the owner, current permissions, evidence, date and encrypted records on every page without making another permanent copy. A proposed idea alone does not count as displayed. Changes of view require a different position. Auto-saved memories use the existing review and undo flow. Deleted creations disappear from the diary.

Before implementation, three SQLite scenarios failed on the missing route and the Windows contract test failed to compile on the missing types. Six SQLite and disposable PostgreSQL cases then passed, as did the focused Windows scope, ordering and undo test and changed-file Ruff. The synthetic desktop walkthrough will exercise the diary alongside the calmer screens. No production service or database changes, Android edits, migrations, installation or publication.

## 2027-01-02 UTC · Windows freedom P5 · Group Windows actions and put the conversation first

Local implementation in the isolated Windows checkout. Added one More disclosure for each settled answer and memory. Second look targets the selected turn. Idea feedback leads with Good idea and Not now. Mind now puts the diary and four destinations above grouped controls. Laptop and Workshop have themed actions. Weekly progress labels the bars and handles empty data. Memory cards use the original source date where available. The list response adds that date without changing claim mutation or replay payloads.

Three screen contract and source-date failures reproduced before the change. 37 memory and UI checks passed with one SQLite-only skip for a PostgreSQL lock. After resolving a test harness name collision, all 259 Windows tests passed. Changed Python files passed Ruff. The separate visual walkthrough and full regression runs are pending. No production service or database changes, Android edits, migrations, installation or publication.

## 2027-01-02 UTC · Windows freedom P5 follow-up · Keep the freedom switch, defaults and card layout in sync

A missing first-run bookmark folder is empty. Other filesystem errors still surface. The master switch tracks server state. Settings compares each feature with its server default, puts the list behind a disclosure and closes the gaps left by hidden cards. The meaning journey tests a default-on option before choosing review and restoring it.

The missing-folder and default tests failed first. The UI journey caught the old permission and switch assumptions. A new two-column layout check failed at 140 instead of 80 before the fix. Seven targeted Windows tests and two SQLite and disposable PostgreSQL default checks passed. The corrections journey passed on fresh and restarted profiles. The full visual rerun remains pending.

## 2027-01-02 UTC · Windows freedom P1 follow-up · Separate temporary observations from lasting memories

Local implementation in the isolated Windows checkout. The reader returns independent typed groups in one request. A specific one-time correction can be useful without becoming a definition. Uncertain and overlapping routine facts require review. A held exchange keeps no model explanation of distress. Each idea or warning remains optional. Separate structured fields limit what any one finding can represent.

A new overlap test failed and a model safety veto left unwanted detail in the diary in another failing test. All 29 shared-reading and diary checks then passed on SQLite and disposable PostgreSQL. Ruff passed on the changed modules. The previous real ASU trial showed 2 of 20 one-off corrections, 15 of 20 validated facts and 20 of 20 promises. A separate evaluation of current behavior is pending. No production service or database changes, Android edits, migrations, installation or publication.

## 2027-01-02 UTC · Windows freedom P1 observations · Distinguish everyday ideas from serious challenges

On the first 20 creative prompts only two proposals were labeled ideas. Several ordinary tips arrived as warnings. The shared schema now describes these two choices separately, gives the proposal field first and distinguishes customs and independent judgments. No text triggers were added.

Five targeted checks passed including the warning priority and the small prompt budget. Ruff passed on the changed file. Evaluation on fresh examples remains pending.

## 2027-01-02 UTC · Windows freedom P5 routines · Skip unavailable observations when reviewing routines

Use the record store’s checked projection, which omits obsolete references one at a time. Discarded records contribute neither an example nor a day. Storage errors still propagate.

The full scripted Windows review failed to open Possible routines after overnight undo. A smaller journey reproduced the unavailable-source error in the patterns reader. The same focused fresh and restart runs passed after the change. Ruff passed on the affected module. Full regressions pending.

## 2027-01-02 UTC · Windows freedom P1 follow-up · Identify the owner and ADA separately for the shared reading

The first 20 new standalone invented facts had 10 supported fact findings with the previous format. Two new wire assertions failed before this fix. The focused SQLite and budget checks passed afterward (3 passed). Live quality is measured separately, outside Git. No example matching or relaxation of the quote tests.

## 2027-01-02 UTC · Windows freedom P3 first message · Use ordinary v6 notes from the first Windows message

The composer used the old v4 creation endpoint even with the feature manifest enabled. Added a narrow capability and explicit version choice at creation. The server and Windows tests both reproduced the missing choice first. Three .NET client cases and six SQLite/PostgreSQL creation, context and prior-replay checks passed. Existing personalities and spaces are retained. Older servers receive the old request.

## 2027-01-02 UTC · Windows freedom P4 background · Keep automatic clock and chat checks passive

The Windows overnight journey exposed two remaining passive routes. The added pure probe assertion failed before and passed after. Full updated Windows restart checks are recorded separately.

## 2027-01-02 UTC · Windows freedom P1 privacy · Separate whole-message privacy review from the fact decision

ASU replay on invented cases found three improper automatic saves involving other people or finances. Seven new assertions failed first. The updated shared reader passed 31 tests with SQLite and PostgreSQL and Ruff on the changed files. Separate live retest pending. Review is model-based, so mistakes remain possible.

## 2027-01-02 UTC · Windows freedom P1 reading order · Evaluate commitments separately from creative opportunities

The prior ASU run identified six of twenty promises and offered nine of twenty ideas. Abstentions often discussed only personal facts even for a commitment. Clarified the separate tasks without phrase lists, additional calls or examples in the instructions. Seven focused script, privacy and resource checks passed on SQLite and PostgreSQL, plus Ruff. Live qualification follows separately.

## 2027-01-02 UTC · Windows freedom P1 coexistence · Keep a fact suggested alongside an idea available for review

A new synthetic ASU batch revealed an incorrect conflict between creative suggestions and autobiographical detail. Two assertions failed first. Eight focused overlap and disclosure checks passed after the fix, and Ruff passed. Requalification uses the same model outputs and a fresh isolated database.

## 2027-01-02 UTC · Windows freedom P1 dialogue · Keep dialogue inside fiction

Repeated unsuccessful creative jobs in an invented fortnight led to a reproducible rejection of harmless quoted dialogue. The new test failed first, then passed alongside the duplicate check. It also covers dangerous commands, markup and reader claims. This does not attribute all previous failures to dialogue. Targeted Ruff checks passed.

## 2027-01-02 UTC · Windows freedom P2 capability · Distinguish the chat answer from later server memory review

The first 14-day ASU trial incorrectly described separate memory review as impossible. A scoped note test failed first, then passed on SQLite, including chat exclusion and feature withdrawal. It shares the four-note limit, byte budget, recheck and Why projection. Targeted Ruff checks passed.

## 2027-01-02 UTC · Windows freedom P2 first word · Skip empty dictionary work on ordinary turns

A first-delta comparison exposed a slowdown. A new empty-dictionary regression failed before this change. It passed on SQLite after, including immediate shared visibility, revocation and local replacement. Six-turn profiles reduced mean composition from roughly 33 to 9.5 ms under instrumentation. End-to-end first-delta timing is a separate measurement.

## 2027-01-02 UTC · Windows freedom P5 Windows review · Show the automatic clock and check the actual diary

Two new wording and clock checks failed first and all three selected checks then passed. Prior full fresh WPF pass captured 403 images with a populated choice diary. Restart stalled in the teaching-method assertion. The focused journey passed. Added server and panel cross-checks, validated private evidence without displaying IDs, and restricted an over-eager scripted origami answer to its fixture. The final paired run is recorded separately.

## 2027-01-02 UTC · Windows freedom P1 final overlap rule · Judge facts independently of creative output

The chat-only fortnight showed clear facts going to review merely because ADA also offered ideas. Two new checks failed first. Nine targeted checks then passed, including a real SQLite publication with a simultaneous idea and the privacy conflict checks. Changed-file Ruff passed. The same frozen model results will be replayed to check false saves.

## 2027-01-02 UTC · Windows freedom contracts · Refresh the exported API and matching client examples

The real-response/schema equality check failed against the old export. Regenerated it with the fake server and validated the entire synthetic SQLite scenario. A failing timestamp check found unsanitized new source dates. The normalizer and the exported dates now agree. Portable fixture validation and project-wide Ruff check and format check passed.

## 2027-01-02 UTC · Windows freedom P5 · Keep night review responsive in populated spaces

A Windows restart journey stalled on overnight review. The new selection test reproduced five index scans for three test exchanges on SQLite. Reusing the index but constructing a new attribution store still performed two. Passing the scoped store through attribution brings it to one per call. The test also verifies a second call scans again. Both SQLite and isolated PostgreSQL passed the focused rerun. The restart diagnostic passed its night action in 1.59 seconds with the change. The complete journey and regression evidence are tracked separately.

## 2027-01-02 UTC · Windows freedom P5 · Verify the clock, restart and review controls

The Settings binding was looking for Mind on the settings object. A failing UI contract check led to a Window-level binding. The focused screen run passed four checks, with one other database parameter skipped. Inspected all nine pages at 100% and 150% rendering. Synthetic WPF journeys passed on fresh and restarted data with additional route timing diagnostics, 403 and 346 captures including large text. The first process preceded the index optimization and the restarted process used it. This fixes an earlier test timeout. Night review checks the real app button, successful result and matching item and uses the API's 45-second request budget. Clean matrix and release results follow separately.

## 2027-01-02 UTC · Windows freedom verification · Keep client capability snapshots stable

A regenerated capability snapshot caused the general Android chat tests to loop in the virtual clock. A thread sample showed ScheduleController refresh during ChatViewModelTest setup. Stopped the isolated test worker. A new failing contract assertion caught active scheduling in the fixture. Restored the original two capability snapshots and pinned their field sets on regeneration. Two focused fixture checks passed. The offline Gradle rerun passed 564 tests in 95 suites with no skips. Lint reported zero errors and 50 warnings. Debug assembly succeeded. Windows passed 263 tests, locked publish and isolated startup, duplicate protection and exit. The standard all-features large-text journey passed both fresh and restarted states with 749 synthetic images. The wake subset passed 11 tests, 87/96 synthetic detections and 67/72 joined openings, with zero false activations in 264 confusables and eight simulated hours. Breeze passed six isolated worker tests. Physical audio and a phone were not used.

## 2027-01-02 UTC · Windows freedom P1 · Accept attributed suggestions after owner review

The first full SQLite and PostgreSQL pass had 3,175 successes, 48 failures and 97 skips. Of 24 failing scenarios on both dialects, 23 assumed an untouched offered feature was off. The other exposed a 409 when saving a reviewed suggestion. A new test reproduced it on ordinary wording and checks an invalid stamp, exclusion, later approval and idempotent replay. Both new and earlier approval cases passed on SQLite. Rerunning the original failures and new regression together passed 50/50 on SQLite and disposable PostgreSQL. A fresh full run follows.

## 2027-01-02 UTC · Windows freedom verification · Exercise explicit refusals and the new defaults

Preserved unauthenticated and foreign-owner denial, stale approval, literal source and undo checks. Tests also exercise empty authorized views, an explicitly disabled destination dictionary, permission-revoked routine data, manual approval of definitions and grants restored by the owner. The paired 50-case rerun passed on both database engines.

## 2027-01-02 UTC · Windows freedom P5 · Check teaching history once and verify the full Windows journey

The teaching regression first counted repeated dependency scans. It now expects one scope scan plus the separate clock-home check for each view, including a second fresh view. The fixture waits for an active request within the normal client deadline and checks the actual proposed method without resubmitting. All 100 affected Python checks passed on SQLite and disposable PostgreSQL after this change. Ruff check and format passed on 792 files. No migration or Android source changed.

The second full Python run at f269458 recorded 3,224 passed, 97 skipped and a loopback timeout in the SQLite laptop-voice capability check. The unchanged module passed 27/27. The specific case then passed on both engines three times. Combining that collection with targeted reruns, native PostgreSQL 18 restore including PDF, PostgreSQL 17 nightly recovery and eight authenticated ASU cases gives 3,261 distinct passes among 3,321 collected IDs. The 60 unrun IDs cover 30 inapplicable dialect parameters, eight local-model probes, 14 ASU vision parameters and eight alternate ASU parameters. The separate CPU Breeze environment ran six additional tests after the module skip in the main environment. The two new teaching IDs are in the subsequent 100-test run. No local Ollama calls.

Windows locked restore, 263/263 tests and Release package passed. The synthetic wake suite passed 11/11 with 87/96 detections, 67/72 joined openings retained and no triggers on 264 confusables or eight accelerated synthetic hours. The offline Android debug suite passed 564 tests in 95 suites with no skips. Lint had zero errors and 50 warnings. Physical microphone, owner use, accounts, real application closure, hardware accessibility and installation remain separate from these results.

The full WPF journey initially passed, then intermittently lost the teaching review during proposal or feedback withdrawal. The latter could mistake an empty, closed panel for a successful withdrawal. The new regression showed that a withdrawn vote led to four checks of the same link index. The reader now retains the verified index through the per-record fallback within a single projection. The independent stop decision survives. In separate instrumented restarts the proposal and withdrawal went from 7.28 and 6.50 seconds to 1.38 and 1.08 seconds. Their timing does not prove a sole cause. After removing the temporary probes the normal all-features journey passed both fresh and restart runs with 403 and 346 captures. All nine pages were inspected at 100% and 150% in the earlier full run.

Real ASU evaluation used invented text only. Of 243 cases, 18/20 clear facts were recognized, 17/20 reached the application and 13/20 saved automatically. None of the 19 automatic saves across the set were judged incorrect. Twenty negative controls had no findings. Useful ideas scored 14/20 by manual judgment. Corrections scored 10/20. Direct Second look challenged the sleep plan but the automatic reading abstained. In a separate fourteen-day synthetic chat two personal facts remained pending, neither was saved automatically and four of ten creative attempts finished. Median time to first streaming text increased from 67.13 to 75.44 ms across 80 scripted pairs and from 977.14 to 1,031.03 ms across 12 ASU pairs. This misses the latency target. Detailed examples, evidence and the isolated launcher remain outside the repository.
