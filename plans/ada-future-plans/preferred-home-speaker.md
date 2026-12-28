# Choose a preferred home speaker

[New additions](README.md) · [Phase 38](../phase-38-hands-free-and-offline.md) · [Phase 41](../phase-41-modes-and-outreach.md)

Let the owner choose which enrolled device gets first choice for a home response when both the laptop and phone are available.

## Selection rule

Offer **Automatic**, **This phone** and the names of eligible Windows clients. Save the owner’s stable device ID and preference revision. Show which device is currently eligible and why the preference might be unavailable. The existing playback lease still determines a single winner.

A deliberately chosen private route on the active device has priority over a room speaker. For simultaneous wake events in an eligible private space, prefer the selected device if it is reachable, unlocked and able to play. When privacy, identity or mode is uncertain, use the existing silent path. An unavailable preferred device cannot force private sound onto a different speaker.

## Recovery and acceptance

Change the selection while both clients are online, restart one, remove the chosen device and disconnect a headset during playback. A preference change applies to the next turn. A stale selection yields Automatic with an explanation. Revoke the lost device’s lease before another output starts. Confirm no duplicate first sentence and no private audio on a newly selected loudspeaker.

**Original scope** — [Roadmap line 1034](../ADA-Roadmap.md#L1034)
