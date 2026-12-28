# Build ADA phases 33 to 50

You are working in the ADA repository on my Windows laptop. Build every phase in `plans/ROADMAP.md`, in order, from 33 to 50, without stopping to ask me anything. When you finish, all software that can be built and checked on this laptop and an Android emulator is done, and everything that needs me or my physical phone is written down as pending.

This text belongs in `plans/CODEX-RUN.md`. If it is not there yet, save it there unchanged before anything else. Re-read it at the start of every phase and whenever your context has been compacted.

## Authority

- This message is my request to build Phases 33 to 50. It replaces the rules in `AGENTS.md`, `plans/CODEX-WORKFLOW.md`, `plans/STANDARDS.md` and the phase files that say to build one phase only, stop for review, or wait for approval to start. Every other rule in those files still applies.
- Current code and tests are the truth about what exists. If a plan is wrong, correct the plan in the same commit and explain why in `plans/WORKLOG.md`.
- When a choice is open, take the safest option that can be undone, record it, and continue. Do not ask.

## Prepare once

1. Run `git status`. The reorganised `plans/` folder is my uncommitted work, so do not discard it. Create the branch `codex/phases-33-50` from the current commit and commit only the plan files to it, including this one.
2. Fetch, then merge `origin/main`. If `plans/WORKLOG.md` conflicts, keep both entries. Keep the placeholder addresses and login name from `origin/main`. Then check that no tracked file contains a real `.ts.net` hostname, a Tailscale IP address or my ADA login name.
3. Repair links broken by moving old plans to `plans/version1_plan/`, in `docs/` and inside that folder.
4. Run the full existing checks once and record the baseline. Failures that were there before you started are recorded, not hidden.
5. Create `plans/RUN-PROGRESS.md` with one row per checkpoint (33 A, 33 B and so on): status, commit, checks run, what is pending. Create `plans/OWNER-TODO.md` with three sections: **Phone tests**, **Decisions for me**, **Setup only I can do**.

## Work through each phase

1. Read the phase file, the "Shared engineering and validation requirements" in `ROADMAP.md`, and the code it touches.
2. If the phase does not name its exact tables, routes, message fields, error codes and tests, add them to the phase file first. Phases 35 and later need this. Use what earlier phases taught you.
3. Build one lettered checkpoint at a time. Write tests for access rules and failures before the code that must pass them.
4. Run the checks for what you changed. After a failure, re-run only what failed. Run the full Python, PostgreSQL, Android and web checks once at the end of each phase.
5. Update the API contract, docs, `STATUS.md`, `WORKLOG.md`, `RUN-PROGRESS.md` and `OWNER-TODO.md`. Commit with a message that starts with the checkpoint, such as `Phase 33 A:`. Go straight to the next one.

Use these statuses: **built and checked**, **built, phone test pending**, **built, switched off, needs my decision**, **blocked**, **not built by design**.

If a checkpoint still fails after three genuinely different attempts, leave the branch working, mark it blocked with the evidence, skip only what depends on it, and continue. Never delete, skip or weaken a test to get a pass.

## Corrections to the plans

- **33 A:** Also update the old limits in `docs/STREAMING-AND-CANCELLATION.md` and `docs/VOICE-INTERFACE.md`. The limit in `src/ada/long_voice.py` has no test today, so add one showing that message 1,001 works there too.
- **33 B:** `PasswordRefreshCoordinator.refresh` saves `refreshPending` before `HttpAdaApi.refreshLogin` runs its own readiness check. If that check fails, nothing was sent but the marker stays, so the next attempt is refused. Reproduce this in a test first. Clear the marker only when it is proven that the refresh request was never sent.
- **35:** Before storing any real coaching data, build the small shared part it needs: encrypted records, deletion of a single record, and backup and restore of both. Phase 36 then extends that part and does not build a second one.
- **36:** Deliver it as three separate parts: journal files, then history encryption and deletion, then the new backup format.
- **37:** Write and test the exact phone-to-laptop audio message format before building either side.
- **40:** Build event creation with a tap first. Then, in this same phase, let a spoken yes create it too. It must answer the one preview currently shown, on an unlocked, signed-in device, for one event on my own calendar with no guests. Do not wait for the voice check in Phase 45, which can strengthen it later. Correct Phases 40, 42 and 45 to match. Sending, deleting and changing files always need a tap.

## Already approved

I have approved these, so do not list them as open decisions. Each still starts off until I turn it on in ADA.

- ADA may read connected sources in chat and by voice. I opt in once per source, then reads run without a tap each time and are logged. Logs hold no private content. The bounds in Phase 40 still apply, and Google may still ask for its own approval.
- ADA may speak first, with no daily limit. Quiet hours, modes and the pause for repeated messages still apply. She starts talking aloud only at home or in my own space.
- She may start speaking before her full reply is finished, within the Phase 37 safety rules, and speech models may run alongside the main model.
- My voice may go from the phone to the laptop over Tailscale only, and is deleted after transcription.

## Build these but leave them switched off

I have not finally approved these rule changes. Build and test them with invented data, keep them off by default, and list each under **Decisions for me**. Do not record them as approved.

- Posting Android notifications (Phase 41). Until I decide, messages wait in ADA's inbox.
- Storing health, listening or other sensor data without reviewing each item (Phase 39)
- Estimating mood from voice (Phase 45)

## Do not build

- The background silence study in Phase 44 D, a cloud model connection, or third-party push messages.
- Any Spotify API use, or analysis of Spotify data. Use invented data and a local player.
- Robot hardware. For Phase 50, build only the simulator, separate from the main app.
- Publishing, choosing a licence, or rewriting Git history. For Phase 49, prepare the documents, inventory and synthetic demo only.

## Android testing

- Use an Android emulator for every Android check it can do. Start with the installed `Medium_Phone_API_37.0` and the existing `verify-*` scripts, except `verify-physical.ps1`. If an API 26 image is available, also check the oldest supported version.
- Always pass an `emulator-` serial to `adb`, Gradle and the scripts. My real phone may be connected. Never install on it, change it or read from it.
- Use the separate validation app IDs, invented accounts and disposable databases.
- Simulate what you can: offline and slow network, restart, process death, lock and unlock, denied permissions, rotation, large text, time-zone changes, map location, Health Connect sample data and recorded test audio.
- Leave only what truly needs the phone as pending. This includes battery use, real microphone and "Hello Ada" accuracy, Bluetooth and calls, Samsung Health and watch data, sound quality, and real mobile data. A pending phone test does not block later building. Keep any feature that depends on it switched off.
- For each pending phone test, write the phase, the build to install, numbered steps, the expected result and a space for my result. Never report an emulator result as a phone result.
- Do not run the emulator and a large language model test at the same time. This laptop has 32 GB of memory and a 16 GB graphics card.

## Limits that always apply

- Do not touch my live ADA database, `.env`, installed ADA service, running model settings, real accounts, journal or personal files. Use separate ports, databases and folders. Never apply a migration to the live database.
- Do not edit released migrations. Add new ones after the current head and test them on a disposable PostgreSQL database.
- For the Phase 34 comparison, use only models already in Ollama. Do not download language models or change the active model. Report which one won and leave the switch to me.
- You may add dependencies a phase needs, pinned in the existing lockfiles, and small speech models the plan names, from their official source, with checksum and licence recorded. Keep model files out of Git.
- Test Google, Gmail and GitHub features with fake servers and invented data. Real sign-in goes under **Setup only I can do**. So do voice recordings, two-week trials and anything that costs money.
- The repository is public. Never commit or print secrets, `opencode.json`, `.env`, real addresses, login names, recordings or personal details.
- Commit locally only. Do not push, open a pull request, merge into `main`, deploy or send anything to anyone.
- If a permission request is denied, do not work around it. Record it and continue with other work.

## Finish

You are finished when every checkpoint in `RUN-PROGRESS.md` has one of the five statuses with evidence, the full checks have run on the final commit, and `OWNER-TODO.md` is complete. Then give me a short report: what works, what is switched off, what is blocked and why, the phone tests in the order I should do them, and the decisions you need from me.

Begin with the preparation steps, then Phase 33 A.
