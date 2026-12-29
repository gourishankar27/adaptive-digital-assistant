# Phase 44 — Named places, automatic modes, focus and music

**Planned · Features 12, 16, 17, 32, 34, 35 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and dependencies

The owner labels places and can always see the effective mode and reason on both clients. An arrival can make the right reminder more relevant. It can never create a purchase, read a mailbox, start playback or diagnose a situation. Require Phase 41 and its common outreach policy. Phase 39 history is optional. Support a useful manual-only configuration.

## A. Infer cautiously on the phone

Use a separate reversible location grant, local place editor and history toggle. Store encrypted labels and boundaries on the phone. Prefer sending only the derived mode or an approved coarse label to the laptop. No server-side geocoder, continuous GPS log or disclosure to a model provider. Delete local boundaries, derived transitions, cached suggestions and queued updates together. Recheck mobile provider settings. [Android location accuracy](https://support.google.com/android/answer/15157297) can involve external processing. If the required device-only boundary cannot be verified, keep location disabled and offer manual places and non-location signals.

| Technique | Power and privacy | Use |
|---|---|---|
| [Named geofences](https://developer.android.com/develop/sensors-and-location/location/geofencing) | Coarse entry, dwell and exit events usually need less activity. Background delivery can be late or missed. Nearby places can overlap. | Preferred if device processing and permissions are acceptable. Test a radius around 100–150 m, adjust for the site and re-register after reboot. |
| [Frequent location updates](https://developer.android.com/develop/sensors-and-location/location/request-updates) | Repeated fixes cost energy and can reveal a detailed route. | Exclude continuous tracking. A deliberately started activity can use a short, local speed estimate if explicitly enabled. |
| Manual place or non-GPS signals | Lowest sensor burden and works with no background location grant. | Always available. Stale or absent evidence lowers confidence. |

Auto combines independent signal families such as named-place dwell, trusted network presence, paired-device proximity, a permitted active meeting flag and current audio route. Do not double-count correlated evidence. Require at least two agreeing signals to suggest a confident mode and a sustained change before switching. A missing Wi-Fi signal is neutral. Contradictions, stale clues or a meeting reduce permission to speak immediately. Earbuds alone never establish privacy. Show reasons without keeping a location trail. Manual Home, Work or Public stays selected through reboot until Auto is chosen again.

## B. Offer help matched to context

- At a named shop offer a quiet item from an already approved list. Deduplicate on arrival, suppress completed items, expire the prompt on exit and never assume something was bought.
- A lab or office stays work-only and silent. In a study place offer focus mode once. For travel, surface an explicitly stored local checklist or a user-requested temporary lookup. Never automatically scan email for a ticket.
- At a sensitive location stay quiet by default. A visit says nothing about the owner's health. Only a specifically configured neutral reminder is appropriate.
- A gym or active exercise session can suggest a suitable playlist. Use an owner-started workout or multiple recent signals. Heart rate alone cannot establish running, stress or safe attention.

## C. Focus and music

Start with a manual focus toggle, end time, visible queue and release summary. For automatic suggestions, use opt-in coarse foreground application category and sustained session duration, never keystrokes, screenshot scraping, source text or window titles. Windows can identify a [foreground window](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getforegroundwindow). Keep classification local. Hold ADA messages and skip expired suggestions. Only explicit owner-selected urgent classes may bypass a hold, still subject to private delivery. System-wide silence requires a separate grant, preview, reversibility and platform verification such as [Android automatic rules](https://developer.android.com/reference/android/app/AutomaticZenRule). Do not promise cross-app suppression.

For music, begin with an explicit mood or activity request, allowed history and user favorites. Offer one permitted track with a concise reason, a different choice and a correction. Test [Android play from search](https://developer.android.com/guide/components/intents-common) with each permitted installed player. Restrict the request to a chosen player and song query. Never send mood, location or private context. A successful handoff does not prove playback. If unsupported or provider rules are unresolved, show the title or open the chosen player by request. No Spotify API, playlist mutation or automated player workaround. Apply Phase 39's provider review separately to playback and analysis.

## D. Optional study for the cut quiet check-in

Do not ship continuous silence monitoring. Reopen only after explicit enrollment in a separate experiment with its own visible indicator, foreground microphone permission and Stop control. Compare no mic, wake only and wake plus intermittent on-device sound-class detection in repeated matched eight-hour runs. Measure extra percentage points per hour, charge, CPU time, heat, wake quality and interruptions using [BatteryManager](https://developer.android.com/reference/android/os/BatteryManager) and [power profiling](https://developer.android.com/topic/performance/power/setup-battery-historian). An example ceiling is 0.5 additional percentage point per hour above wake alone, equivalent to four points over eight hours. Actual cost is unknown.

Classify only coarse sound types in transient frames using a measured small classifier such as [YAMNet](https://www.tensorflow.org/hub/tutorials/yamnet). No recording, speech recognition, speaker identification, raw files or saved ambient embeddings. Use a local baseline of usual conversational gaps by time and context. Exclude TV, visitors, calls, focus, sleep, ordinary silence and uncertain conditions. Never infer danger or notify others. If reapproved later, a rare neutral check-in follows the same home policy, accepts a short reassurance and immediately backs off.

## Tests and exit

On a physical phone log only test counts for real boundary crossings and matched power trials. Test Wi-Fi left off, a nearby second place, drift, an active meeting at home, an unlocked public phone, permission removal, reboot and manual override synchronization. Compare false automatic changes with manual labels before enabling Auto. Require zero spontaneous speech outside verified private settings, no leaked location, a working focus release and truthful music outcomes. Each unavailable sensor or player falls back independently.

## Phase 44 implementation contract

Extend ada-outreach-v1. Use the authenticated /v1/scopes/{scope_id}/outreach surface. An absent deployment capability or expired evidence can only reduce delivery. Honor the owner session, epoch and mode revision on each call. Keep 0024 and existing mode_control, mode_receipt and outreach_item kinds. No route may accept coordinates, labels, network identifiers, playlist names or messages from the place editor. Keep cross-device reasons generic. Apply 401 invalid_token, 404 scope_not_found, 409 outreach_disabled, outreach_conflict or outreach_changed, 410 history_erased, 422 validation or outreach_invalid and 503 history_unavailable. Keep account-bound device records under Android encryption. No ambient audio or other background study.

### A · local place choice and temporary Auto

Extend the encrypted session snapshot to v23 only when a place book exists. Up to 20 owner-defined labels, category, optional boundary and radius, opt-in and optional short reviewed transition history. Manual entry and exit work without a location permission. Keep actual location acquisition off. Provider processing is unverified, so test invented fixes with an accuracy margin, overlap and dwell. No continuous updates or uploaded position. Never issue a Home vote from test coordinates. Delete a boundary and remove related state together. Granting manual places does not grant real GPS or automatic history. Keep automatic collection disabled.

Advertise outreach_context only with ADA_OUTREACH_ENABLED and ADA_OUTREACH_CONTEXT. POST /context carries operation_id, expected_epoch, expected_revision, observed_at, mode (home, work, public or clear), evidence_count, sustained_ms and interrupted. A signed-in phone sends only the derived decision while foreground. Session-only owner signals expire within 30 seconds, clear on revision changes and are never backed up. Require two independent signal families for at least 60 seconds, no unsafe context and no conflicting session. Network absence is neutral. Prevent replay from refreshing the lease. Manual mode stays authoritative. Never infer privacy. Require the existing private declaration, safe audio route and lease independently. Check stale availability, revocation and session races in test_context.py, PlaceTest and encrypted store fixtures.

### B · arrival assistance

Phase 41 topic place with a fresh random arrival_id, no location identity. Keep the actual prompt inside the Android place book. Apply the outreach switch, local presence, active arrival, deduplication, expiry, holds and quiet-hour checks before presentation. No external read, playback or purchase. A sensitive site has no prompt unless the owner configured neutral help. Ship inside the private inbox only. Test PlaceTest and test_context.py. Expand exact fields before B if another input is needed.

### C · time-bounded focus and local suggestions

POST /focus accepts operation_id, expected_epoch, expected_revision and minutes 0–180. Return Panel with focus_until. Store only the owner-scoped expiry in mode_control. Recheck on claim and final delivery, new sessions and restart. Zero ends early. Show the waiting queue and current unexpired count on release. No urgent bypass by default. Desktop optional coarse app classification uses only local executable category and elapsed time. No keystrokes or titles, system silence or Android policy access. Keep the owner in control. Test test_focus.py including expiry and mid-claim activation.

Use the Phase 39 local test player only. Suggestions take a direct mood or activity, an optional favorite and eligible local observations. Return one allowed fixture, explanation, alternate and rejection. Play-from-search carries the exact known title to the in-app player only. Distinguish rejected, requested and observed playback. No third-party network, media scan, commercial provider history, account or playlist changes. Validate MusicChoiceTest and local playback checks.

### D · excluded

The run instructions exclude the study. No implementation or permission. Verify manifest and source boundary and record the exclusion.

### B · inbox-only refinement

Keep arrival_id as a fresh phone-only UUID. An arrival remains a local foreground state, never a server history event. Extend the existing Panel response with place_inbox, a server-computed eligibility bit for the current actor only. Use a current context lease, owner outreach grant, topic place holds, quiet hours, interruption and pause state. Return false for Work and blocked situations. Use the authenticated Android mode panel as the private inbox. No new route, notice, speech, polling queue, database row or durable arrival tracking. Keep a reviewed list of up to eight short items per shop or travel label. A prompt is visible only during that active arrival until dismissal, completion or exit. A sensitive place can opt in only to a fixed neutral message. Work remains silent. Gym offers require an explicitly started workout. No automatic updates or player launch. Test stale context, holds, topic suppression, replacement, completion and exit.

Focus is independently advertised by outreach_focus when ADA_OUTREACH_FOCUS and outreach are enabled. The optional allow_due boolean permits only a generic notice for scheduled reminders, subject to every existing notification and privacy gate. Never bypass focus with speech. Panel adds focus_until (epoch ms, 0 inactive) and focus_due. An explicit change increments the owner mode revision and invalidates old delivery leases. Keep an active hold through ordinary mode edits and through loss of the feature flag until expiry. The release summary uses the existing bounded inbox. Local Windows category sampling needs a separate explicit toggle and ends on lock. Play-from-search is restricted to an internal in-app fixture handoff and two synthetic titles.

The Panel field focus_suggestion is true only for an eligible work-category offer while outreach is active outside quiet hours. Desktop category sampling is separately opt-in, visible-session only, every five seconds, with a new ten-minute continuity requirement after a gap. It cannot activate focus.

### Implementation boundary · D

Excluded by CODEX-RUN.md. No study enrollment, silence trigger, sound model, background sampling, added microphone permission or notification path. There is no phone test to activate this feature. The earlier study description is historical planning only.
