"""Owner opt-in lives only in protected history. The old application never needs it."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from test_history import TestVault

from ada.config import Settings
from ada.history_models import HistoryRecord

URL = "/v1/me/features"


def setup(h, features="mind"):
    h["app"].state.private_history.history.vault = TestVault()
    h["settings"].features = features
    return space(h, "personal")


def space(h, kind="project", who="a"):
    r = h["client"].post(
        "/v1/scopes", headers=h[who], json={"kind": kind, "name": "Synthetic space"}
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def read(h, scope=None, who="a", status=200):
    r = h["client"].get(URL, headers=h[who], params={"scope_id": scope} if scope else {})
    assert r.status_code == status, r.text
    return r.json()


def change(h, scope=None, name="mind", value=True, who="a"):
    state = read(h, scope, who)
    return dict(
        operation_id=str(uuid4()),
        expected_revision=state["revision"],
        epoch=state["epoch"],
        home_id=state["home_id"],
        scope_id=scope,
        feature=name,
        enabled=value,
    )


def put(h, body, status=200, who="a"):
    r = h["client"].put(URL, headers=h[who], json=body)
    assert r.status_code == status, r.text
    return r.json()


def test_manifest_validation(monkeypatch):
    for name in ("all", "mind,mind", "mind,,status", "does_not_exist", "MIND"):
        with pytest.raises(ValidationError, match="ADA_FEATURES"):
            Settings(_env_file=None, features=name)
    monkeypatch.setenv("ADA_FEATURES", " mind ")
    assert Settings(_env_file=None).feature_names == {"mind"}
    assert Settings(_env_file=None, features="").feature_names == set()


def test_features_disabled_and_bad_inputs(harness):
    h = harness
    assert h["client"].get(URL).status_code == 401
    read(h, status=404)
    h["settings"].features = "mind"
    assert read(h)["reason"] == "personal_space_needed"
    body = change(h, name="pause_choices")
    put(h, body, 409)
    personal = setup(h)
    other = space(h, "personal", "b")
    project = space(h)
    read(h, other, status=404)
    body = change(h, project)
    put(h, dict(body, scope_id=other), 404)
    put(h, dict(body, home_id=other), 404)
    put(h, dict(body, home_id=project), 409)
    put(h, dict(body, role="admin"), 422)
    put(h, dict(body, enabled=1), 422)
    put(h, dict(body, feature="unknown"), 404)
    put(h, dict(body, epoch=body["epoch"] + 1), 409)
    put(h, dict(body, feature="pause_choices"), 422)
    put(h, dict(body, scope_id=None), 422)
    assert read(h, personal)["revision"] == 0
    with h["sessions"]() as db:
        assert not list(db.scalars(select(HistoryRecord)))


def test_features_encrypted_consent_and_retry(harness):
    h = harness
    home = setup(h)
    work = space(h)
    operation = change(h, work)
    result = put(h, operation)
    assert result["revision"] == 1
    assert read(h, work)["features"][0]["effective"]
    assert read(h, home)["features"][0]["effective"]
    put(h, dict(operation, enabled=False), 409)
    put(h, dict(operation, operation_id=str(uuid4())), 409)
    put(h, change(h, name="pause_background"))
    assert read(h, work)["features"][0]["effective"]
    put(h, change(h, name="pause_choices"))
    assert put(h, operation) == result
    state = read(h, work)
    assert state["revision"] == 3 and state["pause_choices"] and state["pause_background"]
    assert state["features"][0]["reason"] == "choices_paused"
    assert not state["features"][0]["effective"]
    assert read(h, who="b")["revision"] == 0
    with h["sessions"]() as db:
        for row in db.scalars(select(HistoryRecord)):
            assert row.anchor and len(row.anchor) == len(row.id) == 36
            assert row.id != operation["operation_id"]
            assert row.scope_id in (home, work)
            assert b"mind" not in row.sealed and b"pause_choices" not in row.sealed
    h["settings"].features = ""
    read(h, work, status=404)
    put(h, operation, 404)


def test_optimistic_writes(harness):
    h = harness
    home = setup(h)
    bodies = [change(h, home), change(h, name="pause_choices")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda body: h["client"].put(URL, headers=h["a"], json=body).status_code, bodies
            )
        )
    assert sorted(results) == [200, 409]
    assert read(h)["revision"] == 1


def test_move_settings_without_transferring_a_grant(harness):
    from ada.history_models import HistoryErasure

    h = harness
    home = setup(h)
    destination = space(h, "personal")
    project = space(h)
    original = change(h, home)
    receipt = put(h, original)
    put(h, change(h, name="pause_background"))
    with h["sessions"]() as db:
        first = db.scalar(select(HistoryRecord).filter_by(kind="feature_control"))
        before = first.sealed
    put(h, change(h, project, "settings_home"), 409)
    put(h, change(h, home, "settings_home"), 409)
    transfer = change(h, destination, "settings_home")
    answer = put(h, transfer)
    assert put(h, transfer) == answer and put(h, original) == receipt
    after = read(h, destination)
    assert after["home_id"] == destination and after["revision"] == 3
    assert after["pause_background"] and after["features"][0]["enabled"]
    assert read(h, home)["features"][0]["enabled"]
    with h["sessions"]() as db:
        moved = db.scalar(select(HistoryRecord).filter_by(kind="feature_control"))
        assert moved.id != first.id and moved.sealed != before
        assert db.get(HistoryErasure, (h["a_id"], first.id))
        assert all(
            r.scope_id == destination
            for r in db.scalars(select(HistoryRecord).filter_by(kind="feature_receipt"))
        )


def test_scoped_state_reuses_envelopes_but_never_keeps_consent(harness):
    from sqlalchemy import event

    from ada.models import User

    h = harness
    sid = setup(h)
    put(h, change(h, sid))
    f = h["app"].state.features
    with h["sessions"]() as db:
        user = db.get(User, h["a_id"])
        reads = []

        def counted(*args):
            reads.append(1)

        connection = db.connection()
        event.listen(connection, "before_cursor_execute", counted)
        try:
            first = f.snapshot(db, user, sid)
        finally:
            event.remove(connection, "before_cursor_execute", counted)
        assert first.features[0].effective
        assert len(reads) == 1
        assert str(first.home_id) == sid and not first.can_be_home
    put(h, change(h, sid, value=False))
    assert not read(h, sid)["features"][0]["effective"]
    read(h, sid, who="b", status=404)


@pytest.mark.parametrize("kind", ["feature_control", "feature_grants"])
def test_erased_consent_is_never_enabled_by_an_old_envelope(harness, kind):
    from ada.history_models import HistoryErasure

    h = harness
    sid = setup(h)
    put(h, change(h, sid))
    assert read(h, sid)["features"][0]["effective"]
    with h["sessions"].begin() as db:
        row = db.scalar(select(HistoryRecord).filter_by(owner_id=h["a_id"], kind=kind))
        db.add(HistoryErasure(owner_id=row.owner_id, id=row.id, sequence=1, deleted_at=1))
    # Simulate an interrupted restore that left the old envelope next to a newer ledger.
    read(h, sid, status=410)


def test_home_eligibility_and_grants_share_the_current_membership_snapshot(harness):
    from ada.chat_models import ChatGroup

    h = harness
    home = setup(h)
    work = space(h)
    candidate = space(h, "personal")
    put(h, change(h, work))
    assert read(h, work)["home_id"] == home
    assert not read(h, work)["can_be_home"]
    assert read(h, candidate)["can_be_home"]

    def share(sid):
        with h["sessions"].begin() as db:
            db.add(
                ChatGroup(
                    owner_id=h["a_id"],
                    id=str(uuid4()),
                    name="Shared",
                    shared=True,
                    scope_id=sid,
                    revision=1,
                )
            )

    share(candidate)
    assert not read(h, candidate)["can_be_home"]
    assert read(h, work)["features"][0]["effective"]
    share(home)
    read(h, work, status=409)
    read(h, home, status=409)
    read(h, status=409)


def test_revoke_each_grant_also_disables_indirect_dependants_and_restores_cleanly(harness):
    from ada.feature_catalog import CATALOG

    h = harness
    h["settings"].coaching_enabled = h["settings"].outreach_enabled = True
    sid = setup(h, ",".join(CATALOG))

    def effective():
        return {v["feature"] for v in read(h, sid)["features"] if v["effective"]}

    from ada.features import OPT_IN

    assert effective() == set(CATALOG) - OPT_IN
    for name in CATALOG:
        put(h, change(h, sid, name))
    assert effective() == set(CATALOG)
    mismatches = {}
    # Walk the reverse graph independently of how the service calculates eligibility.
    for name in CATALOG:
        removed = {name}
        while more := {
            k for k, v in CATALOG.items() if k not in removed and removed.intersection(v.requires)
        }:
            removed |= more
        put(h, change(h, sid, name, False))
        if diff := (set(CATALOG) - removed) ^ effective():
            mismatches[name] = sorted(diff)
        put(h, change(h, sid, name))
        assert effective() == set(CATALOG)
    assert not mismatches
    rows = {row["feature"]: row for row in read(h, sid)["features"]}
    assert set(rows["recovery"]["requires"]) == {"status", "trace", "backup_state"}
    assert set(rows["resume"]["requires"]) == {"commands", "music"}
    h["settings"].features = "mind,music,resume"
    assert effective() == {"mind"}
    h["settings"].features = ""
    read(h, sid, status=404)
