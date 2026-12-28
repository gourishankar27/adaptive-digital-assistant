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
