"""Bound the large job payloads without losing idempotency or review authority."""

from sqlalchemy import func, select
from sqlalchemy.orm import load_only

from ada.consolidation_models import ConsolidationJob as Job
from ada.reflection_models import ReflectionArtifact as Artifact
from ada.reflection_models import ReflectionRun as Run
from ada.schedule_time import DAY


def compact_runs(db, owner, now):
    # Read only identifiers. Pending and kept artifacts still depend on exact snapshots.
    linked = (
        select(Artifact.id)
        .where(
            Artifact.owner_id == owner, Artifact.run_id == Run.id, Artifact.status != "dismissed"
        )
        .exists()
    )
    rows = db.scalars(
        select(Run)
        .options(load_only(Run.id))
        .where(
            Run.owner_id == owner,
            Run.snapshot.is_not(None),
            Run.status.in_(("completed", "suppressed", "failed")),
            Run.finished_at <= now - 30 * DAY,
            ~linked,
        )
        .order_by(Run.finished_at, Run.id)
        .limit(32)
        .with_for_update()
    ).all()
    for row in rows:
        # Source pins, policy hashes, timing and all ledger identities stay attached.
        row.snapshot = None
    if rows:
        db.flush()


def counted_runs():
    return Run.snapshot.is_not(None) | Run.status.in_(("queued", "running", "quarantined"))


def retained(db, owner, scope, now):
    # A reviewed summary still needs its exact snapshot for replay.
    active = (
        Job.owner_id == owner,
        Job.scope_id == scope,
        Job.input["archived"].as_boolean().is_not(True),
    )
    rows = db.scalars(
        select(Job)
        .options(load_only(Job.id, Job.input))
        .where(
            *active,
            Job.status.in_(("completed", "failed", "stale")),
            Job.finished_at <= now - 30 * DAY,
            Job.input["reviewed_idle_artifact"].as_string().is_(None),
        )
        .order_by(Job.finished_at, Job.id)
        .limit(32)
        .with_for_update()
    ).all()
    for row in rows:
        row.input = row.input | {"archived": True}
        row.snapshot = []
    if rows:
        db.flush()
    return db.scalar(select(func.count()).select_from(Job).where(*active)) + db.scalar(
        select(func.count())
        .select_from(Run)
        .where(Run.owner_id == owner, Run.scope_id == scope, counted_runs())
    )
