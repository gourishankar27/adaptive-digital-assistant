# Internal change and release review

The only candidate considered here is a small, local, single-operator core with authenticated chat, optional Android text access and the [fictional rehearsal](DEMO.md). This branch is private evaluation work. No package, license, publication, external disclosure or commercial service is approved.

## Changes since the personal baseline

| Phases | Changes to evaluate | Boundary |
|---|---|---|
| 33–34 | Long-running use, reconnect handling, residency settings and opt-in identity | Model comparison has no winner. Earlier snapshots remain historical. |
| 35–36 | Goal coaching, private history, readable journal, scoped erasure and managed backup | Schema 0023. Keep private history off pending native recovery. Readable files need a private local folder and protected disk. |
| 37–38 | Laptop speech transports, wake trials, unreviewed speech, offline tools and desktop client | Schema 0024. Experimental speech and hands-free paths need device and rights review. |
| 39–41 | Reviewed observations, bedtime, temporary Calendar reads, event preview and outreach inbox | Invented accounts and samples. No real provider acceptance. |
| 42–44 | Restricted workstation operations, Calendar changes, temporary Gmail, project sources, context and focus | Exact action approval. No ambient silence study. |
| 45–48 | Acoustic experiments, recorded clips, study, selected code, debate, single images, people, source search, recaps and experiments | Private voice playback gate stays closed. Image semantics unverified. No medical or causal claims. |
| 49 | Component inventory, install rehearsal, model decision record and synthetic demonstration | No general release. The demo remains offline. |
| After 50 | [ASU inference](../ASU.md) for the development host | Server-wide remote provider choice. The local release candidate still requires its own qualification. |

For each individual result consult [checkpoint evidence](../../plans/RUN-PROGRESS.md). The [rights inventory](RIGHTS.md) covers dependencies, models, media and possible distribution restrictions.

## Compatibility and recovery

| Database schema | Archive written | Recovery condition |
|---|---|---|
| 0015, 0016, 0017, 0018 | v1, v2, v3, v4 respectively | Historical readers only with the matching head and supported ledger. |
| 0019, 0020, 0021, 0022 | v5, v6, v7, v8 respectively | Use matching binaries, schema and deletion inventory. No managed journal files. |
| 0023 or 0024, database only | v9 | Requires the protected history keys and current erasure information when applicable. |
| 0023 or 0024 with journal root, private history enabled or managed journal, operation or cleanup records | v10 | Authenticated member manifest, current independent ledger and new isolated file target. Keep recovered records quarantined until reviewed. |

Check the actual [writer and reader](../../src/ada/operations.py) and [file archive code](../../src/ada/managed_backup.py). A format identifier does not certify recovery. Rehearse native restoration into an empty database and directory before upgrades. Match archive and schema, confirm erasure, key recovery, owner separation, pending operations and unrelated records. Fail closed on missing keys or stale ledgers. Keep the previous protected copy until verified retirement. See [operations](../SECURITY-AND-OPERATIONS.md#managed-archive-version-10). Android encrypted session journal versions are a separate client format. Never use them as backup version numbers.

## Optional capabilities

The [server settings](../../src/ada/config.py) expose availability. An operator setting alone cannot confer an owner grant. Recheck capabilities on every client. Use the narrowest per-source consent and permit revocation. Preserve erasure and recovery access after disabling a feature. Rehearse with invented data only.

- **Learning and storage.** Coaching, private history, managed journal folder, study, selected code, debate, life history, people and individual observation sources each require deliberate setup. Review derived records, links, deletion and exported copies separately.
- **Voice and vision.** Microphone, wake, hands-free, speech transfer, laptop playback, speaker research, energy check-ins, future clips and one-shot image processing are optional. No automatic camera capture. Unreviewed speech has reduced authority. Private spoken replies stay closed.
- **External sources.** Connect Calendar reads, creation and changes separately. Deletion has its own switch. Gmail, projects, GitHub, workstation helpers and the measurement tool have separate boundaries. Revoke provider consent as well as local access. Untrusted content cannot authorize a follow-on action.
- **Context.** Bedtime, outreach, place hints and focus use their own controls. Use the inbox. Keep automatic observation storage, Android notification posting and voice mood estimation disabled pending the three [owner decisions](../../plans/OWNER-TODO.md). No actual third-party music processing. With ASU selected, prompts can contain personal context.
- **Older opt-ins.** Check device enrollment, browser origin, scheduler, reflection, summaries, deletion worker, research, draft sync, PDF parsing and embeddings independently. Consolidation defaults on in ordinary configuration. The clean demo disables it. Do not advertise every background task as off.

## Contributions and security contact

Use an isolated local branch with the [engineering rules](../../AGENTS.md). Explain the smallest change, authority boundary, data lifetime, rollback and reproducible failure. Add failure and access tests first. Update contracts, pinned dependencies, migration review, rights inventory, client behavior and documentation together. Supply sanitized results including omissions. Do not submit credentials, logs, recordings, training data, model binaries, real locations, device builds or private examples. A public contribution policy requires an explicit license and owner review.

Security contact for this internal rehearsal is the repository owner through an existing verified private channel. Private vulnerability reporting availability is unconfirmed. If no verified private channel exists, retain findings offline until the owner establishes one. Do not post sensitive details in issues or send dumps. Include the affected commit, synthetic reproducer, impact and safe mitigation. Before opening a release, verify a monitored contact, backup recipient, triage procedure, embargo handling, fixes and advisory process.

## Exit gates

1. Have an independent tester repeat [setup and removal](SETUP.md), pairing, denial and egress checks, missing-provider handling and [model qualification](MODELS.md) with rollback. Verify no private fixture survives.
2. Rehearse upgrades on populated PostgreSQL, native backup and restore, concurrent changes and revocation. Confirm operator, device and owner boundaries. Close or exclude unverified behavior.
3. Resolve historical identifiers, notices, source availability and every redistribution hold. Inspect actual signed artifacts and permissions separately. Remove private extensions from any proposed core package.
4. For a commercial edition, define supported OS versions, service responsibilities, update signatures, key custody, incident response, abuse reporting, isolation, retention and portability, support commitments, billing and regulatory review. Treat hosting and multi-tenancy as separate design and security projects. Local operation remains the default. No service agreement or public availability is implied.
