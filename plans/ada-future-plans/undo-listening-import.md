# Exclude private sessions and undo one listening import

[New additions](README.md) · [Phase 39](../phase-39-health-listening-and-bedtime.md)

Give each approved history import its own identity so the owner can reverse it without erasing other sources or overlapping listening records.

## Import boundaries

Before staging records, omit sessions explicitly marked private. If the format cannot distinguish private listening, show the uncertainty and require an explicit selection before including those rows. Display only aggregate included, private, ambiguous and duplicate counts. Do not store a detailed list of excluded plays.

Assign each committed import a random batch ID and an opaque fingerprint. Keep a separate origin link for every accepted play, including matches already present from a phone session or another import. Protect these links alongside listening history. Never store the input archive just to support undo. For [downloaded listening data](https://support.spotify.com/us/article/understanding-your-data/), validate the actual schema and permitted use first.

## Undo flow

**Remove this import** previews the chosen batch, plays that will disappear, plays supported elsewhere and affected summaries. After confirmation retire only that batch’s origin links. Delete exclusively supported records, invalidate affected derived counts and carry the batch deletion into restore. Leave the owner’s source file untouched.

## Exit test

Use two supported synthetic imports containing a private play, an unmarked row, a shared play, a unique play and a play already observed by the phone. Remove the first import twice, restore a prior archive and resync. The unique play stays gone, the shared play counts once, the phone observation survives and no excluded private title appears in staging or diagnostics.

**Original scope** — [Roadmap line 1342](../ADA-Roadmap.md#L1342) · [Roadmap line 1345](../ADA-Roadmap.md#L1345) · [Roadmap line 1465](../ADA-Roadmap.md#L1465)
