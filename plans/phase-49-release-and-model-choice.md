# Phase 49 — Open source release, model choice and commercial review

**Planned · Features 31 and the public boundary for all features · 28 December 2026.** [Roadmap and common requirements](ROADMAP.md) · [Source audit](roadmap-evidence.md)

## Scope and outcome

A new user can install a documented core build, select a supported local model, connect an Android client and try a synthetic demonstration without the developer's accounts, private data, models or hardware. Use a small supported subset. Experimental voice, sensors or commercial plans must not delay a viable core release.

Begin from [release readiness](../docs/RELEASE-READINESS.md), the [architecture](../docs/ARCHITECTURE.md), the test fixtures, lockfiles, wrappers and Phase 34 evaluation method. This phase describes future preparation only. Publishing, changing history, selecting a binding license or contacting a provider requires a separate decision.

## A. Establish rights and a clean public boundary

- The reviewed tree has no top-level license. Public visibility alone does not establish an open source grant. Review [GitHub licensing guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository). Consider [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0) for owned code if broad reuse and an explicit patent grant fit the owner's goals. A future commercial edition remains a product decision. Confirm ownership and dependency compatibility first.
- Inventory code, UI assets, fonts, speech runtime, tokenizer, voice files, pronunciation data, model weights, conversions and training data separately. Record source, version, license, distribution terms and notices. [Kokoro's model card](https://huggingface.co/hexgrad/Kokoro-82M) does not resolve all native dependencies. Review [eSpeak NG](https://github.com/espeak-ng/espeak-ng) and all packaged binaries. Keep the current native shipping restriction until cleared. A download instruction also needs rights review.
- Inspect the public tree, history, release tags, sample configs, screenshots, build artifacts, logs, old plans and test evidence for identifying content. A later documentation cleanup does not remove historical copies. Do not publish model packs trained on the owner, recordings, exports, journal files, credentials or network details. Do not rewrite public history automatically. Report findings privately and plan remediation with the owner.
- Use per-user Google OAuth projects. Revalidate [Workspace restrictions](https://developers.google.com/workspace/workspace-api-user-data-developer-policy), [Gmail scope review](https://developers.google.com/workspace/gmail/api/auth/scopes), [health distribution requirements](https://support.google.com/googleplay/android-developer/answer/12991134?hl=en), sensor access and media terms for every enabled integration. Obtain a jurisdiction-specific review before distributing affect inference or biometric features. Review [EU AI Act Article 5](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-5) and [Article 50](https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50) for relevant use cases. Exclude workplace or educational emotion recognition from a public build pending review.

## B. Reproducible setup and model selection

Document tested Windows, Python, database, Android, Java and web prerequisites from actual locks and wrappers. Include clean install, first owner enrollment, origin verification, device pairing, local model selection, privacy defaults, upgrades, encrypted backup, restore, offboarding and removal. Clearly distinguish core releases from private evaluation builds. No remote sign-in required to demonstrate default local chat.

Propose an operator-only local model selector with tag, digest, capabilities, context, tool and structured-output support, benchmark evidence, memory budget and rollback. Verify a new model on public fixtures before enabling affected features. Loading and model release are server operations. Never let a native client access a provider directly. A model lacking image or tool support must visibly disable dependent controls. Preserve historical request snapshots through a model switch.

**Optional later cloud adapter.** Disabled and absent from the critical path. Review a named provider's current API, privacy, cost and retention before implementation. Store an owner-supplied key in a protected local store. On a hard question offer an owner-editable standalone question and show provider and exact outgoing text. Send just that question once on explicit approval. No historical chat, profile, files, hidden instructions with personal content, screenshots, provider results or automatic fallback. Decline or failure returns to local processing. Test outgoing payloads with canary data. No vendor has been selected.

## C. Demo and commercial boundary

Create an entirely fictional account and synthetic dataset. Demonstrate a goal adjustment, accurate source, explicit refusal, safe Calendar fixture, transient recovery, private mode, off switch and deletion. Publish measured results with hardware class, method, confidence and limitations. Show one failure and recovery. Keep the robot optional. Prepare a contribution guide, component license inventory, security contact, change log, backup compatibility matrix and opt-in list.

A commercial release needs its own supported platforms, responsibilities, isolation model, abuse handling, updater trust, data portability, support, billing and compliance review. Keep personal data local by default. Do not quietly turn the self-hosted design into a multi-tenant hosted service.

## Tests and exit

An independent tester should install the selected build on a clean Windows account, connect an emulator or separate phone, switch between tested local models, reject a cloud request, exercise a missing provider, restore an encrypted fixture and remove all demo state. Validate zero unexpected inference egress, excluded secrets and private assets, documented rollback, correct notices and help for permission denial. Withhold any component with open rights, hardware, privacy or restore issues. Final publication remains a separate explicit action.

## Run contract

Only internal documents, inventory and the synthetic demo under CODEX-RUN. No production endpoint, table, protocol field, cloud connection, live model change, publishing, signing or license decision.

- A. Inventory each exact locked coordinate by ecosystem, upstream and source file, claimed license or unresolved status and disposition. docs/release/COMPONENTS.json with version and distribution=hold. Include private release metadata correction. SecureSessionStore currently writes encrypted versions 19–23 conditionally. The inventory still says 22. test_release_inventory.py must reject a missing coordinate, drift, unsupported metadata and accidental clearance. Test script uses only public lock metadata. Review tracked tree and historical objects by category without exposing matches.
- B. docs/release/SETUP.md and an operator model decision template. Use executable and lock evidence, compatibility and rollback. Check CLI help and documented configuration names, links and private defaults against fixtures. No signing, installation on a device, active service change or automatic model selector.
- C. A local synthetic demonstration in tests using throwaway fixtures with scoped assertions and an outbound guard. Document clean rerun, opt-ins, compatibility, changes, security reporting, commercial exclusions and independent acceptance gaps. Report failed preconditions explicitly. The clean account, target testing, publication, model selection and legal clearance are separate from these deliverables.
