from uuid import UUID, uuid4

import pytest
from conftest import make_conversation, send
from sqlalchemy import select
from test_features import change, put, read, setup, space
from test_history import TestVault

from ada.errors import ServiceError
from ada.history import History
from ada.history_models import HistoryRecord
from ada.models import Conversation, User
from ada.operations import deletion_ledger


@pytest.fixture
def registry(monkeypatch):
    from ada.records import POLICIES, Data, Policy

    class Fact(Data):
        note: str

    monkeypatch.setitem(POLICIES, "synthetic", Policy(Fact, "Synthetic fixture", days=30))
    return Fact


def test_bounded_scoped_records_and_authority(harness, registry):
    from ada.records import Records, Ref

    h = harness
    one = setup(h)
    two = space(h)
    foreign = space(h, "personal", "b")
    feature = h["app"].state.features
    with feature.locked(None, one, owner=h["a_id"]) as (db, user):
        store = Records(feature.history, db, user, one)
        with pytest.raises(ServiceError):
            Records(feature.history, db, user, foreign)
        with pytest.raises(ServiceError):
            store.save("unregistered", {})
        with pytest.raises(ServiceError):
            store.save("synthetic", {"note": "x" * 131073})
        with pytest.raises(ServiceError):
            store.save("synthetic", {"note": "x", "version": 42})
        key = store.address("synthetic", ["2027-01-01", "Etc/UTC"])
        other = Records(feature.history, db, user, two)
        assert str(UUID(key)) == key != other.address("synthetic", ["2027-01-01", "Etc/UTC"])
        assert key == store.address("synthetic", ["2027-01-01", "Etc/UTC"])
        a = store.save("synthetic", registry(note="test canary"), anchor=key)
        assert store.open(a).note == "test canary"
        assert b"test canary" not in a.sealed
        with pytest.raises(ServiceError):
            other.open(a)
        with pytest.raises(ServiceError):
            other.save("synthetic", registry(note="x", sources=[Ref.record(a)]))
        with pytest.raises(ServiceError):
            store.save("synthetic", registry(note="conflict"), anchor=key)
        b = store.save("synthetic", registry(note="derived", sources=[Ref.record(a)]))
        with pytest.raises(ServiceError):
            store.save(
                "synthetic", registry(note="cycle", sources=[Ref.record(b)]), anchor=key, expected=1
            )
        assert a.revision == 1
        store.save("synthetic", registry(note="new"), anchor=key, expected=1)
        with pytest.raises(ServiceError):
            store.open(b)
        assert store.open(a).note == "new"


def test_reverse_graph_requires_real_edge_and_all_parents(harness, registry):
    from ada.records import Records, Ref, dependent_rows

    h = harness
    sid = setup(h)
    svc = h["app"].state.features
    with svc.locked(None, sid, owner=h["a_id"]) as (db, user):
        store = Records(svc.history, db, user, sid)
        a, b = [store.save("synthetic", registry(note=k)) for k in ("1", "2")]
        c = store.save("synthetic", registry(note="mixed", sources=[Ref.record(a), Ref.record(b)]))
        d = store.save("synthetic", registry(note="leaf", sources=[Ref.record(c)]))
        assert store.open(d).note == "leaf"
        roots = {("record", a.id)}
        rows = dependent_rows(db, user, svc.history, roots)
        assert {r.id for r in rows if r.kind == "synthetic"} == {c.id, d.id}
        assert len(rows) == 5
        assert not dependent_rows(db, user, svc.history, {("event", a.id)})
        link = next(r for r in rows if r.kind == "record_link")
        db.delete(link)
        db.flush()
        with pytest.raises(ServiceError):
            dependent_rows(db, user, svc.history, roots)
        with pytest.raises(ServiceError):
            store.open(d)


def test_restore_quarantines_grants_and_forgets_children(harness, registry):
    from ada.records import Records, Ref, dependent_rows

    h = harness
    scope = setup(h)
    put(h, change(h, scope))
    svc = h["app"].state.features
    password = "synthetic recovery material"
    with svc.locked(None, scope, owner=h["a_id"]) as (db, user):
        store = Records(svc.history, db, user, scope)
        a = store.save("synthetic", registry(note="a"))
        b = store.save("synthetic", registry(note="b", sources=[Ref.record(a)]))
        remaining = store.save("synthetic", registry(note="keep"))
        wrapped = svc.history.export_keys(db.connection(), password)
        point = db.begin_nested()
        rows = dependent_rows(db, user, svc.history, {("record", a.id)})
        svc.history.erase(db, user, [a, *rows])
        current = deletion_ledger(db.connection())
        point.rollback()
    restored = History(TestVault())
    with h["sessions"].begin() as db:
        restored.recover(db.connection(), wrapped, password, current)
    svc.history.vault = restored.vault
    with h["sessions"]() as db:
        assert db.get(HistoryRecord, (h["a_id"], a.id)) is None
        assert db.get(HistoryRecord, (h["a_id"], b.id)) is None
        user = db.get(User, h["a_id"])
        with pytest.raises(ServiceError):
            restored.add(db, user, scope, a.id, "synthetic", {"version": 1, "note": "again"})
        survivor = db.get(HistoryRecord, (h["a_id"], remaining.id))
        assert survivor.quarantined
        with pytest.raises(ServiceError):
            Records(restored, db, user, scope).open(survivor)
    state = read(h, scope)
    assert state["pause_choices"] and state["pause_background"]
    assert not state["features"][0]["effective"]


def test_preview_changes_when_child_is_replaced(harness, registry):
    from ada.chat_removal import apply, inspect_selection
    from ada.records import Records, Ref

    h = harness
    setup(h)
    cid, _ = make_conversation(h)
    rid = str(uuid4())
    assert send(h, cid, "synthetic origin", rid).status_code == 200
    svc = h["app"].state.features
    choice = dict(ids=[cid], keep=[], affected=[], forget=[])
    with svc.locked(None, owner=h["a_id"]) as (db, user):
        scope = db.get(Conversation, cid).scope_id
        store = Records(svc.history, db, user, scope)
        ref = Ref(kind="request", id=rid)
        child = store.save("synthetic", registry(note="linked", sources=[ref]))
        first = inspect_selection(db, user, choice, svc.history)
        assert first["summary"]["private_turns"] == 0
        assert first["summary"]["counts"]["derived_records"] == 1
        store.save(
            "synthetic", registry(note="changed", sources=[ref]), anchor=child.anchor, expected=1
        )
        second = inspect_selection(db, user, choice, svc.history)
        assert first["signature"] != second["signature"]
        assert second["summary"]["requests"] == [rid]
        apply(db, user, second, str(uuid4()), svc.history, 12)
        assert not list(db.scalars(select(HistoryRecord).where(HistoryRecord.scope_id == scope)))
        assert user.data_epoch == 0


def test_space_removal_requires_home_review_and_preserves_other_scopes(harness):
    from test_space_controls import confirm, review

    h = harness
    home = setup(h)
    project = space(h)
    destination = space(h, "personal")
    h["settings"].conversation_controls_enabled = True
    h["settings"].conversation_deletion_enabled = True
    put(h, change(h, home))
    put(h, change(h, project))
    old = review(h, space_id=home)
    assert "move_settings_home" in old["blockers"]
    confirm(h, old, 409)
    put(h, change(h, destination, "settings_home"))
    fresh = review(h, space_id=home)
    assert not fresh["blockers"] and fresh["counts"]["derived_records"] == 1
    confirm(h, fresh)
    assert read(h, project)["features"][0]["effective"]
    read(h, home, status=404)
    with h["sessions"]() as db:
        assert not list(db.scalars(select(HistoryRecord).filter_by(scope_id=home)))


def test_backup_preflight_rejects_broken_index(harness, registry):
    from ada.managed_backup import references
    from ada.operations import RecoveryError
    from ada.records import Records, Ref

    h = harness
    scope = setup(h)
    svc = h["app"].state.features
    with svc.locked(None, scope, owner=h["a_id"]) as (db, user):
        store = Records(svc.history, db, user, scope)
        a = store.save("synthetic", registry(note="source"))
        store.save("synthetic", registry(note="leaf", sources=[Ref.record(a)]))
        assert not references(db.connection(), svc.history)
        db.delete(db.scalar(select(HistoryRecord).filter_by(kind="record_link")))
        db.flush()
        with pytest.raises(RecoveryError):
            references(db.connection(), svc.history)
