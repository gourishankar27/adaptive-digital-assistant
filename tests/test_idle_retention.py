"""Old receipts remain replayable without exhausting active work capacity."""

from uuid import uuid4

from sqlalchemy import insert, select
from test_consolidation import enqueue, prepared
from test_memory import note
from test_reflection import enabled

from ada.consolidation_models import ConsolidationJob
from ada.reflection_models import ReflectionRun
from ada.schedule_time import DAY


def test_101_old_units_protected_artifact_and_new_selection(harness):
    h = harness
    owner = h["a_id"]
    worker, clock, sid, _, operation = enabled(h)
    assert worker.queue_once() and worker.run_once()
    with h["sessions"].begin() as db:
        original = db.scalar(select(ReflectionRun).filter_by(owner_id=owner))
        key = original.id
        values = {col.name: getattr(original, col.name) for col in ReflectionRun.__table__.columns}
        values.update(artifact_id=None, charged_ms=1234)
        db.execute(insert(ReflectionRun), [values | {"id": str(uuid4())} for i in range(101)])
    assert not worker.queue_once()
    assert worker.policy(owner)["last_decision"] == "retained_work_protected"
    with h["sessions"].begin() as db:
        for row in db.scalars(select(ReflectionRun).filter_by(owner_id=owner)):
            row.created_at -= 31 * DAY
            row.finished_at -= 31 * DAY
            row.started_at -= 31 * DAY
            row.budget_day = "2001-01-01"
    note(h, sid, "TODO: New synthetic note.")
    clock[0] += 901000
    assert worker.queue_once(), worker.policy(owner)["last_decision"]
    assert worker.run_once()
    with h["sessions"]() as db:
        original = db.get(ReflectionRun, (owner, key))
        assert original.snapshot and original.pins
        closed = db.scalars(select(ReflectionRun).filter_by(owner_id=owner, charged_ms=1234)).all()
        assert len(closed) == 101
        assert 1 <= sum(r.snapshot is None for r in closed) <= 32
    assert len(worker.artifacts(owner)) == 2
    assert (
        h["client"].post("/v1/reflection/policy", headers=h["a"], json=operation).status_code == 200
    )


def test_old_consolidation_job_retains_receipt_and_pin(harness):
    h = harness
    sid, n, body, service, _ = prepared(h)
    assert enqueue(h, sid, body).status_code == 201
    assert service.run_once()
    key = body["job_id"]
    previous = service.get(h["a_id"], key)
    at = service.clock() + 31 * DAY
    service.clock = lambda: at
    assert (
        enqueue(
            h, sid, {"kind": "lexical_rebuild", "sources": [], "job_id": str(uuid4())}
        ).status_code
        == 201
    )
    with h["sessions"]() as db:
        row = db.get(ConsolidationJob, (h["a_id"], key))
        assert row.snapshot == [] and row.input["sources"]
    assert service.get(h["a_id"], key) == previous
    assert enqueue(h, sid, body).status_code == 200
    assert service.episode(h["a_id"], previous["receipt"]["episode_id"])
