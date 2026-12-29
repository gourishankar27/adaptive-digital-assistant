# ADA build evidence

[Run instructions](CODEX-RUN.md) · [Owner checklist](OWNER-TODO.md) · [Work log](WORKLOG.md)

Each checkpoint links to its specification. A dash marks outstanding work during
the run. Only a completed row has a status. Commit subjects are unique local
references until their hashes can be recorded in the next commit. A passing
build does not establish a phone result or enable an optional feature.

| Checkpoint | Scope | Status | Commit | Checks run | Pending |
|---|---|---|---|---|---|
| [33 A](phase-33-daily-reliability.md) | Remove the lifetime limits first | built, phone test pending | `dabdcd7` | 77 targeted Python cases passed across focused runs, 97 Android JVM tests, lint and APK, Ruff, contracts and 72 web tests passed | Native PostgreSQL restore and concurrency, emulator and phone test 1 remain unverified. |
| [33 B](phase-33-daily-reliability.md) | Survive an offline launch without reusing a login secret | built, phone test pending | `40e3133` | 142 Android JVM tests, lint, debug and test APK builds, 14 password tests and Ruff passed | Emulator, PostgreSQL and phone test 1 remain open. |
| [33 C](phase-33-daily-reliability.md) | Separate local wake permission from private server access | built, phone test pending | `b4658fa` | 107 JVM tests plus 9 focused wake tests including calls, lint and APK builds passed | Emulator unavailable. Physical wake, call and battery checks 2–3 pending. |
| [33 D](phase-33-daily-reliability.md) | Device acceptance and handoff | blocked | `5fa43b1` | 770 Python passed, 635 skipped. Core and native speech each passed 368 JVM tests, lint and both APK builds. Eight install guards passed. Web 72 passed | Policy blocked emulator launch. Device UI, PostgreSQL, browser integration and phone tests 1–3 remain open. |
| [34 A](phase-34-local-model-and-identity.md) | Establish a comparable benchmark | blocked | `0262177` | Verified 2 manifests and 8 layers, 140 synthetic Python tests passed across two runs, 80 gated skips, Ruff clean | Dedicated Ollama launch denied. No latency, quality, soak, residency, image or speech certification. No winner. |
| [34 B](phase-34-local-model-and-identity.md) | Align residency and release behavior | built and checked | `84c7d7b` | 14 new red tests, then 164 focused Python passes and 28 gated skips. Ruff clean | Live reload and timing are blocked by 34 A. Optional shutdown release defaults off. |
| [34 C](phase-34-local-model-and-identity.md) | Apply identity without changing permissions | built, phone test pending | `c1abc43` | 806 passed, 639 skipped in full pytest, Ruff clean. 369 JVM tests per Android variant, lint, both APK builds and 72 web tests passed | Phone test 4, emulator, PostgreSQL, browser integration and real-model identity checks remain open. |
| [35 A](phase-35-adaptive-goals.md) | Owner agreement and controls | built and checked | `ec17300` | 41 storage checks passed, 46 skips, additional DDL, v8 reader and 4 policy cases passed. 7 Android JVM tests, contracts and Ruff passed | Native PostgreSQL and cross-host recovery remain unverified. Synthetic pilot only. Capability stays disabled through integration. |
| [35 B](phase-35-adaptive-goals.md) | Decide whether to raise the goal | built and checked | `83b0373` | 29 companion and curiosity tests passed, 29 gated skips. Six opening cases passed after corrections. 62 JVM tests and a memory-off regression passed. Web contracts and Ruff clean | Capability withheld until integrated. Direct trials, native races and emulator remain open. |
| [35 C](phase-35-adaptive-goals.md) | Learn without moving the target | built and checked | `11d5bf4` | 26 focused Python passes, 19 gated, 6 refusal and 1 extra correction cases passed on follow-up, 63 JVM passes, Ruff and contract generation | Native concurrency, restore and real use in D/E. Pilot remains disabled. |
| [35 D](phase-35-adaptive-goals.md) | Data and API proposal | built and checked | `54bad60` | 11 Python passes, 11 gated, 9 JVM passes, Ruff and regenerated contract check | Native row locks, device UI and integrated exercise in E. Default off. |
| [35 E](phase-35-adaptive-goals.md) | Verification and exit | built, phone test pending | `12cd482` | 849 Python passed, 677 skipped, 1 stale schema label failed then passed alone after fix. Ruff clean. 373 JVM per variant, both APKs and lint after fix. 72 web tests, typecheck, contract, build, lint passed | Phone test 5, two-week product trial, native PostgreSQL and browser, emulator and later Windows handoff. Coaching off by default. |
| [36 A](phase-36-journal-and-private-history.md) | Start with a file people can read | built, phone test pending | `c19059b` | 7 file tests passed plus 2 repair checks and 1 real Windows ACL, DPAPI and TCP case. 57 JVM passed with lint, then 3 recovery controller cases passed. Generated contract and Ruff passed | Operator root disabled. Device procedure in 36 D. Native PostgreSQL, emulator, managed erasure and backup gates remain open. |
| [36 B](phase-36-journal-and-private-history.md) | Make local collection sustainable | built and checked | `ab286ab` | 4 focused Python passes after scope fixture repair, 4 PostgreSQL variants gated. 56 JVM tests and Android lint passed. Ruff, OpenAPI and generated types passed | Default off. Native, emulator and physical coverage pending. Dependent erasure follows in C. |
| [36 C](phase-36-journal-and-private-history.md) | Erase what ADA controls | built and checked | `8321936` | 35 focused Python cases passed, 37 gated. 3 mixed-record and interruption checks passed after a new regression. 2 Android controller tests passed. Contract and Ruff passed | Managed archive retirement in D. Native locks and physical handoff still gated. No erasure of unlinked text or exported copies. |
| [36 D](phase-36-journal-and-private-history.md) | Interfaces and acceptance | built, phone test pending | `1c31f5d` | Full Python 872 passed and 698 gated, Ruff clean. 378 JVM tests per variant. Both APKs and lint passed after D8 correction. Web 72 tests plus build, contracts, typecheck and lint passed | Phone test 6, second Windows account, native PostgreSQL database and browser, emulator. Personal use remains off. |
| [37 A](phase-37-laptop-speech.md) | Choose recognition by error and delay | built, phone test pending | `c8a3485` | 14 wire and vocabulary checks passed, 1 PG skip. 10 scoring and private history checks passed, 8 PG skips. Android PrivateHistoryTest, contract and Ruff passed. 76 synthetic CPU clips | Owner holdout, actual phone, LLM overlap and optional pack rights remain open. |
| [37 B](phase-37-laptop-speech.md) | Version the audio path | built, phone test pending | `600d1e0` | 9 Python cases passed plus three selective reruns, 5 PG skips. Ten interrupted loopback uploads, native synthetic worker, 58 Android unit tests, web contract and Ruff passed | Private ingress provisioning, emulator and phone tests pending. Server adapters default off. |
| [37 C](phase-37-laptop-speech.md) | Deliver Bella without speaking unsafe partials | built, phone test pending | `7460bcc` | Full Python 911 passed and 708 skipped. Follow-up playback suite 16 passed and 5 PG skips. Ruff passed. Both Android variants 382 each, lint and both APK builds passed. Web 72 and build, lint, types and contracts passed | Dedicated PostgreSQL and browser gate unavailable, emulator launch denied. Phone test 9, rights review and headroom remain pending. |
| [38 A](phase-38-hands-free-and-offline.md) | Tune before training | built, phone test pending | `b9a7335` | 6 Python tests, Ruff, 2 Android unit tests and instrumented test compilation passed. 400 synthetic keyword comparisons plus isolated template probes | Live phone accuracy, 24-hour negative trial, explicit enrollment and battery check pending. No activation. |
| [38 B](phase-38-hands-free-and-offline.md) | Complete 33.2 with honest provenance | built, phone test pending | `9df6031` | 75 Python passed, 75 skipped. Targeted Android 62 passed in each variant. Core and private APK, private lint, Ruff, contract generation and web contract check passed | PostgreSQL native gate unavailable. Emulator and live validation outstanding. Validation only, disabled. |
| [38 C](phase-38-hands-free-and-offline.md) | Separate local utilities from sending | built, phone test pending | `600eebe` | 97 Android JVM tests passed. Core debug APK and lint passed | Emulator denied. Verify OEM clock handler and mobile reconnection in test 12. |
| [38 D](phase-38-hands-free-and-offline.md) | Complete 33.4 on Windows | built, phone test pending | `253a806` | Full Python 934 passed, 720 skipped and 1 failed then fixed. Both focused contract cases and new dictation check passed. Ruff clean. 392 JVM tests in each build, lint and both APK tasks passed. Web 72 passed plus decoder regression, typecheck and build fixed | Native PostgreSQL and browser unavailable. Emulator denied. Real credential, tray, microphone and paired phone checks pending. Automatic wake disabled. |
| [39 A](phase-39-health-listening-and-bedtime.md) | Sleep first, then activity | built, switched off, needs my decision | `bbd47c2` | 7 focused Python passed, 9 PostgreSQL skips. Android 3 tests passed, lint and APK passed. Ruff and generated web contract passed | Automatic storage remains off pending decision. Emulator, native PostgreSQL and phone test 14 remain open. |
| [39 B](phase-39-health-listening-and-bedtime.md) | Start a permitted listening history | built, switched off, needs my decision | `a223882` | 15 Python passed, 17 PostgreSQL skips. Six Android JVM tests passed, Ruff and generated web contract passed | Automatic intake remains off. Emulator unavailable. Phone test 15 covers timing, focus and interruptions. |
| [39 C](phase-39-health-listening-and-bedtime.md) | Owner-started bedtime | built and checked | `745098e` | Full Python 949 passed, 735 skipped. Ruff and format clean. Core and private builds 399 JVM tests each, lint and debug and test APK builds passed. Web 73 passed, contracts, lint, types and build clean | PostgreSQL and browser integration gates unavailable. Emulator launch denied. The bedtime capability defaults off. |
| [40 A](phase-40-bounded-tools-and-calendar.md) | Authorize the request before fetching evidence | built and checked | `Phase 40 A:` | 35 Python passed and three PostgreSQL skips, then one corrected fixture passed. Four isolated evaluator cases passed. Ruff and web contract passed | Provider enrollment and visible temporary cards follow separately. No live account access. |
| [40 B](phase-40-bounded-tools-and-calendar.md) | Validate the actual Google connection | — | — | — | Awaiting implementation |
| [40 C](phase-40-bounded-tools-and-calendar.md) | Keep provider material temporary | — | — | — | Awaiting implementation |
| [40 D](phase-40-bounded-tools-and-calendar.md) | Create one event, confirm once | — | — | — | Awaiting implementation |
| [41 A](phase-41-modes-and-outreach.md) | Manual authority first | — | — | — | Awaiting implementation |
| [41 B](phase-41-modes-and-outreach.md) | Decide whether, when and where | — | — | — | Awaiting implementation |
| [41 C](phase-41-modes-and-outreach.md) | Deliver quietly before adding sound | — | — | — | Awaiting implementation |
| [41 D](phase-41-modes-and-outreach.md) | Promise capture and exit | — | — | — | Awaiting implementation |
| [42 A](phase-42-windows-actions-and-mcp.md) | Classify the operation before execution | — | — | — | Awaiting implementation |
| [42 B](phase-42-windows-actions-and-mcp.md) | Build a narrow helper | — | — | — | Awaiting implementation |
| [42 C](phase-42-windows-actions-and-mcp.md) | Make confirmation enforceable | — | — | — | Awaiting implementation |
| [42 D](phase-42-windows-actions-and-mcp.md) | Add one MCP extension | — | — | — | Awaiting implementation |
| [43 A](phase-43-gmail-github-and-calendar-changes.md) | Reschedule only after creation is reliable | — | — | — | Awaiting implementation |
| [43 B](phase-43-gmail-github-and-calendar-changes.md) | Gmail search and summaries | — | — | — | Awaiting implementation |
| [43 C](phase-43-gmail-github-and-calendar-changes.md) | Project history | — | — | — | Awaiting implementation |
| [43 D](phase-43-gmail-github-and-calendar-changes.md) | Delete last | — | — | — | Awaiting implementation |
| [44 A](phase-44-places-focus-and-music.md) | Infer cautiously on the phone | — | — | — | Awaiting implementation |
| [44 B](phase-44-places-focus-and-music.md) | Offer help matched to context | — | — | — | Awaiting implementation |
| [44 C](phase-44-places-focus-and-music.md) | Focus and music | — | — | — | Awaiting implementation |
| [44 D](phase-44-places-focus-and-music.md) | Optional study for the cut quiet check-in | — | — | — | Awaiting implementation |
| [45 A](phase-45-speaker-mood-and-watch.md) | Optional speaker verification | — | — | — | Awaiting implementation |
| [45 B](phase-45-speaker-mood-and-watch.md) | Mood in the owner's terms | — | — | — | Awaiting implementation |
| [45 C](phase-45-speaker-mood-and-watch.md) | Watch feasibility and private clips | — | — | — | Awaiting implementation |
| [46 A](phase-46-study-and-code-companion.md) | Quiz from an actual source | — | — | — | Awaiting implementation |
| [46 B](phase-46-study-and-code-companion.md) | Rubber duck | — | — | — | Awaiting implementation |
| [46 C](phase-46-study-and-code-companion.md) | Argue with me | — | — | — | Awaiting implementation |
| [47 A](phase-47-on-demand-vision.md) | Test the existing model first | — | — | — | Awaiting implementation |
| [47 B](phase-47-on-demand-vision.md) | Capture once | — | — | — | Awaiting implementation |
| [47 C](phase-47-on-demand-vision.md) | Save a location only when requested | — | — | — | Awaiting implementation |
| [48 A](phase-48-people-life-search-and-recaps.md) | People and private playback | — | — | — | Awaiting implementation |
| [48 B](phase-48-people-life-search-and-recaps.md) | Life search with sources | — | — | — | Awaiting implementation |
| [48 C](phase-48-people-life-search-and-recaps.md) | Weekly first, then longer stories | — | — | — | Awaiting implementation |
| [48 D](phase-48-people-life-search-and-recaps.md) | What works for me | — | — | — | Awaiting implementation |
| [49 A](phase-49-release-and-model-choice.md) | Establish rights and a clean public boundary | — | — | — | Awaiting implementation |
| [49 B](phase-49-release-and-model-choice.md) | Reproducible setup and model selection | — | — | — | Awaiting implementation |
| [49 C](phase-49-release-and-model-choice.md) | Demo and commercial boundary | — | — | — | Awaiting implementation |
| [50 A](phase-50-desk-robot.md) | Simulate the experience | — | — | — | Awaiting implementation |
| [50 B](phase-50-desk-robot.md) | Prove the safety boundary before movement | — | — | — | Awaiting implementation |
| [50 C](phase-50-desk-robot.md) | Add optional expression | — | — | — | Awaiting implementation |
