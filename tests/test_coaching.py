"""Invented goal agreements. No stored personal requests or real service."""

from uuid import uuid4

from sqlalchemy import select
from test_history import TestVault
from test_work import body, save, setup

from ada.history import History
from ada.history_models import HistoryRecord
from ada.models import User
from ada.work_models import WorkItem, WorkRevision


def options(**changes):
    return {
        "tactics": ["step", "question"],
        "timezone": "UTC",
        "start": "07:00",
        "end": "22:00",
        "avoid": ["payroll"],
        **changes,
    }


def command(scope, **changes):
    return {
        "operation_id": str(uuid4()),
        "scope_id": scope,
        "expected_epoch": 0,
        "expected_sequence": 0,
        "expected_revision": 0,
        "expected_work_revision": 1,
        "review": "confirm",
        "non_sensitive": True,
        "settings": options(),
        "action": "enroll",
        **changes,
    }


def pilot(h, kind="goal", enable=True):
    cid, scope = setup(h)
    item = str(uuid4())
    value = body(
        fields={
            "kind": kind,
            "status": "planned",
            "description": "Read the synthetic geometry lesson",
        }
    )
    assert save(h, scope, item, value).status_code == 200
    h["settings"].coaching_enabled = enable
    h["app"].state.coaching.history = History(TestVault())
    return cid, scope, item, f"/v1/work/{item}/coaching"


def test_agreement_authentication_boundaries_consent_and_replay(harness):
    h = harness
    _, scope, item, path = pilot(h, enable=False)
    c = h["client"]
    request = command(scope)
    assert c.put(path, headers=h["a"], json=request).status_code == 409
    h["settings"].coaching_enabled = True
    assert c.get(path).status_code == 401
    assert c.get(path, headers=h["b"]).status_code == 404
    assert c.put(path, headers=h["b"], json=request).status_code == 404
    assert c.get(path, headers=h["a"]).json()["state"] == "off"
    for changes, code in [
        ({"expected_epoch": 1}, 410),
        ({"expected_sequence": 1}, 409),
        ({"scope_id": str(uuid4())}, 404),
        ({"expected_revision": 1}, 409),
        ({"expected_work_revision": 2}, 409),
        ({"review": "auto"}, 422),
        ({"non_sensitive": False}, 422),
        ({"settings": options(tone="direct")}, 422),
        ({"settings": options(timezone="No/Zone")}, 422),
        ({"settings": options(start="25:00")}, 422),
        ({"settings": options(tactics=["step", "step"])}, 422),
        ({"owner_id": h["b_id"]}, 422),
    ]:
        assert c.put(path, headers=h["a"], json=request | changes).status_code == code
    result = c.put(path, headers=h["a"], json=request)
    assert result.status_code == 200
    policy = result.json()
    assert policy["state"] == "active" and policy["revision"] == 1
    assert policy["last_operation"] == request["operation_id"]
    assert c.put(path, headers=h["a"], json=request).json() == policy
    assert (
        c.put(path, headers=h["a"], json=request | {"settings": options(start="09:00")}).status_code
        == 409
    )
    assert c.get(path, headers=h["a"]).json() == policy
    with h["sessions"]() as db:
        assert db.get(User, h["a_id"]).data_epoch == 0
        assert db.get(WorkItem, (h["a_id"], item)).revision == 1
        records = list(db.scalars(select(HistoryRecord)))
        assert len(records) == 2
        assert all(b"payroll" not in r.sealed and b"geometry" not in r.sealed for r in records)


def test_control_states_are_separate_from_the_target_and_stale_terms_do_not_resume(harness):
    h = harness
    _, scope, item, path = pilot(h)
    clock = [1798790400000]
    h["app"].state.coaching.clock = lambda: clock[0]

    def submit(**kw):
        return h["client"].put(path, headers=h["a"], json=command(scope, **kw))

    assert submit().status_code == 200
    for i, (action, state) in enumerate(
        [
            ("not_today", "held"),
            ("pause", "paused"),
            ("resume", "active"),
            ("stop", "off"),
            ("resume", "active"),
        ],
        1,
    ):
        result = submit(action=action, settings=None, expected_revision=i)
        assert result.status_code == 200 and result.json()["state"] == state
        if action == "not_today":
            assert clock[0] < result.json()["hold_until"] <= clock[0] + 86400000
    with h["sessions"]() as db:
        assert len(list(db.scalars(select(WorkRevision)))) == 1
        assert db.get(WorkItem, (h["a_id"], item)).schedule_id is None
    updated = body(
        fields={"kind": "goal", "description": "Second synthetic lesson"}, expected_revision=1
    )
    assert save(h, scope, item, updated).status_code == 200
    assert h["client"].get(path, headers=h["a"]).json()["reason"] == "goal_changed"
    assert (
        submit(
            action="resume", settings=None, expected_work_revision=2, expected_revision=6
        ).status_code
        == 409
    )


def test_task_cannot_be_coached(harness):
    h = harness
    _, scope, _, path = pilot(h, kind="task")
    assert h["client"].put(path, headers=h["a"], json=command(scope)).status_code == 409


def test_single_enrollment_per_scope_and_reversible_pause(harness):
    h = harness
    _, scope, _, path = pilot(h)
    key = str(uuid4())
    assert (
        save(
            h, scope, key, body(fields={"kind": "goal", "description": "Other synthetic goal"})
        ).status_code
        == 200
    )
    other = f"/v1/work/{key}/coaching"

    def put(p, **kw):
        return h["client"].put(p, headers=h["a"], json=command(scope, **kw))

    assert put(path).status_code == 200
    assert put(other).status_code == 409
    assert put(path, action="pause", settings=None, expected_revision=1).status_code == 200
    assert put(other).status_code == 200
    assert put(path, action="resume", settings=None, expected_revision=2).status_code == 409
