# Desk display, physical interaction and a second axis

[New additions](README.md) · [Phase 50](../phase-50-desk-robot.md)

Extend the existing one-axis demonstrator in two separately reviewable steps. Keep this work in the final hardware project.

## Display and physical input

Prototype a small display or animated eyes for idle, listening, thinking and paused states. Provide a separate visible activity light that reflects actual microphone activity and never relies on a model-generated expression. Give the owner a physical interaction control for a deliberate request or cancellation. Keep hardware mute and the emergency stop independent.

In simulation, test a tap while muted, an interrupted response, a lost connection and a stale listening state. A disconnected or muted device must not imply successful listening. A physical request cannot bypass the current session, privacy or permission policy.

## Second axis and nod

Only after the existing single-axis safety review, model independent horizontal orientation and vertical tilt in the simulator. Add a deliberately limited nod as an optional conversational cue. Let the local controller reject combined movements that violate the reviewed mechanical envelope even if each axis alone would be valid. A mood estimate cannot command either axis.

Require a hardware-specific combined-axis safety review before physical testing. Exercise overlapping cues, focus mode, ambiguous speaker direction, stop during a nod, loss of power and reconnect. A failed review leaves the display and previously accepted configuration available. The exit demonstration requires a legible activity cue, a physical cancel and a safe return to idle without replaying an old movement.

**Original scope** — [Roadmap line 2730](../ADA-Roadmap.md#L2730) · [Roadmap line 2732](../ADA-Roadmap.md#L2732) · [Roadmap line 2735](../ADA-Roadmap.md#L2735) · [Roadmap line 2746](../ADA-Roadmap.md#L2746) · [Roadmap line 2749](../ADA-Roadmap.md#L2749)
