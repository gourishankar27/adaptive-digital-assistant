# Sleep-stage detail and completed exercise sessions

[New additions](README.md) · [Phase 39](../phase-39-health-listening-and-bedtime.md)

Add two optional history views for the parts of a sleep or exercise session that the first Health Connect import does not display.

## Sleep-stage timeline

Under an authorized sleep session, offer a stage strip and an accessible duration table when the device supplies stages. Use the parent record ID and version plus interval boundaries. Preserve unknown spans. Flag overlaps, negative intervals and stages outside the parent instead of filling the gaps. A later correction replaces that session’s stage projection. Keep the ordinary sleep summary usable when there are no stages.

## Exercise history

Request separate exercise access only when selected. Show a completed session’s activity type, start, end, source and duration. Exclude routes, exact places, notes and unrelated sensor fields. Keep overlapping sessions distinguishable until resolved. A delayed import cannot trigger a live exercise prompt.

## Verification and exit

Use the Android [sleep session](https://developer.android.com/reference/kotlin/androidx/health/connect/client/records/SleepSessionRecord) and [exercise session](https://developer.android.com/reference/kotlin/androidx/health/connect/client/records/ExerciseSessionRecord) definitions. Verify availability on the paired device before showing either control. Test a night across a clock change, a stage-free night, an edited session, duplicate workout sources and exercise permission revoked while sleep remains enabled. Delete a session and verify its detail is absent after restore. A wearable that omits a field leaves it explicitly unavailable.

**Original scope** — [Roadmap line 1173](../ADA-Roadmap.md#L1173) · [Roadmap line 1174](../ADA-Roadmap.md#L1174)
