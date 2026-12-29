# Phase 39 — Sleep, listening history and a bedtime conversation

**Planned · Features 14, 16, 20 · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Experience and prerequisites

At bedtime the owner can start a brief exchange. ADA can use reported progress and any permitted observations, point out missing data and offer a short wind-down. A history view shows sleep sessions and observed music intervals with their source and coverage.

Phase 36 supplies encrypted storage, repeat-safe intake, backup and deletion. Phase 35 supplies optional goal context. The three workstreams below can ship independently. No always-on microphone, live watch app, proactive notification or automatic mood estimate is needed.

## A. Sleep first, then activity

Use [Health Connect record types](https://developer.android.com/health-and-fitness/health-connect/data-types), [read permissions](https://developer.android.com/health-and-fitness/health-connect/read-data) and the [change-token protocol](https://developer.android.com/health-and-fitness/health-connect/sync-data). Start with a foreground sync of sleep sessions from the approved source. Offer step totals and heart rate separately. Verify actual [Samsung Health sharing](https://developer.samsung.com/health/blog/en/accessing-samsung-health-data-through-health-connect) and its [sync limitations](https://developer.samsung.com/health/health-connect-faq.html) before assuming coverage. Background or extended history access needs separate platform permission and a visible reason.

- Scope an import to an allowed data type, source, time range and consent revision. Read pages on the phone. Send stable source IDs, versions, UTC times, original offsets, quality, effective dates and minimal fields. Acknowledge only after server commit. Keep separate cursors by type. Reconcile updates, deletes, overlaps, naps, source switches, token expiry, denied access and clock changes. Deduplicate a phone and watch's overlapping activity.
- Show last successful sync, stale intervals and missing nights. Compute sleep end, duration and available-day counts deterministically. Treat waking, getting out of bed and alarm response as separate reports. Invite an optional correction. Measure wake-to-availability delay over a week. Never label a missing night as a failed goal.
- Opt-out stops collection immediately. Deletion invalidates derived coaching and trend records. Require an approved backfill to repopulate an erased period. Keep health data out of public metrics and unlocked notifications.

## B. Start a permitted listening history

No Spotify developer API or SDK. The [published Spotify developer policy](https://developer.spotify.com/policy) states an effective date of 7 January 2027 and restricts assistants, voice control and listening analysis. Also check [Spotify user guidelines](https://www.spotify.com/us/legal/user-guidelines/) and [YouTube terms](https://www.youtube.com/static?template=terms). Access through Android or an export does not establish permission to analyze a particular provider's content. Review recording, recommendation and playback separately before enabling each provider or distributing the adapter. Use a permitted local player and invented fixtures until that review is clear.

| Option | What it can supply | First test and decision |
|---|---|---|
| Owner-supplied [extended Spotify history](https://support.spotify.com/us/article/understanding-your-data/) | Past listening across devices where present. | Offline preview, mapping and deduplication using a synthetic archive first. Accept only permitted fields such as end time, played duration, title and artist. Discard IP, location, device, account and unrelated data before staging. Never assume complete playback. |
| Android [media sessions](https://developer.android.com/reference/android/media/session/MediaSessionManager) | Metadata and [playback state](https://developer.android.com/reference/android/media/session/PlaybackState) exposed by compatible players. | Test local playback, Bluetooth, casting, pause, seek, track change, ads, process death and permission revocation. Identify phone-observed activity separately from imported history. |
| [Notification listener access](https://developer.android.com/reference/android/service/notification/NotificationListenerService) | May grant broad notification visibility to discover sessions. | Separate explicit permission. Filter package and media status locally before reading metadata. Never parse messages, fall back to notification prose or log unrelated extras. If filtering cannot be proved, disable this collector. |

Use elapsed monotonic time while a verified player is playing, stop on pause, close stale intervals and record confidence. A track's full duration is no substitute for observed time. Reconcile overlap with exports using source, title or ID, time range and amount played. Keep uncertain pairs visible and avoid double counting. Provide a source timeline with edit, disable, delete and last-observed indicators.

## C. Owner-started bedtime

A clear bedtime request opens a short reflection using today's owner reports and selected goals. Give one grounded observation, offer a brief optional breathing or relaxation prompt only if wanted and end the conversation. Use reviewed, non-clinical language. Do not infer distress or prescribe treatment. If data is sparse, keep it simple. Respect quiet mode, Stop, listening style and screen-only private disclosure. Nothing is journaled or scheduled automatically. An offered journal entry uses the Phase 36 preview.

## Verification and exit

Exercise synthetic permissions, late edits, deleted sessions, duplicate pages, changed time zones, missing metadata, unrelated notification traps and backup restore. On a real phone compare a week's sleep availability to the source app and reconstruct a timed music session with pauses and a second player. Document coverage and error rather than claiming exact listening time. Test bedtime with all adapters off, with only a self-report and with stale data. A supported source can ship independently. Unsupported players remain disabled with an honest explanation.

## Implementation contracts

Use the existing history_keys, history_records and history_erasures at 0024. Encrypted kinds are source_grant, sensor_record, sensor_cursor and sensor_receipt. A stable record anchor is scoped to the owner, scope, source, origin and opaque input ID. Tombstoned IDs require an explicit new reviewed generation. Derived displays are recomputed at read time. No new queue, background job or migration. All adapters start disabled. The automatic switch requires both server enablement and a separately confirmed choice for that source. No source may authorize another.

### A · health

Advertise observation_protocol ada-observations-v1 and automatic_observations false by default. Under /v1/scopes/{scope_id}/observations/{source} implement GET and PUT /access for sleep, steps and heart separately. PUT uses operation_id, expected_epoch, expected_sequence, expected_revision, enabled, origin (selected package), automatic and review confirm. Return the shared access fields plus origin, automatic, cursor_revision, next_cursor and last_sync. No tokens in URLs or logs. POST /sync takes the same three expectations and operation_id plus origin, start, end, cursor_revision, next_cursor, items, reviewed_ids, mode reviewed or automatic and backfill. Each item has opaque external_id, source_version, start, end, offset, end_offset in minutes, quality, value (steps or mean beats per minute), optional sample_count or deleted. Store no names or notes. Return scope_id, operation_id, accepted, unchanged, deleted, sequence and cursor_revision only after commit. One cursor per type, reset on source change. Android 14+ framework only. Read foreground pages, use change tokens, restart a bounded full read explicitly after token loss. No background or extended lookback permission.

POST /timeline takes start, end, offset and manage. Return items with record_id, revision, source, origin, item, correction, automatic and received_at, plus coverage, overlaps, missing_days, sleep_ms, steps, played_ms, next_offset and stale. POST /review takes operation_id, the same three expectations, record_id, record_revision, action delete or correct, optional correction and review confirm. Show and confirm the target first. A correction labels owner-reported wake, out-of-bed or alarm time separately. No inferred goal failure. Use 401 for revoked or missing login, 404 for foreign scope/record, 409 for disabled, stale source, duplicate payload conflict or cursor race, 410 for wrong epoch or erased data, 413 for an oversized window, 422 for invalid fields and 503 for storage failure. Test in test_observations.py, ObservationsTest and the Android controller suite. Cover nonowners, replay, failed commit, origin, correction, overlap, deleted imports, late versions, unavailable days and grant revocation.

### B · permitted local listening

Extend the same routes with listening. Add optional title, artist, track_id and played_ms, with input_kind session or archive and timeline counters matched and uncertain. Limit origin to dev.ada.localplayer. Archive preview uses ada-local-fixture-v1 and always requires per-item review. Accept only the validation local player and a synthetic local archive. Never inspect other providers. Reconcile overlapping intervals using time and track identity. Provide correction of displayed metadata and deletion. The in-app session token permits direct observation without broad notification access. Exercise test_listening.py and LocalListeningTest with synthetic metadata and elapsed-time events, lifecycle loss and unrelated sessions.

### C · bedtime

Add POST /v1/scopes/{scope_id}/bedtime. Input expected_epoch, day, timezone, report, goal_id, use_sleep, wind_down and style. Output scope_id, day, line, observation, missing, wind_down and closing. Report is an optional bounded owner statement. Style listen, reflect or quiet. Only the current day in the named IANA zone is valid. Missing is a list of unavailable requested signals. No writes. Capability bedtime_protocol ada-bedtime-v1. Use the same access codes plus 422 for an invalid day or style. Exercise test_bedtime.py and BedtimeTest. An optional, separately tapped journal draft must use the existing Phase 36 preview and exact file confirmation. Never start from sensors or create a schedule.
