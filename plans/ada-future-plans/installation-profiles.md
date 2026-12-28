# One capability manifest for three installation profiles

[New additions](README.md) · [Phase 49](../phase-49-release-and-model-choice.md)

Keep one source tree and one upgrade path while allowing different installation profiles to expose different supported components.

## Scope of the profiles

| Profile | Available by design | Must remain excluded |
|---|---|---|
| Personal | Owner-managed private evaluation adapters when their prerequisites are met | Automatic enablement of new collectors |
| Community | Reproducible public core and independently installable, cleared optional adapters | Private speech packs, personal configuration and unapproved redistribution |
| Commercial | A future support and distribution profile with documented entitlements and release evidence | Any actual shipping configuration until separately approved |

## Build and runtime contract

Create a versioned manifest of component IDs, supported profiles, required runtime, license review status, capabilities and minimum contract version. Validate at packaging and startup. Intersect packaged components with runtime availability and existing owner grants before advertising capabilities. A profile switch must never authorize a source or grant an admin role.

On a switch to a narrower profile, show unavailable capabilities, stop associated jobs and leave previously retained records under the existing export and deletion controls. Do not silently drop data or reactivate collectors when switching back. A commercial profile remains a design entry only.

## Acceptance

From the same source revision, compare a private test package with a clean public package. Verify the public manifest cannot activate omitted components through a flag. Simulate an unavailable dependency, a profile downgrade with stored data and a subsequent upgrade. Both supported profiles must preserve authorized data access and accurate capability discovery.

**Original scope** — [Roadmap line 2656](../ADA-Roadmap.md#L2656) · [Roadmap line 2657](../ADA-Roadmap.md#L2657) · [Roadmap line 2658](../ADA-Roadmap.md#L2658) · [Roadmap line 2660](../ADA-Roadmap.md#L2660) · [Roadmap line 2662](../ADA-Roadmap.md#L2662)
