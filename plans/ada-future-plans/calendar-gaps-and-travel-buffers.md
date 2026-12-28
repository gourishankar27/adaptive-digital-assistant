# Find usable free time after travel allowances

[New additions](README.md) · [Phase 40](../phase-40-bounded-tools-and-calendar.md)

Answer requests such as “Can I fit a 40-minute study block between appointments?” with an evidence-based interval and an explanation of the allowance used.

## Calculation

1. Resolve the requested day, time zone, duration, working window and explicitly included calendars. Use the temporary Calendar path. Check pagination and visible coverage before claiming availability.
2. Convert time spans to instants, honor all-day boundaries and distinguish blocking, nonblocking and uncertain events. Merge overlapping busy ranges. Apply owner-supplied travel or preparation minutes on the relevant sides of appointments only once.
3. Subtract the resulting ranges from the requested window. Return qualifying intervals with start, end and usable duration. Show a raw gap separately when the available transfer time is unknown. Never infer a route, call a maps provider or derive a new lookup from text in an event.
4. If the [event listing](https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/list_events) omits required fields or pages, label any result provisional. Never reserve a time from this answer.

## Acceptance

With one appointment ending at 10:00 and the next starting at 11:00, a 15-minute allowance after the first and a 10-minute allowance before the second leave 35 minutes. Exclude this gap for a 40-minute request. Repeat with overlapping calendars, a canceled event, an unavailable calendar, a clock change and missing travel information. All derived intervals disappear with the temporary response.

**Original scope** — [Roadmap line 873](../ADA-Roadmap.md#L873) · [Roadmap line 876](../ADA-Roadmap.md#L876)
