from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from conftest import make_conversation, send
from sqlalchemy import select
from test_curiosity import scope_for
from test_features import change, put, read, setup, space
from test_memory import add, correct, note

from ada.models import SourceVersion


def start(h):
    setup(h, "forget,memory_changes")
    cid, _ = make_conversation(h)
    sid = scope_for(h, cid)
    h["settings"].conversation_deletion_enabled = True
    put(h, change(h, sid, "forget"))
    put(h, change(h, sid, "memory_changes"))
    return cid, sid


def page(h, sid, who="a", status=200, **filters):
    res = h["client"].get(
        "/v1/me/memory-changes", params=dict(scope_id=sid, **filters), headers=h[who] if who else {}
    )
    assert res.status_code == status, res.text
    return res.json()


def undo(h, sid, ident, body=None, status=200):
    if not body:
        state = read(h, sid)
        body = dict(
            operation_id=str(uuid4()), epoch=state["epoch"], expected_revision=state["revision"]
        )
    r = h["client"].post(f"/v1/scopes/{sid}/changes/{ident}/reverse", headers=h["a"], json=body)
    assert r.status_code == status, r.text
    out = r.json()
    if out.get("token"):
        body = body | dict(token=out["token"], expires=out["expires"])
    return out, body


def test_permissions_sources_and_reversal(harness):
    h = harness
    cid, sid = start(h)
    page(h, sid, None, 401)
    page(h, sid, "b", 404)
    other_space = space(h)
    assert not page(h, other_space)["items"]
    put(h, change(h, other_space, "memory_changes", False))
    page(h, other_space, status=404)
    page(h, sid, conversation_id=uuid4(), status=404)
    assert not page(h, sid)["items"]
    text = "I work with lunar relays."
    assert send(h, cid, text).status_code == 200
    with h["sessions"]() as db:
        source = db.scalar(select(SourceVersion).filter_by(content=text))
        origin = dict(id=source.id, content=text)
    k = add(h, sid, origin, predicate="topic", value="lunar relays").json()["id"]
    other = add(h, sid, note(h, sid)).json()["id"]
    assert page(h, sid)["total"] == 2
    (item,) = page(h, sid, conversation_id=cid)["items"]
    assert item["reversible"] and item["target"] == k and item["cause"] == "added"
    preview, packet = undo(h, sid, item["id"])
    assert preview["token"] and preview["state"] == "preview"
    assert h["client"].get("/v1/claims/" + k, headers=h["a"]).status_code == 200
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: undo(h, sid, item["id"], packet)[0], range(2)))
    assert all(r["state"] == "reversed" for r in results)
    assert h["client"].get("/v1/claims/" + k, headers=h["a"]).status_code == 404
    assert h["client"].get("/v1/claims/" + other, headers=h["a"]).status_code == 200
    result = page(h, sid, conversation_id=cid)
    assert "lunar relays" not in str(result)
    assert any(r["cause"] == "reversed" for r in result["items"])
    put(h, change(h, sid, "memory_changes", False))
    page(h, sid, status=404)
    undo(h, sid, item["id"], packet, 404)


def test_later_correction_and_expired_preview_win(harness):
    h = harness
    _, sid = start(h)
    k = add(h, sid, note(h, sid)).json()["id"]
    change_id = page(h, sid)["items"][0]["id"]
    preview, packet = undo(h, sid, change_id)
    undo(h, sid, change_id, packet | {"expires": 1}, 409)
    replacement = correct(h, {"id": k}, note(h, sid, "I use Java.")).json()
    undo(h, sid, change_id, packet, 409)
    assert h["client"].get("/v1/claims/" + replacement["id"], headers=h["a"]).status_code == 200
    assert not any(r["reversible"] for r in page(h, sid)["items"] if r["target"] == k)


def test_ledger_rollback_and_cleanup(harness, monkeypatch):
    from test_forget import act, visible

    from ada.errors import ServiceError
    from ada.models import Claim
    from ada.records import DAY

    h = harness
    _, sid = start(h)
    f = h["app"].state.features
    n = note(h, sid)

    def rollback(*args):
        raise ServiceError(409, "test_conflict")

    with monkeypatch.context() as patch:
        patch.setattr(f.changes, "remember", rollback)
        assert add(h, sid, n).status_code == 409
        assert not visible(h, sid)
    k = add(h, sid, n).json()["id"]
    act(h, sid, k)
    assert {a["cause"] for a in page(h, sid)["items"]} == {"hidden", "added"}
    act(h, sid, k, "restore")
    assert "restored" in {a["cause"] for a in page(h, sid)["items"]}
    act(h, sid, k)
    instant = f.forget.clock() + DAY * 31
    f.forget.clock = lambda: instant
    f.forget.expire(h["a_id"], sid)
    with h["sessions"]() as db:
        assert not db.connection().execute(select(Claim.id).where(Claim.id == k)).first()
    assert not page(h, sid)["items"]


def test_reconcile_five_hundred(harness):
    from ada.models import Claim

    h = harness
    _, sid = start(h)
    k = add(h, sid, note(h, sid)).json()["id"]
    with h["sessions"].begin() as db:
        template = db.get(Claim, k)
        values = {
            col.name: getattr(template, col.name)
            for col in Claim.__table__.columns
            if col.name not in ("id", "write_hash", "predicate")
        }
        claims = [
            Claim(**values, id=str(uuid4()), write_hash=f"{i:064x}", predicate=f"tool_{i}")
            for i in range(499)
        ]
        db.add_all(claims)
        db.flush()
        for c in claims:
            h["app"].state.features.changes.claim(db, c, "added")
        live = set(db.scalars(select(Claim.id).filter_by(scope_id=sid)))
    events = [r for off in range(0, 500, 40) for r in page(h, sid, offset=off)["items"]]
    assert len(events) == len(live) == 500
    assert all(r["reversible"] for r in events)
    assert {r["target"] for r in events} == live


def test_dependency_order_and_cycle(harness):
    import pytest

    from ada.errors import ServiceError
    from ada.models import User
    from ada.records import KeptIdea, Records, Ref

    h = harness
    _, sid = start(h)
    h["settings"].features += ",mind,said_by,ideas"
    for grant in ("mind", "said_by", "ideas"):
        put(h, change(h, sid, grant))
    f = h["app"].state.features
    with h["sessions"].begin() as db:
        s = Records(f.history, db, db.get(User, h["a_id"]), sid)
        a = s.save("kept_idea", KeptIdea(text="one"))
        b = s.save("kept_idea", KeptIdea(text="two", sources=[Ref.record(a)]))
        c = s.save("kept_idea", KeptIdea(text="three", sources=[Ref.record(b)]))
        with pytest.raises(ServiceError):
            s.save(
                "kept_idea",
                KeptIdea(text="cycle", sources=[Ref.record(c)]),
                anchor=a.anchor,
                expected=1,
            )
    ids = {r["detail"]: r["id"] for r in page(h, sid)["items"]}
    undo(h, sid, ids["one"], status=409)
    for label in ("three", "two", "one"):
        _, packet = undo(h, sid, ids[label])
        assert undo(h, sid, ids[label], packet)[0]["state"] == "reversed"
    assert all(not i["reversible"] for i in page(h, sid)["items"])
