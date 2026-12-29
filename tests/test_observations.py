"""Encrypted, per-origin observation intake. A sensor is not a report by the owner."""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import select
from test_history import TestVault
from test_work import setup

from ada.history import History
from ada.history_models import HistoryRecord

NOW = 1798243200000
DAY = 86400000
ORIGIN = "org.example.synthetic.health"


def ready(h, source="sleep", origin=ORIGIN):
    _, scope = setup(h)
    h["settings"].observations_enabled = True
    svc = h["app"].state.observations
    svc.clock = lambda: NOW
    svc.history = History(TestVault())
    path = f"/v1/scopes/{scope}/observations/{source}"
    return path, svc


def change(**kw):
    return (
        dict(operation_id=str(uuid4()), expected_revision=1, expected_sequence=0, expected_epoch=0)
        | kw
    )


def permit(h, path, **kw):
    payload = (
        change(expected_revision=0, review="confirm", origin=ORIGIN, enabled=True, automatic=False)
        | kw
    )
    return h["client"].put(path + "/access", headers=h["a"], json=payload)


def item(**kw):
    return (
        dict(
            external_id="synthetic.sleep.1",
            source_version=NOW - 2,
            start=NOW - DAY,
            end=NOW - DAY + 8 * 3600000,
            offset=-300,
            end_offset=-240,
            quality="observed",
        )
        | kw
    )


def page(*rows, **kw):
    return (
        change(
            origin=ORIGIN,
            start=NOW - 7 * DAY,
            end=NOW,
            cursor_revision=0,
            next_cursor="opaque-fixture",
            items=list(rows),
            reviewed_ids=[r["external_id"] for r in rows],
            mode="reviewed",
            backfill=False,
        )
        | kw
    )


def post(h, path, data, who="a"):
    return h["client"].post(path, headers=h[who] if who else {}, json=data)


def view(h, path, **kw):
    return post(h, path + "/timeline", dict(start=NOW - 7 * DAY, end=NOW) | kw)


def test_authority_receipts_review_and_recovery(harness):
    h = harness
    path, svc = ready(h)
    b = page(item())

    def push(data, who="a"):
        return post(h, path + "/sync", data, who)

    assert push(b, None).status_code == 401
    assert push(b, "b").status_code == 404
    assert push(b).status_code == 409
    assert permit(h, path, automatic=True).status_code == 409
    a = permit(h, path).json()
    assert a["origin"] == ORIGIN and not a["automatic"] and a["revision"] == 1
    for changes, code in [
        (dict(origin="other.origin"), 409),
        (dict(expected_epoch=9), 410),
        (dict(reviewed_ids=[]), 422),
        (dict(items=[item(), item()]), 422),
        (dict(cursor_revision=1), 409),
        (dict(end=NOW + DAY), 422),
        (dict(items=[item(end=NOW + 1)]), 422),
        (dict(items=[item(notes="private")]), 422),
        (dict(items=[item(value=10)]), 422),
        (dict(mode="automatic", reviewed_ids=[]), 409),
    ]:
        assert push(b | changes).status_code == code
    reply = push(b)
    assert (
        reply.status_code == 200
        and reply.json()["accepted"] == 1
        and reply.json() == push(b).json()
    )
    assert push(b | dict(next_cursor="tamper")).status_code == 409
    assert push(page(item())).status_code == 409
    a = h["client"].get(path + "/access", headers=h["a"]).json()
    assert a["next_cursor"] == b["next_cursor"] and a["cursor_revision"] == 1
    with h["sessions"]() as db:
        rows = db.scalars(select(HistoryRecord)).all()
        assert all(
            b"synthetic.sleep.1" not in x.sealed and b"opaque-fixture" not in x.sealed for x in rows
        )
    assert view(h, path).json()["sleep_ms"] == 8 * 3600000
    assert permit(h, path, enabled=False, expected_revision=1).status_code == 200
    assert view(h, path).status_code == 409
    assert push(b).status_code == 409
    assert (
        permit(h, path, origin="org.example.alternate", expected_revision=2).json()["next_cursor"]
        is None
    )
    assert not view(h, path).json()["items"]
    assert len(view(h, path, manage=True).json()["items"]) == 1


def test_versions_overlap_correction_erase_and_backfill(harness):
    h = harness
    path, svc = ready(h)
    assert permit(h, path).status_code == 200

    def push(*rows, **kw):
        return post(h, path + "/sync", page(*rows, **kw))

    assert (
        push(
            item(),
            item(external_id="nap", start=NOW - DAY + 7 * 3600000, end=NOW - DAY + 9 * 3600000),
        ).json()["accepted"]
        == 2
    )
    state = view(h, path).json()
    assert state["sleep_ms"] == 9 * 3600000 and state["overlaps"] == 1
    row = next(r for r in state["items"] if r["item"]["external_id"] != "nap")
    assert row["item"]["end_offset"] == -240 and row["correction"] is None
    assert push(item(), cursor_revision=1).json()["unchanged"] == 1
    assert push(item(source_version=NOW - 4), cursor_revision=2).json()["unchanged"] == 1
    assert push(item(end=NOW - 60), cursor_revision=3).status_code == 409
    review = change(
        action="correct",
        record_id=row["record_id"],
        record_revision=1,
        correction={"wake": NOW - 600000},
        review="confirm",
    )
    assert post(h, path + "/review", review).status_code == 200
    assert post(h, path + "/review", review | dict(operation_id=str(uuid4()))).status_code == 409
    assert (
        push(item(source_version=NOW - 1, end=NOW - 60000), cursor_revision=3).json()["accepted"]
        == 1
    )
    changed = view(h, path).json()["items"][0]
    assert changed["correction"]["wake"] == NOW - 600000
    remove = change(
        action="delete", record_id=row["record_id"], record_revision=3, review="confirm"
    )
    assert post(h, path + "/review", remove).json()["deleted"] == 1
    assert post(h, path + "/review", remove).json()["deleted"] == 1
    assert push(item(), expected_sequence=1, cursor_revision=4).status_code == 410
    assert push(item(), expected_sequence=1, cursor_revision=4, backfill=True).status_code == 200
    assert row["record_id"] not in {r["record_id"] for r in view(h, path).json()["items"]}
    assert (
        push(
            dict(external_id="nap", source_version=NOW, deleted=True),
            expected_sequence=1,
            cursor_revision=5,
        ).json()["deleted"]
        == 1
    )


@pytest.mark.parametrize("source,value", [("steps", 1000), ("heart", 74)])
def test_automatic_double_gate_and_sample_validation(harness, source, value):
    h = harness
    path, svc = ready(h, source)
    h["settings"].automatic_observations = True
    assert permit(h, path, automatic=True).status_code == 200
    extra = dict(sample_count=9) if source == "heart" else {}
    one = item(value=value, **extra)
    two = item(external_id="overlap", value=value, **extra)
    b = page(one, two, mode="automatic", reviewed_ids=[])
    h["settings"].automatic_observations = False
    assert post(h, path + "/sync", b).status_code == 409
    h["settings"].automatic_observations = True
    assert post(h, path + "/sync", b | dict(items=[one | dict(value=-1)])).status_code == 422
    assert post(h, path + "/sync", b).json()["accepted"] == 2
    state = view(h, path).json()
    assert state["coverage"] == 1 and state["overlaps"] == 1
    if source == "steps":
        assert state["steps"] == 1000
    assert state["missing_days"] and state["items"][0]["automatic"]


def test_sync_rolls_back_before_ack_and_revoked_source_is_inert(harness, monkeypatch):
    h = harness
    path, svc = ready(h)
    permit(h, path)
    original = svc.history.add

    def fail(*args, **kw):
        row = original(*args, **kw)
        if row.kind == "sensor_receipt":
            raise OSError()
        return row

    monkeypatch.setattr(svc.history, "add", fail)
    b = page(item())
    assert post(h, path + "/sync", b).status_code == 503
    assert not view(h, path).json()["items"]
    monkeypatch.setattr(svc.history, "add", original)
    assert post(h, path + "/sync", b).status_code == 200
    svc.clock = lambda: NOW + 10 * DAY
    assert view(h, path).json()["stale"]


def test_competing_sensor_cursors(harness):
    h = harness
    if h["backend"] != "postgres":
        pytest.skip("PostgreSQL cursor row lock")
    path, _ = ready(h)
    permit(h, path)
    with ThreadPoolExecutor(2) as pool:
        codes = list(
            pool.map(
                lambda n: post(h, path + "/sync", page(item(external_id=str(n)))).status_code,
                [1, 2],
            )
        )
    assert sorted(codes) == [200, 409]


def test_deleted_sleep_does_not_return_with_backup_and_revoked_cursor(harness):
    from ada.models import User
    from ada.operations import deletion_ledger

    h = harness
    path, svc = ready(h)
    permit(h, path)
    assert post(h, path + "/sync", page(item(), item(external_id="other"))).status_code == 200
    old = {i["record_id"] for i in view(h, path).json()["items"]}
    one, two = old
    phrase = "independent synthetic observation recovery"
    with h["sessions"].begin() as db:
        wrapped = svc.history.export_keys(db.connection(), phrase)
        point = db.begin_nested()
        svc.history.erase(db, db.get(User, h["a_id"]), [db.get(HistoryRecord, (h["a_id"], one))])
        floor = deletion_ledger(db.connection())
        point.rollback()
    svc.history = History(TestVault())
    with h["sessions"].begin() as db:
        svc.history.recover(db.connection(), wrapped, phrase, floor)
    assert view(h, path).status_code == 409
    assert {x["record_id"] for x in view(h, path, manage=True).json()["items"]} == {two}
    access = h["client"].get(path + "/access", headers=h["a"]).json()
    assert not access["enabled"] and not access["next_cursor"]
    assert post(h, path + "/sync", page(item())).status_code == 409


def test_future_time_late_epoch_and_scope_fail_closed(harness):
    from test_speech_http import device

    h = harness
    path, _ = ready(h)
    permit(h, path)
    assert post(h, path + "/sync", page(item(source_version=NOW + 1))).status_code == 422
    assert post(h, path + "/sync", page(item(), expected_revision=2)).status_code == 409
    assert post(h, path + "/sync", page(item(), start=NOW - 60 * DAY)).status_code == 413
    assert post(h, path + "/sync", page(item(), start=NOW - DAY // 2)).status_code == 422
    assert post(h, path + "/sync", page(item(), reviewed_ids=["other"])).status_code == 422
    assert post(h, path + "/sync", page(item())).status_code == 200
    data = view(h, path).json()["items"][0]
    b = change(record_id=data["record_id"], action="delete", record_revision=1, review="confirm")
    assert post(h, path + "/review", b, "b").status_code == 404
    h["a"] = device(h)
    auth = h["app"].state.security
    auth.revoke(h["a_id"], auth.authenticate(h["a"]["Authorization"].split()[1]).credential_id)
    assert post(h, path + "/review", b).status_code == 401
