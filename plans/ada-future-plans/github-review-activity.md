# Credit review work separately from authored changes

[New additions](README.md) · [Phase 43](../phase-43-gmail-github-and-calendar-changes.md)

Represent submitted pull-request reviews as their own kind of contribution so a day spent reviewing other people’s work is visible without attributing their commits to the owner.

## Scope and records

Use the owner-selected project and repository set. Check [GitHub’s pull request review interface](https://docs.github.com/en/rest/pulls/reviews) and grant only the necessary read access. For a bounded set of pull requests, match the authenticated owner’s confirmed account identity against submitted reviews. Record the repository, pull request, review ID, date, review state and permitted project association. Exclude pending drafts, review bodies, code and comments.

Deduplicate by source review ID. A state update revises that review. A merge, an authored pull request and a submitted review remain separate observations. Label partial coverage when a repository cannot be read or the bounded scan is incomplete. Never interpret a missing review as inactivity.

## Acceptance

Replay two submitted reviews on another contributor’s change, a draft, a dismissal and a merge. The owner receives credit for two submitted reviews with updated states, no authorship of the original change and no duplicate credit after a replay. Removing a repository from retained history must recompute affected review totals and remove stale associations.

**Original scope** — [Roadmap line 1267](../ADA-Roadmap.md#L1267) · [Roadmap line 1268](../ADA-Roadmap.md#L1268)
