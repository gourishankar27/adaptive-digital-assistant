# Optional wrist cues and reminder controls

[New additions](README.md) · [Phase 41](../phase-41-modes-and-outreach.md) · [Phase 45](../phase-45-speaker-mood-and-watch.md)

Offer a discreet vibration and a small set of reminder controls on the watch without opening personal content or granting the watch approval authority.

## Watch behavior

Add a separate switch for wrist cues. Respect the selected mode, focus and system interruption preferences. Choose a single notification route for each reminder. Verify [Wear OS notification bridging](https://developer.android.com/training/wearables/notifications/bridger) and [haptic support](https://developer.android.com/develop/ui/views/haptics/haptics-apis) before offering the control. Suppress duplicate phone-to-watch alerts when a native watch cue has already been claimed.

For eligible reminders show only a neutral symbol and **Dismiss cue** or **Open on phone**. The phone receives an opaque reminder ID, current delivery generation and short-lived operation ID. Resolve the content only on the authenticated phone. Dismissing the cue stops this presentation only. It cannot mark a task done, change a schedule or approve a write. No health permission is necessary for these controls.

## Acceptance

Test paired, disconnected and reconnected states, a locked phone, a watch removed from the wrist, system quiet mode, disabled haptics and duplicate taps. An expired action has no effect. The owner should feel at most one cue for a single reminder, see no private detail and find the correct item after unlocking the phone.

**Original scope** — [Roadmap line 381](../ADA-Roadmap.md#L381) · [Roadmap line 382](../ADA-Roadmap.md#L382)
