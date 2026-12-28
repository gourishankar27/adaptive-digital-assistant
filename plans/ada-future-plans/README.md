# Missing checkpoints from the original ADA roadmap

These additions cover only details from [sections 3–24](../ADA-Roadmap.md#L206) that were absent from the [18 consolidated plans](../ROADMAP.md). Each file extends an existing phase. No new phase numbers are assigned.

| Existing phase | Additional plan |
|---|---|
| [36](../phase-36-journal-and-private-history.md) | [Enable several selected sources in one review](selected-source-setup.md) |
| [36](../phase-36-journal-and-private-history.md) | [Journal calendar, revision history and PDF export](journal-calendar-revisions-pdf.md) |
| [38](../phase-38-hands-free-and-offline.md), [41](../phase-41-modes-and-outreach.md) | [Choose a preferred home speaker](preferred-home-speaker.md) |
| [39](../phase-39-health-listening-and-bedtime.md) | [Sleep-stage detail and completed exercise sessions](sleep-stages-and-exercise-history.md) |
| [39](../phase-39-health-listening-and-bedtime.md) | [Exclude private sessions and undo one listening import](undo-listening-import.md) |
| [39](../phase-39-health-listening-and-bedtime.md), [41](../phase-41-modes-and-outreach.md) | [Tomorrow preview and an overnight quiet period](bedtime-transition.md) |
| [40](../phase-40-bounded-tools-and-calendar.md) | [Find usable free time after travel allowances](calendar-gaps-and-travel-buffers.md) |
| [43](../phase-43-gmail-github-and-calendar-changes.md) | [Requested responses and an owner-controlled return to the original email](mail-request-details.md) |
| [43](../phase-43-gmail-github-and-calendar-changes.md) | [Credit review work separately from authored changes](github-review-activity.md) |
| [44](../phase-44-places-focus-and-music.md) | [Activity labels, temporary skip feedback and optional discovery](music-discovery-controls.md) |
| [41](../phase-41-modes-and-outreach.md), [45](../phase-45-speaker-mood-and-watch.md) | [Optional wrist cues and reminder controls](watch-haptics-and-controls.md) |
| [49](../phase-49-release-and-model-choice.md) | [One capability manifest for three installation profiles](installation-profiles.md) |
| [50](../phase-50-desk-robot.md) | [Desk display, physical interaction and a second axis](robot-display-and-second-axis.md) |

## How to review an addition

Read its linked phase for the existing flow and prerequisites. The addition specifies only the extra interaction, data changes and acceptance checks. All additions are proposals. The proposed controls and interfaces depend on future capability support.

Use the [shared engineering requirements](../ROADMAP.md#shared-engineering-and-validation-requirements) for each checkpoint. If a new field needs durable storage, confirm the actual schema head, add a forward migration and validate clean and populated upgrades, deletion, restore and previous-client compatibility using disposable data. Keep inherited consent, confirmation and recovery behavior.
