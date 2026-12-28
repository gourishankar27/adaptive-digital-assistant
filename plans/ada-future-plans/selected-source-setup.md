# Enable several selected sources in one review

[New additions](README.md) · [Phase 36](../phase-36-journal-and-private-history.md)

Let the owner choose several sources during setup and apply the choices with one review. Each source keeps its own consent record.

## Interaction and data

1. List only available sources. Each unchecked row shows what will be collected, the purpose, location, retention and required device or account permission. A later visit shows existing grants. Leave unselected rows unchanged.
2. **Enable selected sources** opens a review of only the changed rows. Bind the selection to the owner, source IDs and current consent revisions. Require an individual deliberate selection for sensitive sources. A single tap cannot opt in to future sources.
3. After confirmation, ask the operating system or provider for the permissions that each selected source needs. Report **Enabled**, **Needs permission** or **Unavailable** separately. Publish the new grant only when its permission succeeds. Never collect while a row is pending.

## Acceptance

Select three sources, decline one platform permission and interrupt the app before the final response. Reopen setup and reconcile the operation by ID. The two authorized sources should appear once and the declined source should contain no samples. Revoke one grant and verify the others stay unchanged. A newly installed adapter must remain off.

**Original scope** — [Roadmap line 459](../ADA-Roadmap.md#L459)
