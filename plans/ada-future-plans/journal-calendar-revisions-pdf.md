# Journal calendar, revision history and PDF export

[New additions](README.md) · [Phase 36](../phase-36-journal-and-private-history.md)

Extend the journal with three independent controls after ordinary entry creation, editing and Markdown export work.

## Calendar view

Add a month grid with entry counts by the entry’s chosen local date. Selecting a date opens that day’s entries in stable order. Supply an equivalent accessible list. Query only the requested month and its authorized dates and counts. Never send entire entries to draw calendar markers. Treat a cleared date as empty only after synchronization succeeds.

**Check** — Save two entries on one day, backdate one across a month boundary and change the display time zone. The original journal dates remain stable. A deleted entry disappears from both views, including after reconnect.

## Owner-visible revision retention

Offer **History** on an entry with revision dates and the selected retention rule. Allow keeping only the latest revision or retaining prior revisions for a chosen period. Keep earlier retained text encrypted. Compare two revisions on demand. Restoring old wording creates a newly reviewed revision and preserves the current file until confirmed. Preview any purge that a shorter retention rule would cause.

**Check** — Edit the readable file externally while an old revision is being reviewed. Surface the conflict and never overwrite the external changes. Delete an earlier version, restore an old backup and verify that version cannot return.

## PDF export

Add a local PDF option to the existing export preview. Bind the approved entry IDs and revisions, date order, page layout and destination to one operation. Preview page count and exact output filename. Render text and approved local assets only. Disable remote references, scripts, attachments, hidden revisions and personal author metadata. Warn that the PDF is a separate readable copy.

**Check** — Export a long multi-day selection containing Unicode, an external image reference and a deleted revision. Inspect pagination, selected text and metadata offline. Change a revision between preview and export to force a new preview. Cancel, disk-full and rendering failures must leave the old destination intact and no partial PDF. An unavailable renderer leaves Markdown export available.

**Original scope** — [Roadmap line 2069](../ADA-Roadmap.md#L2069) · [Roadmap line 2167](../ADA-Roadmap.md#L2167) · [Roadmap line 2175](../ADA-Roadmap.md#L2175)
