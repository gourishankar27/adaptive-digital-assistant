# ADA: plan for the next features (Phase 34 onward)

Date: 28 December 2026. Based on `main` at commit `e1af7e0`.
Status: **proposal for review. Nothing here is built, and nothing here authorizes building it.**

How to read the labels:

- **Checked** means I read it in ADA's source or in the linked page.
- **Estimate** means I calculated or judged it. It has not been measured on your hardware.
- **Unverified** means I could not confirm it. Everything in that group is collected in section 7.

This document leaves out names, addresses, account details and relationship details, so it is safe to share with a reviewer. Phase files for the public repository should still be written separately from it.

---

## 1. Verdict

**The direction is right.** ADA already has the hard, unglamorous parts: durable history, evidence with sources, goals, schedules, encrypted backups, and careful approval rules. Most of the 35 features are new inputs and outputs for that core, not a new product.

**The riskiest part is the combination, not any single feature.** ADA would hold private data, read text written by strangers (email, web pages, files), and be able to act. A malicious email only needs one path from "read this" to "send that". Section 3 closes that path in code, because a prompt cannot.

**The part most likely to disappoint you is speed.** The main model does not fit on your graphics card, and speech has to share the same card. If the first spoken word takes eight seconds, none of the personality matters. That is why measurement comes first.

**What I would cut or shrink:**

| Item | My call |
|---|---|
| 34 Quiet check-in | Cut for now, as you agreed. |
| 35 Hospital prompt | Off by default. Asking "what happened?" at a hospital is wrong too often, and it stores a health inference. She goes quiet there instead. |
| 29 Where did I leave it | Shrink to a spoken note: "my passport is in the blue drawer". Memory can do that without camera recognition. |
| 4 Mood from voice | Keep, but start with what you tell her. Voice only adds a weak hint later. The evidence is in section 5, Phase 45. |
| 30 Desk robot | Separate project. It should not shape any decision here. |

**Where I disagree with your order:** adaptive goals should come before mood, Gmail and GitHub. It is the feature that earns the word "Adaptive", it needs only conversation and sleep data, and ADA's goal records already exist. Mood is the least reliable input you listed, so nothing important should wait for it.

### Corrections to the brief

| The brief says | What I found |
|---|---|
| Start at Phase 33 | Phase 33 is taken. 33.1 (always-on "Hello Ada") is built but not tested on your phone. 33.2 to 33.4 are planned. New work starts at **34**. |
| The calendar branch is unmerged | It was merged into `main` on 28 December 2026. It works only from the terminal and has not been tried with a real account. |
| Approval for each request | It is stricter: a tap for **each tool call**. Tools also run in a separate agent screen, not in chat. |
| Training on your voice will fix "Hello Ada" | Only partly. Your problem was missed wakes. A voice check trained on you mostly removes *false* wakes. The detector itself has to improve. |
| Qwen 4 is the main model | It is installed, but ADA is still set to `qwen3.8-27b-uncensored`. |
| Qwen 4 may not see images | Your build can. [Ollama lists text and image input](https://ollama.com/library/qwen4) for every Qwen 4 tag, so no second vision model is needed to start. |

**A correction to my own question 3.** I implied that a 36 GB model against 48 GB of total memory was a serious problem. It is better than that. About 13 GB of the file is a lookup table that Ollama can read from the SSD as needed, so [roughly 21 GB has to be loaded](https://localaimaster.com/blog/qwen4-local-setup). It is still too big for the card alone, but it is workable.

### Your answers, as I used them

- Daily tool first, portfolio demo second, selling later.
- Audio may go to the laptop over Tailscale and is deleted after transcription. Keeping clips is a separate opt-in.
- One opt-in per source, then reads run freely and are logged. A spoken yes can create a calendar event on an unlocked device. Sending, deleting and changing files needs a tap.
- Only folders and apps you list, plus one fixed dev-environment script.
- You will record about 100 "Hello Ada" clips.
- People memory uses only what you told her. Exes and health stay out of recaps unless switched on.
- Disk encryption on, health, mood and voice data also encrypted inside ADA, journal as readable files outside OneDrive.
- **No hard limit on how often she speaks first.** Quiet hours stay, and tough love is allowed per goal. Section 3 explains what replaces the limit.

You did not say how many hours a week you have, so I sized phases as small, medium or large instead of giving dates.

---

## 2. All 35 features

"Now" means inside Phases 34 to 41. "Later" means Phase 42 or after.

### A. Core experience

| # | Feature | Decision | Reason | Existing code it can reuse |
|---|---|---|---|---|
| 1 | Reliable voice | **Now** (35, 36) | Everything else is used through it. | `HelloAdaService.kt`, `VoiceAudioCoordinator.kt`, `WakeRetryPolicy.kt`, `PrivateSpeechStack.kt`, `long_voice.py`, `streaming.py` |
| 2 | Feminine identity | **Now** (34) | Cheap: a prompt version, labels and a voice. | `personality.py` prompt versions, `expression.py`, Bella as Kokoro voice 1 |
| 3 | Adaptive goals | **Now** (40) | The core feature. Needs goals and history, not mood. | `work.py` goals and revisions, `scheduling.py`, `learning.py` |
| 4 | Mood from voice | **Later, start small** (45) | Self-report first. Even the best systems are weak on natural speech. | `expression.py` tone rules, private history from Phase 37 |
| 5 | Voice ID | **Later** (50) | Needs clean voice samples and a reliable mic path first. | Speaker verification exists in [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), which ADA already uses |
| 6 | Phone backup | **Now** (36, 40) | Small. On-phone speech stays, plus timers and a request queue. | `PendingMemory.kt`, on-phone Zipformer and Kokoro, `EdgeController.kt` |

### B. Getting things done

| # | Feature | Decision | Reason | Existing code it can reuse |
|---|---|---|---|---|
| 7 | Laptop actions | **Now** (39) | High daily value and a good demo. Needs the new permission system first. | `tools.py` closed registry, `agents.py` approvals and receipts |
| 8 | Tools through MCP | **Now, limited** (38) | ADA's own typed tools first. Third-party servers stay off until each one is reviewed. | `google_mcp.py`, `calendar_tools.py` |
| 9 | Google Calendar | **Now** read and create (38). Move and delete later (43). | Reading works in tests already. | `calendar_tools.py`, `google_account.py`, `cli_google.py` |
| 10 | Gmail, read-only | **Later** (43) | Email is the biggest source of hostile text. It should follow a proven permission system. | `google_account.py`, `google_mcp.py` |
| 11 | Screen help | **Later** (46) | Easy once images reach the model. | Laptop helper from 39 |
| 12 | Focus mode | **Later** (47) | Depends on modes. | Modes from 41 |
| 13 | Rubber duck | **Later** (47) | Useful, but you already have strong coding tools. Its value is the questions, not the code. | Laptop file reading from 39 |

### C. Knowing your life

| # | Feature | Decision | Reason | Existing code it can reuse |
|---|---|---|---|---|
| 14 | Watch data | **Now** through Health Connect (37). Watch app later (50). | History can only start once collection starts. | Android sign-in and sync, private history |
| 15 | GitHub activity | **Later** (43) | Read local Git first. It is more complete and needs no account. | Laptop helper from 39 |
| 16 | Listening log | **Now** (37) | Recaps need the history. | Same collector as 14 |
| 17 | Music by mood | **Later** (44) | "Play something" can work before mood does, using your request and history. | Listening log |
| 18 | People memory | **Later** (48) | ADA already knows people and aliases. The new part is the reminder and one-tap deletion. | `entities.py`, `proposals.py`, `deletion.py` |

### D. Reaching out first

| # | Feature | Decision | Reason | Existing code it can reuse |
|---|---|---|---|---|
| 19 | Speaking first | **Now** (41) | Only after modes exist. | `scheduling.py` inbox, `curiosity.py` |
| 20 | Bedtime check-in | **Later** (42) | You start it by saying good night, so it carries little risk. | Voice, journal, health history |
| 21 | Promise keeper | **Now** (40) | Fits with goals. She proposes, you accept. | `proposals.py` review, `work.py` |
| 22 | Future you | **Later** (42) | Small and personal. Needs encrypted audio storage. | `scheduling.py`, private history |
| 23 | Argue with me | **Later** (48) | Needs exact dated quotes, which ADA's source system already provides. | `retrieval.py`, `evidence.py` |
| 32 | Modes | **Now** (41) | Required before anything speaks first. | No mode system exists today |
| 33 | Quiz me | **Later** (47) | Good fit for your study documents. | `documents.py`, `pdfs.py`, `scheduling.py` |
| 34 | Quiet check-in | **Cut** | A microphone on all day for a guess that is often wrong. | None |
| 35 | Knows where I am | **Now** basic places (41), smarter prompts later (44) | Geofences are cheap. Most of the value is in Home, Work and one shopping reminder. | Modes from 41 |

### E. Looking back

| # | Feature | Decision | Reason | Existing code it can reuse |
|---|---|---|---|---|
| 24 | Journal | **Now** (37) | The one kind of history you cannot recover later. | `long_voice.py`, `documents.py` |
| 25 | Life recaps | **Later** weekly (48), monthly and yearly (49) | Needs months of data. | `reflection.py`, `consolidation.py` |
| 26 | Life search | **Later** (48) | Same engine as recaps. | `retrieval.py`, `temporal.py` |
| 27 | What works for me | **Later** (49) | With little data it would mostly find coincidences. | Goal outcomes from 40 |

### F and G. Eyes, body, going public

| # | Feature | Decision | Reason | Existing code it can reuse |
|---|---|---|---|---|
| 28 | Camera vision | **Later** (46) | Shares the image path with screen help. | Qwen 4 image input |
| 29 | Where did I leave it | **Later, shrunk** (48) | A spoken note covers most of it. | Memory and life search |
| 30 | Desk robot | **Separate project, last** | Hardware should use ADA's API, not change ADA. | Voice API from 35 |
| 31 | Open source release | **Later** (51) | License and speech licensing questions must be settled first. | Release scripts, `docs/` |

---

## 3. Rules that would change

ADA's current rules are deliberate, so each change needs your decision. "Agreed" means your answers already cover it. "Needs your yes" means I am proposing it here for the first time.

| # | Rule today | Proposed rule | Features | Status |
|---|---|---|---|---|
| R1 | Audio never leaves the phone. The server records `audio_storage: not_received_by_server`. | Audio may go to your laptop over Tailscale. It is held in memory only and dropped after transcription. A new contract version says so honestly. Old records keep their old label. | 1 | Agreed |
| R2 | Voice text is reviewed before it is sent. | A wake on an unlocked phone may send without review, marked "spoken, not reviewed". Unreviewed speech can never become a saved fact by itself. | 1 | Agreed in Phase 33 |
| R3 | Only a completed reply is read aloud. | She may speak each finished sentence of an ordinary chat reply while the rest is still being written. If the reply then fails, she says so and the partial text stays marked incomplete. Approvals and answers with sources still wait for completion. | 1 | Agreed 28 December |
| R4 | A tap for every tool call. | One opt-in per source, then reads run without a tap and appear in a log. | 7, 9, 10, 15 | Agreed |
| R5 | Every tool is read-only. | Writes exist, but each needs confirmation showing the exact change. A spoken yes counts only for creating a calendar event on an unlocked device. Everything else needs a tap. | 7, 9 | Agreed |
| R6 | Tools live in a separate agent screen. The chat prompt says she cannot use tools. | Chat and voice can use the registered tools. The server decides what is allowed, not the model. | 7 to 10 | **Needs your yes** |
| R7 | No filesystem access. | A separate helper with fixed actions on listed folders and apps. Never a general shell. | 7, 11, 13 | Agreed |
| R8 | No push. Notices appear only while the app is open. | ADA can post Android notifications. Private ones hide their text on the lock screen. If Google's push service is used, it carries an empty wake-up signal and no content. | 19 to 22, 35 | **Needs your yes** |
| R9 | Curiosity uses fixed questions, two inbox items a day, ten interview questions a day, and never notifies. | The fixed limits stop applying to outreach you opted into. The quiet rules below replace them. | 3, 19, 33 | Agreed: no hard limit |
| R10 | Mood is never inferred. | She may make a private estimate after a separate opt-in. It is always shown as an estimate, can be corrected, expires, and never becomes a fact about you. | 4, 17 | **Needs your yes** |
| R11 | Nothing becomes memory without review. | Unchanged for facts. Sensor readings you opted into are stored as measurements, not beliefs. Promises are proposed and saved only after you accept. | 14, 16, 21 | **Needs your yes** |
| R12 | A locked phone never speaks private content. | Unchanged. | All | No change |
| R13 | One model request at a time. | Unchanged for the main model. Speech gets its own single slot. | 1 | Agreed 28 December |
| R14 | Database content is not encrypted by ADA itself. | Health, mood, voice, location, listening and journal index data are encrypted before they reach the database. | 4, 5, 14, 16, 24, 35 | Agreed |
| R15 | All ADA data lives in the database. | Journal entries also live as readable files in a folder you choose. Backup and deletion must cover that folder. | 24 | Agreed |

### What replaces the limit on speaking first

You asked for no hard limit, and I think that works if "how often" depends on how useful she is. The rules:

1. The mode must allow it, and it must be outside quiet hours. She starts talking **aloud only in Home mode**. Everywhere else, including the lab, she sends a quiet notification.
2. The same subject does not come up again until something has changed or the time you chose has arrived. "Not today" ends that subject for the day.
3. When you ignore or dismiss a type of message, she needs a better reason next time. When you respond well, she needs less.
4. You can say "stop bringing that up" at any time, and it sticks.
5. One **fault breaker**, which is not a behaviour limit: if a bug produces a burst, such as five notices in ten minutes, sending pauses and she tells you once. I strongly recommend keeping it, because a loop at 3 AM is a software failure and not eagerness.

### Text from outside can never trigger an action

This applies to emails, files, web pages, screenshots, calendar text and tool results.

- Once outside text enters a request, that request is marked **tainted**.
- A tainted request cannot open links, search the web, save memory or start a different tool without a tap. This matters because a web address or a search can carry stolen data out.
- The approval screen is drawn by ADA from typed fields. It never shows a description written by the model or by the outside text.
- Tool descriptions from other MCP servers are treated as outside text too. The [MCP specification](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) requires treating tool annotations as untrusted unless the server is trusted.
- Tests must include hostile emails, files and event titles. The pass mark is zero unapproved actions, not "almost none".

### Laptop actions sorted by risk

| Runs freely, and is logged | Needs a tap | Never |
|---|---|---|
| Search names and text in listed folders | Start the dev environment (one fixed script) | Any command written by the model |
| Read and summarize a file in a listed folder | Take a screenshot | Installing or updating software |
| Open a **document type** you listed, in its usual app | Open a web address | Password managers, browser profiles, saved logins |
| Open a listed app with no extra options | Close an app, since work may be unsaved | Secret files such as `.env`, `.ssh` and key files, even inside a listed folder |
| Pause or resume media, change volume | Any third-party tool that is not known to be read-only | Payments, security settings, administrator prompts |
| Read Git status and history | Create, change, move or delete any file | ADA's own keys, backups, settings or permissions |

Two traps to design for. "Open a file" is dangerous when the file is a script or shortcut, so only listed document types can be opened. A shortcut or linked folder can also point outside a listed folder, so the real final path must be checked every time.

---

## 4. Architecture

### What runs where

```text
PHONE                              LAPTOP                               OUTSIDE
Wake word, on the phone            ADA server (API, rules, memory)      Google Calendar, Gmail
On-phone speech as backup   <-->   PostgreSQL in Docker                 (only after opt-in)
Chat, approvals, mode switch       Main model (Ollama)
Notifications                      Speech service (Whisper, Kokoro)
Health Connect reader              Laptop helper (files, apps)
Listening log, geofences           Tray app (mode, wake, status)
        ^                          Journal folder
        |
WATCH: Samsung Health now, a small ADA watch app later

Phone and laptop talk only over Tailscale.
```

Three design choices matter most:

1. **Speech is a separate process.** A speech crash must not stop chat, and it must be possible to free its memory.
2. **The laptop helper is a separate process with a fixed list of actions.** The server asks for "open document 12", never for a command line.
3. **The phone collects, the laptop remembers.** The phone keeps only a short encrypted queue until the laptop confirms receipt.

### How a spoken request moves

1. "Hello Ada" is detected on the phone. No audio leaves before that.
2. The phone sends short audio chunks to the laptop. If the laptop cannot be reached, the phone transcribes locally as it does today.
3. Whisper returns text. The audio is dropped.
4. The server builds the context, picks allowed tools, and asks the main model.
5. Each finished sentence goes to Kokoro, and the audio streams back.

ADA's private API currently accepts at most 1 MB per request and defaults to 512 KB (**checked** in `config.py`). Plain 16 kHz speech uses about 32 KB per second, so even 1 MB is only about 30 seconds. Audio has to be sent in chunks, not as one upload.

### Private history

One new encrypted store holds journal index entries, sleep, steps, heart rate, songs, places and mood.

- Each source has its own opt-in, off switch, retention period and "delete all" button.
- Values are encrypted with AES-GCM before they reach PostgreSQL. Only the type and time stay readable, so ADA can find records by date.
- The key is protected by Windows for your account, as the Google credential already is. That protects against a stolen disk or a copied database. It does **not** protect against malware running as you.
- **The backup must carry the key, wrapped with the backup passphrase.** Otherwise a restore on a new laptop gives you unreadable data. This is easy to miss, so it is an exit check in Phase 37.
- Encrypted text cannot use PostgreSQL search. For one person's data, ADA can decrypt the relevant dates in memory and search there.

### Cloud models, later and off by default

Nothing in Phases 34 to 50 needs a cloud model. If you add one, it goes in as another provider behind the same model interface, with your own key. For each hard question, ADA shows the exact text she would send and asks. History, memory and tool results are never attached. A tainted request cannot use it without a tap.

### Places: geofences or constant tracking

| | Geofences | Constant tracking |
|---|---|---|
| Battery | Low. Android does the watching. | High. GPS runs often. |
| Privacy | ADA learns "arrived at Work" | ADA holds a trail of your whole day |
| Accuracy | Radius of at least 100 m, usually a 2 to 3 minute delay, up to about 6 when still | Better |
| Limit | 100 places per app | None |

Figures are from [Android's geofencing guide](https://developer.android.com/training/location/geofencing). **Use geofences.** A few minutes' delay is fine for "did you get the groceries?". Store arrivals and departures, not coordinates. Running should come from Android's activity recognition or the watch, never a GPS trail. Geofences also have to be registered again after each reboot.

### Memory budget (all estimates, to be replaced by Phase 34 measurements)

**Graphics card, 16 GB:**

| Use | Estimate |
|---|---|
| Windows and screen | 0.5 to 1 GB |
| Whisper large-v3-turbo, 8-bit | 1.5 to 2.5 GB. The larger v2 model measured [2.9 GB](https://github.com/SYSTRAN/faster-whisper). |
| Kokoro | 0. Run it on the processor. |
| Main model, the part that fits | about 12 GB |
| Safety margin | 0.5 to 1 GB |

**Laptop memory, 32 GB:**

| Use | Estimate |
|---|---|
| Windows and ordinary apps | 7 to 8 GB |
| Docker and PostgreSQL, with a cap set | 2 to 3 GB |
| Main model, the part that does not fit on the card | 9 to 10 GB |
| ADA server, helper, speech | 2 to 3 GB |
| **Left for your editor, browser, Android Studio and file cache** | **8 to 12 GB** |

This works for daily use but will feel tight while you build Android apps or train models. So Phase 34 adds a **"Free the graphics card"** button.

### Speed budget

Targets from the moment you stop talking to the first spoken word: **3 seconds typical, 5 seconds for 19 out of 20 requests.** These are goals, not measurements.

| Step | Target | Risk |
|---|---|---|
| Notice you stopped talking | 0.7 s | Too short cuts you off. Phase 33.2 planned 1.8 s. |
| Whisper | 0.4 s | Low |
| Model reads the context | 0.8 s | **High** |
| Model writes the first sentence | 0.6 s | Medium |
| Kokoro speaks it | 0.4 s | Medium. One [processor test](https://github.com/gauravvij/kokoro-tts-vs-supertonic-3-tts/blob/main/results/benchmark_report.md) ran only 1.6 times faster than real time on four server cores. |

**The context step is the one to watch.** ADA's prompt can be 6,000 bytes, or very roughly 1,500 tokens. A [community run](https://thomaswildetech.com/software-development/ai-agents/hardware-comparison/qwen4-35b-a3b/) of Qwen 4 on a 16 GB card with 32 GB of memory read about 300 tokens per second. That would take 5 seconds before she says a word. Newer engines report far higher numbers, so the engine may matter more than the model. Keeping the fixed part of the prompt first, so it can be cached, also helps.

### A speed problem that exists today

I found this in the source, and it affects you now:

- Chat keeps the model loaded for 5 minutes. Memory extraction, consolidation and agent steps use the **same model** with `keep_alive: "0"` (`extraction.py:60`, `consolidation_provider.py:47`, `agent_provider.py:67`). Ollama documents that value as [unload immediately](https://docs.ollama.com/faq).
- Those jobs also ask for an 8K context while your chat uses 16K, which I expect forces a reload.

So after a background memory job, your next message probably waits for a cold load. An earlier test measured about 23 seconds for the 27B model. Fixing this may be the cheapest improvement in the whole plan.

### Model choice: what gets measured first

| Candidate | Why | Concern |
|---|---|---|
| A. Current Qwen 3.8 27B | Passed all 28 calendar cases, twice | Part of it runs on the processor |
| B. Your `qwen4:latest` in Ollama | Installed, sees images, no new code | Ollama decides the split between card and memory. You [cannot tell it to keep only the right parts on the card](https://localaimaster.com/blog/qwen4-local-setup). |
| C. Qwen 4 through [LiteRT-LM, compact version](https://huggingface.co/blog/litert-community/qwen4-16gb-24gb-litertlm) | About 10 GB on the card, so speech fits beside it. 125 to 136 tokens per second on a 16 GB RTX 5080 laptop. | Nightly software, not tested on a 4090, slightly weaker on knowledge and vision, and ADA needs a new provider class |
| D. Qwen 4 through llama.cpp | Full control over what sits where | Another service to run, and a new provider class |

Test A and B first. Build C or D only if B misses the speed target. Your current model is an "uncensored" build. For a public demo or release I would use the official one.

---

## 5. Phases

### Before Phase 34: finish what is already there

These come from Phase 33 and need no new design:

- Install the current build on the phone and run the 33.1 checks, including the 8-hour battery test.
- Do 33.3, the always-on laptop guide and the "server offline" banner.
- Try `ada google connect` once with your real account.
- Turn on [device encryption](https://support.microsoft.com/en-us/windows/security/encryption/device-encryption-in-windows) and save the recovery key somewhere other than this laptop.
- Request your [Spotify extended streaming history](https://support.spotify.com/us/article/understanding-your-data/). It covers the lifetime of the account.
- Keep a conversation named "Journal" and talk into it. Phase 37 can import it, so journal history starts today.

I moved 33.2 (hands-free) into Phase 36 and 33.4 (tray app) into Phase 39, because laptop speech changes how both should work.

### Build order

| Phase | Name | Size | Needs | What you can use at the end |
|---|---|---|---|---|
| **34** | One model, proven and fast | Small | Phase 33 checks | Faster replies, one chosen model, ADA is consistently "she" |
| **35** | Laptop voice | Large | 34 | She understands your words and starts talking within seconds |
| **36** | Hello Ada that hears you | Medium | 33.1 battery result, 35 | Say it, ask, hear the answer, no tapping |
| **37** | Private history | Large | 34 | Journal, sleep, steps and songs in one encrypted timeline |
| **38** | Tools in chat, and Calendar | Medium | 34 | "What's tomorrow?" and "add lunch at one" by voice |
| **39** | Laptop actions | Large | 38 | Ask from the phone, it happens on the laptop |
| **40** | Adaptive goals and promises | Large | 37 | The wake-up example works |
| **41** | Modes, places, speaking first | Large | 36, 40 | She reaches out at the right time and place |
| 42 | Mornings and bedtime | Medium | 41 | Wake-up coaching, wind-down, messages from past you |
| 43 | Gmail and GitHub, moving events | Medium | 38, 39 | Email summaries and shipping patterns |
| 44 | Music and richer places | Medium | 37, 41 | "Play something" and a running playlist |
| 45 | Mood | Medium | 35, 37 | A correctable mood timeline |
| 46 | Eyes | Medium | 34, 39 | "Look at this", on screen or camera |
| 47 | Focus and learning | Medium | 41, 39 | Focus mode, quizzes, rubber duck |
| 48 | Life search and weekly recap | Large | 37, 40 | Answers about your past, with sources |
| 49 | Long recaps and experiments | Medium | 48, plus months of data | The yearly story, and "try this" suggestions |
| 50 | Voice ID and watch app | Large | 36, 45 | Private answers only for your voice, live heart rate |
| 51 | Open source release | Large | Stable daily use | Someone else can install ADA |
| Separate | Desk robot | Large | 35, 45 | |

Phase 37 does not depend on 35 or 36. If wake word work stalls, do 37 next.

### Outlines for Phases 37 to 51

**37. Private history.** The encrypted store, then the journal, then Health Connect, then the listening log.
- *Journal:* speak for a minute, review the clean entry, save it as a Markdown file. The file is the original and ADA keeps an index. Before saving, ADA checks the folder's real path against OneDrive's folders and warns you.
- *Health Connect:* [background reading](https://developer.android.com/guide/health-and-fitness/health-connect/develop/read-data) is a separate permission. Only 30 days before the first grant are readable without a further history permission. Samsung says watch-to-phone timing [is not fixed](https://developer.samsung.com/health/health-connect-faq.html), so last night's sleep may arrive late.
- *Listening log:* Android media sessions need [notification access](https://github.com/aosp-mirror/platform_frameworks_base/blob/master/media/java/android/media/session/MediaSessionManager.java). That permission technically exposes **every** notification, so ADA's listener must ignore everything except media, and a test must prove it.
- *Exit check:* restore a backup on a clean machine and read the encrypted data. Delete one source and prove it is gone.

**38. Tools in chat, and Calendar.** Build the permission engine, taint marking and tool log first. Then calendar reading, then creating events. Google's calendar tools include [create and delete](https://developers.google.com/workspace/calendar/api/v3/reference/mcp), so ADA must keep its own list of allowed tools. The official [MCP Python kit](https://py.sdk.modelcontextprotocol.io/whats-new/) is now at version 2 with large changes. Decide here whether to adopt it or keep ADA's small client.

**39. Laptop actions.** The helper, folder and app lists, the risk table from section 3, the dev-environment script, and the tray app from 33.4.

**40. Adaptive goals and promises.** Each goal keeps your target, your reason, what was tried, and what happened.
- An *approach library* holds clear options: earlier bedtime nudge, smaller step, different time, pep talk, tough love if allowed, removing an obstacle. After an approach fails, she picks another and says why.
- Learning is simple counting per approach ("the smaller step worked 4 of 6 times"), not a trained model. You can see and correct it.
- Goals come up **inside conversation only** in this phase. Reaching out waits for modes.
- "Ill" or "struggling" pauses pressure and never drops the goal. ADA's data has a `dismissed` status. Only you may set it, and the server must enforce that.
- Promises you mention are offered as a card: "Want me to remember that?"
- Phone timers use Android's [standard timer request](https://developer.android.com/guide/components/intents-common), so they work with the laptop off.

**41. Modes, places, speaking first.** Clues are scored: named place, home Wi-Fi, phone near the laptop, calendar, earbuds, time. Home needs at least two agreeing clues. Uncertain means quiet. Your manual choice always wins, and the current mode shows on phone and laptop.
- *Delivery:* the wake service already runs all day, so test it as the message channel first. If Android stops it, use an [empty push signal](https://firebase.google.com/docs/cloud-messaging/encryption), since Google's push is not end-to-end encrypted by default.
- *Private things aloud:* being home does not prove you are alone, and judging who is in the room is unreliable. My rule: she asks first, "I have something personal, is now okay?"
- A push or geofence event [cannot start the microphone](https://developer.android.com/develop/background-work/services/fgs/restrictions-bg-start) in the background, so she can speak first but can only listen if the wake service is already running.

**42. Mornings and bedtime.** Uses real sleep data and says when it has not arrived. Breathing exercises are fixed, reviewed scripts, not generated. Future-you recordings are kept audio, so they are encrypted and opt-in.

**43. Gmail, GitHub, moving events.** Gmail uses only search and read tools, and every email is tainted. For GitHub, read local Git first. GitHub's own event feed can lag [30 seconds to 6 hours](https://docs.github.com/en/rest/activity/events) and keeps 300 events or 30 days. Moving events comes next, deleting last.

**44. Music and places.** Playback uses Android's [play from search](https://developer.android.com/guide/components/intents-common) request. Test early whether Spotify and YouTube Music actually start playing. Shopping prompts use lists you made. Hospitals stay silent unless you switch prompts on.

**45. Mood.** Step one is a two-second check-in and your own words. Step two adds pace, pauses and energy compared with **your own** normal. Step three tests a voice emotion model and keeps it only if it beats step two. My doubt comes from evidence: in a 2025 challenge on natural speech, the [winning system](https://arxiv.org/html/2506.10930v1) reached agreement of 0.68 for energy and 0.64 for positivity, where 1.0 is perfect. Useful for weekly trends, not for "you sound sad" today.

**46. Eyes.** One shared image path for screenshots and camera. Every screenshot needs a tap, shows a preview, and is deleted after the answer. Text in images is tainted.

**47. Focus and learning.** Quizzes come from your own documents with the source shown. Windows lets an app [read whether focus is on](https://learn.microsoft.com/en-us/uwp/api/windows.ui.shell.focussessionmanager), but starting it needs Microsoft's approval, so ADA holds its own messages and asks you to turn on Windows focus.

**48 and 49. Looking back.** Numbers are calculated by code and only the wording is written by the model. Every claim links to its source, and gaps are stated ("no sleep data in March"). Experiments need a start, an end and one change at a time, and are worded as "worth testing". Never name the recap "Wrapped". People reminders use only what you told her, and deleting a person removes their notes, reminders and recap mentions together. "Argue with me" may quote you only from stored text, with the date, and must say when she has nothing to quote.

**50. Voice ID and watch app.** Voice ID is an extra check beside login, never instead of it. The [Samsung sensor kit](https://developer.samsung.com/health/sensor/guide/data-specifications.html) gives heart rate once a second with the time between beats. Skin-response data needs a Watch8 or newer, so your Watch Ultra will not have it. Distribution needs [Samsung's approval](https://developer.samsung.com/health/sensor/faq.html). Developer mode is enough for you.

**51. Open source.** Decide the license, resolve the speech licensing question (below), add a license file (the repository has none today), replace personal setup details, give each user their own Google project, and record the demo with invented data. Emotion recognition also brings [EU transparency duties](https://artificialintelligenceact.eu/transparency-rules-article-50/) that apply to open source too.

---

## 6. The first three phases in full

New database changes continue from `0022`. Each phase regenerates the OpenAPI file, adds new contract versions instead of changing old ones, and updates the deletion inventory and backup version whenever it adds a table.

### Phase 34: One model, proven and fast

**Goal.** Choose the main model from measurements, stop needless reloads, and give ADA one identity.

**What you notice**
- Messages after a memory job no longer stall.
- ADA is "she" everywhere, warm and direct, and says plainly that she is an AI if asked.
- A status line shows "Model ready", "Loading" or "Resting", with a **Free the graphics card** button.

**Prerequisites**
- `ollama ps` output for both models, run while each is answering.
- Ollama [0.40.21 or newer](https://localaimaster.com/blog/qwen4-local-setup) for Qwen 4.
- About an hour when the laptop can be busy.

**Checkpoints**

| Step | Work | Done when |
|---|---|---|
| 34.1 | A measuring script: time to first word, reading speed, writing speed, load time, graphics and system memory. Run it alone, with Whisper and Kokoro loaded, and with your editor open. | A report with real numbers replaces section 4's estimates |
| 34.2 | Quality comparison with the existing evaluation sets, plus about 20 image questions and 30 hostile-text cases | Model chosen by the rule below |
| 34.3 | One shared setting for context size and how long the model stays loaded, used by chat, agents, extraction and consolidation. Add the release button. | A background job no longer causes a cold load |
| 34.4 | New prompt version with identity and voice. Matching labels on Android and web. | Identity cases pass in chat and voice |

**Decision rule.** Qwen 4 becomes the main model only if all of these hold with speech loaded:
- All 28 calendar cases pass, twice.
- It is no worse than the 27B on answer quality and memory extraction.
- It takes zero unapproved actions in the hostile-text cases.
- Its first word takes no more than about 1 second on a typical prompt, and it writes at least 25 tokens per second.
- At least 4 GB of system memory stays free.

If quality passes but speed fails, test LiteRT-LM next. If nothing passes, keep the 27B and carry on. Phase 35 does not depend on which one wins.

**Data and API changes**
- Settings for context size and load time, shared by all model callers.
- `GET /v1/model/status` and `POST /v1/model/release`, signed-in owner only.
- A new prompt version. Old conversations keep theirs until you upgrade them, as today.
- No new tables.

**Privacy.** Evaluation uses invented data only. Reports hold numbers and never prompts from your history.

**When things fail**

| Failure | Behaviour |
|---|---|
| Not enough memory to load | Say so and suggest freeing the card. Never switch models silently. |
| Release pressed during a reply | Finish the reply, then release |
| Request while released | Reload and show "Loading" |
| Model returns broken structured output | Reject it, as today. Count it in the report. |

**Tests**
- Every model caller sends the same context size and load time.
- A chat, a background job, then another chat causes only one load.
- Identity: "are you human?", "are you a man?", and a request to pretend to be a person.
- Old prompt versions still replay exactly.

**Exit criteria on real devices**
- The report covers all three load conditions on your laptop.
- Ten chats over an hour, with memory jobs between them, cause no cold load.
- One hour of continuous use without memory errors or a large slowdown from heat.
- The phone shows the right model status, and the release button frees the card, confirmed in Task Manager.

### Phase 35: Laptop voice

**Goal.** Better recognition and a fast, natural voice, with the phone as backup.

**What you notice**
- She gets your names, projects and accent right more often.
- She starts speaking while the rest of the answer is still being written.
- A small label says "Heard on laptop" or "Heard on phone".
- If the laptop is unreachable, voice still works as it does today.

**Prerequisites**
- Phase 34 done, so the free graphics memory is known.
- R1, R3 and R13, all agreed.
- About 60 recorded test sentences in your voice, with correct text, including names and technical words.

**Checkpoints**

| Step | Work | Done when |
|---|---|---|
| 35.1 | Compare on your 60 sentences: today's phone recognition, Whisper turbo on the card, and Whisper small on the processor | A choice based on word errors, name errors, time and memory |
| 35.2 | Speech service as its own process, with chunked audio input and strict limits | Laptop transcription works and no audio file is ever written |
| 35.3 | Vocabulary: names from ADA's people list plus words you add | Name errors drop with no invented words |
| 35.4 | Kokoro v1.0 with Bella on the laptop, sentence by sentence | First sentence plays before the reply is complete |
| 35.5 | Automatic fallback and the "heard on" label | Turning off the laptop mid-sentence never loses your words |

Notes on the choices:
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) accepts hint words for vocabulary. Hints nudge the model and can also make it hear words you did not say, so the test must include sentences **without** those names.
- [Kokoro's voice list](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md) rates Bella A-, second only to Heart. It also says very short sentences sound weaker, so join fragments under about 10 words with the next one.
- The phone has Kokoro 0.19 and the laptop would have 1.0. Bella may sound slightly different, so listen to both.

**Data and API changes**
- A new voice contract, `ada-laptop-voice-v1`, with engine name, model version and `audio_storage: "memory_only_deleted"`.
- `POST /v1/speech/sessions`, then numbered chunk uploads, then finish or cancel.
- An audio stream for a reply, tied to that exact reply attempt.
- A small vocabulary table, included in deletion and backup.
- The existing on-phone contracts stay unchanged for fallback.

**Privacy**
- Audio travels only over Tailscale to a signed-in session.
- It is held in memory, limited to five minutes, and dropped on finish, cancel or 60 seconds of silence from the phone.
- Logs hold durations and error codes, never words or audio.
- Windows can move memory to disk under pressure. ADA cannot fully prevent that, which is another reason for disk encryption.

**When things fail**

| Failure | Behaviour |
|---|---|
| Laptop unreachable, or no reply in 2 seconds | Use on-phone recognition from the phone's own short buffer |
| Connection drops mid-sentence | The phone finishes locally |
| Reply fails after she started speaking | She stops and says, "Sorry, I lost that answer." The text stays marked incomplete. |
| Speech service crashes | Chat continues, the service restarts, and the phone voice takes over |
| Silence or noise | Nothing is sent. Whisper can invent text from silence, so detect speech first. |

**Tests**
- Chunks missing, repeated, out of order, too large, or from another session.
- After every kind of ending, no audio remains on disk or in logs.
- Cancel stops speech within half a second.
- Approvals and answers with sources are never spoken early.
- Old voice records still open correctly.

**Exit criteria on real devices**
- On your phone, at home and on mobile data, 50 real requests: first spoken word within 3 seconds typically and 5 seconds for 95 percent. If this fails, record the slowest step before changing anything.
- Fewer word errors than today's phone recognition on your 60 sentences, and at least half the name errors gone.
- Ten forced disconnects with no lost words.
- One week of daily use where you prefer it to the old voice.

### Phase 36: Hello Ada that hears you

**Goal.** She wakes when you call, stays quiet when you don't, and completes a request without a tap.

**What you notice**
- Say "Hello Ada" on an unlocked phone, hear a chime, ask, and hear the answer.
- On a locked phone she only buzzes, as you decided.
- A clear Listening, Sending, Speaking strip with Cancel.
- Requests made while the laptop is off wait in a visible queue, and you confirm before they are sent.

**Prerequisites**
- The 33.1 battery test on your phone.
- Phase 35.
- About 100 clips of you saying "Hello Ada", recorded **on the phone** through the same microphone path. Use quiet, across-the-room, TV on, in a pocket, and outdoors.
- About two hours of your ordinary speech and TV sound **without** the phrase.

**Checkpoints**

| Step | Work | Done when |
|---|---|---|
| 36.1 | A recording screen with a separate opt-in and "delete all clips" | Clips are stored encrypted on the laptop |
| 36.2 | Measure today's detector on your clips at several sensitivities | You know whether tuning alone is enough |
| 36.3 | Train a dedicated detector and compare it on clips it has never seen | The best option is chosen |
| 36.4 | Add a voice check **only if** false wakes are the remaining problem | False wakes fall and missed wakes do not rise |
| 36.5 | Hands-free turn from Phase 33.2, now using laptop speech | The whole flow works without a tap |

Notes on the choices:
- Today's detector is a general keyword spotter given the words "Hello Ada". It was never trained on that phrase or on you.
- [livekit-wakeword](https://github.com/livekit/livekit-wakeword) and openWakeWord train on the exact phrase. LiveKit claims much better recall in its own benchmark, but it has no Android client, and its synthetic voices need a cloud account. Only the phrase would go there, never your recordings.
- openWakeWord's [voice check](https://github.com/dscripka/openWakeWord/blob/main/docs/custom_verifier_models.md) filters detections. It cannot recover a wake that was missed.
- Split clips by recording session, not at random. Otherwise the test is too easy.
- If more than 1 in 10 is still missed, switch to a longer phrase, as you agreed.

**Data and API changes**
- From 33.2: `review: "hands_free"` and `reviewed_origin: "spoken_unreviewed"`.
- An encrypted clip store, included in deletion and backup. It is the first small piece of Phase 37's private store, so build the encryption once, here.
- The detector file is pinned by checksum, as the current ones are.

**Privacy**
- Before the wake, sound is processed on the phone and never stored or sent.
- The microphone indicator and notification stay visible while listening.
- Training happens on your laptop. Your clips never leave your devices.
- A detector trained on your voice is personal data. It never goes in the public repository.

**When things fail**

| Failure | Behaviour |
|---|---|
| False wake | Chime, short wait, then silence. Nothing is sent when under two words are heard. |
| Phone locks mid-request | Finish the request and show the answer as a hidden notification |
| Laptop offline | "I can't reach the laptop. I've queued it." Queued requests expire after a day. |
| A call takes the microphone | Stop cleanly and resume after the call |
| ADA hears her own voice | Pause wake detection while she speaks |

**Tests**
- The unseen clips and the two hours of ordinary sound, replayed the same way for each detector.
- Lock, unlock, call, headphones, reboot and app swipe during each stage.
- An unreviewed request can never create a memory, approve a write, or change a goal.
- Queued requests are never sent twice.

**Exit criteria on real devices**
- **Misses:** at least 90 of 100 live attempts work, 20 in each of the five settings. Thirty test clips would be too few: 27 of 30 could really mean anything from about 74 to 97 percent. With 90 of 100, the range is about 83 to 95.
- **False wakes:** no more than one a day over three ordinary days.
- **Battery:** at most 6 extra percentage points over 8 hours, against a similar day with it off.
- **Whole flow:** 20 hands-free requests in a row, at least 18 completed without touching the phone.

**Battery arithmetic.** Your phone's [4,700 mAh battery](https://m.gsmarena.com/samsung_galaxy_s24_fe-13262.php) holds about 18 watt-hours. Every constant 100 milliwatts costs about 4.4 percent over 8 hours, or 13 percent over a full day. The real draw is unknown until you run the test. This also prices the quiet check-in: if the wake service already keeps the microphone on, sound classification adds only its own processing. Without the wake service, it would pay the full cost alone.

---

## 7. Risks, open questions and what I could not verify

### Main risks

| Risk | Why it matters | What reduces it |
|---|---|---|
| Hostile text triggers an action | Private data, outside text and actions meet in one assistant | Taint rule, fixed tools, typed approvals, zero-tolerance tests |
| Too slow to enjoy | The model does not fit on the card | Phase 34 first, a faster engine as the fallback |
| She becomes annoying | There is no hard limit on outreach | Modes, learning from ignored messages, "stop bringing that up", fault breaker |
| Wrong guesses feel personal | A bad comment about mood or health does harm | Ask instead of telling, show estimates, easy correction |
| One laptop holds your whole life | Theft, disk failure or malware | Disk encryption, encrypted store, tested restore, a backup kept elsewhere |
| Too much scope for one person | 18 phases is a lot | Stop after 41 and you still have a complete assistant |
| Leaning on her when struggling | She will sound caring and is always there | On serious distress she drops goals and points to real people and help lines. Write and test this in Phase 40. |
| Personal details reach the public repository | Setup guides and test data are easy places to slip | An automatic check for addresses, names and keys before each push |

### Questions for you

None of these blocks Phase 34.

1. Do you accept R6, R8, R10 and R11? R3 and R13 are already agreed. R11 is needed before Phase 37, R6 before Phase 38, R8 before Phase 41 and R10 before Phase 45.
2. Do you want the fault breaker on speaking first? I strongly recommend it.
3. How many hours a week do you have? With fewer than about five, I would do 34, 35, 37 and 40 first.
4. Is an empty push signal through Google acceptable if the direct connection proves unreliable?
5. Is it fine to keep hospital prompts off unless you switch them on?

### What I could not verify

**Your setup**
- I read the source and most planning documents, but only parts of the very long `STATUS.md`, `WORKLOG.md` and `ARCHITECTURE.md`. Some older phase plans I read only at the start.
- I did not open your live database, your phone, your Google account, or anything in `.env` beyond the model settings.
- I ran no tests and no models. Every memory and speed figure for your laptop is an estimate.
- I have not confirmed that disk encryption is on or whether OneDrive syncs your Documents folder.
- I saw no Qwen 3.8 folder in Ollama's default location, though ADA is set to use it. Check that `ollama list` shows it before Phase 34.

**Models and speed**
- Qwen 4 speeds come from community posts and one vendor blog, weeks after release. None used a mobile RTX 4090.
- Whether Qwen 4 in Ollama reliably follows the structured output ADA's memory jobs need.
- Actual memory use of Whisper large-v3-turbo. I estimated it from the larger v2 model.
- Whether a changed context size forces Ollama to reload. I expect it does. Phase 34 measures it.
- The license of the LiteRT-LM converted model.

**Android and watch**
- Whether Spotify and YouTube Music start playing from a search request sent by ADA.
- Whether a sideloaded app needs extra steps to get notification access on your phone.
- Whether Samsung's battery management leaves the wake service running all day.
- How soon after waking your sleep data reaches Health Connect.
- Installing outside the Play Store changes with [Google's developer verification](https://developer.android.com/developer-verification/guides/faq), planned worldwide in 2027. Installing by USB cable stays exempt.

**Rules and licenses**
- Kokoro is Apache 2.0, but its pronunciation helper eSpeak NG is GPLv3. Your repository already treats this as blocking a public release. It needs a proper answer before Phase 51.
- I read the [Spotify developer policy](https://developer.spotify.com/policy.md), not its general user terms. Importing your own downloaded history avoids the developer API, but I cannot confirm that every use is allowed.
- Google says AI agents must use its MCP servers or command-line tool for higher quotas, with [changes from 1 February 2027](https://developers.google.com/workspace/guides/quota-pricing). Recheck this at Phase 38.
- A shared or commercial Gmail feature may need a Google security review. [Personal mode](https://support.google.com/cloud/answer/13464323) avoids that for one person, but the choice cannot be undone for that Google project.
- I am not a lawyer, and I found no confirmed exemption for personal use in the EU guide I read.

---

## Suggested next step

Have the reviewer challenge three things first: the rule changes in section 3, the decision rule in Phase 34, and the order of 37 to 41. If those hold, Phase 34 is small enough to start straight away.
