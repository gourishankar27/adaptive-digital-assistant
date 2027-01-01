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
    assert not read(h, home)["features"][0]["effective"]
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
