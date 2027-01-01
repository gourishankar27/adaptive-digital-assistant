from uuid import uuid4

import pytest
from conftest import make_conversation, send
from sqlalchemy import select
from test_curiosity import scope_for
from test_features import change, put, read, setup, space
from test_memory import add, correct, note

from ada.models import Claim, ClaimSearch, Request
from ada.records import DAY


def begin(h, enabled=True):
    setup(h, "forget")
    cid, _ = make_conversation(h)
    s = scope_for(h, cid)
    h["settings"].conversation_deletion_enabled = True
    if enabled:
        put(h, change(h, s, "forget"))
    n = note(h, s)
    x = add(h, s, n).json()
    return s, x["id"], n, cid


def act(h, s, k, action="forget", status=200, *, body=None, who="a", approve=True):
    if body is None:
        st = read(h, s)
        body = dict(
            operation_id=str(uuid4()),
            expected_revision=st["revision"],
            epoch=st["epoch"],
            action=action,
        )

    def post(q):
        return h["client"].post(
            f"/v1/scopes/{s}/memory/{k}/review", headers=h[who] if who else {}, json=q
        )

    r = post(body)
    if approve and r.status_code == 200 and r.json().get("token") and not r.json()["blockers"]:
        body |= {"token": r.json()["token"], "expires": r.json()["expires"]}
        r = post(body)
    assert r.status_code == status, r.text
    return r.json(), body


def forgotten(h, s, status=200):
    r = h["client"].get(f"/v1/scopes/{s}/memory/forgotten", headers=h["a"])
    assert r.status_code == status, r.text
    return r.json()


def visible(h, s):
    r = h["client"].get(f"/v1/scopes/{s}/claims", headers=h["a"])
    assert r.status_code == 200, r.text
    return {x["id"] for x in r.json()}


def test_access_preview_and_recovery(harness):
    h = harness
    s, k, n, c = begin(h, False)
    act(h, s, k, who=None, status=401)
    act(h, s, k, who="b", status=404)
    act(h, s, k, status=404)
    put(h, change(h, s, "forget"))
    elsewhere = space(h)
    put(h, change(h, elsewhere, "forget"))
    act(h, elsewhere, k, status=404)
    preview, body = act(h, s, k, approve=False)
    assert preview["token"] and k in visible(h, s)
    bad = body | dict(expires=preview["expires"], token=str(uuid4()))
    act(h, s, k, body=bad, status=409)
    h["settings"].conversation_deletion_enabled = False
    act(h, s, k, status=403)
    h["settings"].conversation_deletion_enabled = True
    receipt, body = act(h, s, k)
    assert receipt["state"] == "hidden"
    assert act(h, s, k, body=body)[0] == receipt
    assert k not in visible(h, s)
    assert h["client"].get("/v1/claims/" + k, headers=h["a"]).status_code == 404
    assert add(h, s, n).status_code == 404  # Original evidence is inaccessible to ingestion.
    assert add(h, s, note(h, s)).status_code == 409
    assert add(h, elsewhere, note(h, elsewhere)).status_code == 201
    with h["sessions"]() as db:
        assert not db.scalar(select(Claim).where(Claim.id == k))
        assert not db.scalar(select(ClaimSearch).where(ClaimSearch.claim_id == k))
    put(h, change(h, s, "forget", False))
    assert k not in visible(h, s)
    forgotten(h, s, 404)
    put(h, change(h, s, "forget"))
    assert forgotten(h, s)["items"][0]["id"] == k
    assert act(h, s, k, "restore")[0]["state"] == "restored"
    assert k in visible(h, s) and not forgotten(h, s)["items"]


@pytest.mark.parametrize("days", [29, 31])
def test_expiry(harness, days):
    h = harness
    s, k, _, _ = begin(h)
    f = h["app"].state.features.forget
    instant = f.clock()
    f.clock = lambda: instant
    act(h, s, k)
    instant += DAY * days
    if days == 29:
        assert not forgotten(h, s)["items"][0]["expired"]
        act(h, s, k, "restore")
        assert k in visible(h, s)
    else:
        act(h, s, k, "restore", 410)
        assert k not in visible(h, s)
        f.expire(h["a_id"], s)
        assert k not in visible(h, s)
        with h["sessions"]() as db:
            assert not db.connection().execute(select(Claim.id).where(Claim.id == k)).first()


def test_erase_and_explicit_release(harness):
    h = harness
    s, k, n, c = begin(h)
    act(h, s, k)
    preview, body = act(h, s, k, "erase", approve=False)
    assert preview["token"] and not preview["blockers"]
    receipt, approved = act(h, s, k, "erase")
    assert receipt["state"] == "erased"
    assert act(h, s, k, body=approved)[0] == receipt
    assert k not in visible(h, s)
    assert add(h, s, n).status_code == 404  # Original evidence is inaccessible to ingestion.
    block = forgotten(h, s)["blocks"][0]
    assert "Python" not in str(block)
    act(h, s, block["id"], "release")
    assert add(h, s, n).status_code == 201
    act(h, s, k, "restore", 404)


def test_conflict_and_stale_recovery(harness):
    h = harness
    s, k, n, c = begin(h)
    act(h, s, k)
    initial, body = act(h, s, k, "restore", approve=False)
    other = add(h, s, note(h, s, "Now Java."), value="Java").json()["id"]
    act(h, s, k, body=body | dict(expires=initial["expires"], token=initial["token"]), status=409)
    assert act(h, s, k, "restore")[0]["blockers"]
    assert visible(h, s) == {other}
    assert correct(h, {"id": k}, note(h, s, "I prefer C.")).status_code == 404


def test_mid_generation(harness):
    from ada.providers import Completion

    h = harness
    s, k, n, cid = begin(h)

    def complete(messages):
        assert any("Python" in row["content"] for row in messages)
        act(h, s, k)
        return Completion("Would use withdrawn fact.", "scripted")

    h["provider"].complete = complete
    rid = str(uuid4())
    for _ in range(2):
        assert send(h, cid, "What is my preferred language?", rid).status_code == 409
    with h["sessions"]() as db:
        assert db.get(Request, (h["a_id"], rid)).status == "failed"


@pytest.mark.parametrize("finish", ["forget", "restore", "erase"])
def test_replay_independent_floor_on_earlier_snapshot(harness, finish):
    """Use a real migrated database transaction plus savepoint as the older image."""
    from ada.forget import ForgetAction
    from ada.history import check_ledger
    from ada.memory_visibility import recovery
    from ada.models import User
    from ada.operations import RecoveryError, deletion_ledger
    from ada.records import Records

    h = harness
    sid, k, n, cid = begin(h)
    f = h["app"].state.features
    unrelated = add(
        h, sid, note(h, sid, "I use copper."), predicate="metal", value="copper"
    ).json()["id"]
    password = "isolated-restore-fixture"
    with h["sessions"].begin() as db, recovery(db):
        conn = db.connection()
        before = deletion_ledger(conn)
        key = f.history.export_keys(conn, password)
        save = db.begin_nested()
        user = db.get(User, h["a_id"])
        state = f.snapshot(db, user, sid)
        for action in ["forget"] if finish == "forget" else ["forget", finish]:
            service = f.forget
            body = ForgetAction(
                operation_id=uuid4(),
                expected_revision=state.revision,
                epoch=state.epoch,
                action=action,
            )
            s = Records(f.history, db, user, sid)
            preview = service.review(s, k, body)
            assert not preview.blockers
            service.review(
                s, k, body.model_copy(update={"token": preview.token, "expires": preview.expires})
            )
        after = deletion_ledger(conn)
        assert "Python" not in str(after)
        with pytest.raises(RecoveryError):
            check_ledger(before, after)
        save.rollback()
        assert conn.execute(select(Claim.id).filter_by(id=k)).first()
        f.history.recover(conn, key, password, after)
        from ada.history_models import HistoryRecord

        assert bool(conn.execute(select(Claim.id).filter_by(id=k)).first()) == (finish != "erase")
        assert bool(conn.execute(select(ClaimSearch.claim_id).filter_by(claim_id=k)).first()) == (
            finish == "restore"
        )
        assert bool(
            conn.execute(select(HistoryRecord.id).filter_by(kind="memory_hidden", anchor=k)).first()
        ) == (finish == "forget")
        assert conn.execute(select(Claim.id).filter_by(id=unrelated)).first()


def test_two_concurrent_confirmations_and_correction_chain(harness):
    from concurrent.futures import ThreadPoolExecutor

    h = harness
    s, k, n, c = begin(h)
    revised = correct(h, {"id": k}, note(h, s, "I prefer Java.")).json()
    current = revised["id"]
    result, body = act(h, s, current, approve=False)
    approved = body | dict(token=result["token"], expires=result["expires"])
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: act(h, s, current, body=approved)[0], range(2)))
    assert all(x["state"] == "hidden" for x in responses)
    assert len(forgotten(h, s)["items"]) == 1
    assert act(h, s, current, "erase")[0]["blockers"] == ["preserve_correction_chain"]
    assert act(h, s, current, "restore")[0]["state"] == "restored"
    assert h["client"].get("/v1/claims/" + k, headers=h["a"]).json()["status"] == "superseded"


def test_chat_cleanup_while_hidden(harness):
    from test_chat_library import call

    from ada.models import SourceVersion

    h = harness
    s, k, n, cid = begin(h)
    h["settings"].conversation_controls_enabled = True
    text = "I use a copper frame."
    assert send(h, cid, text).status_code == 200
    with h["sessions"]() as db:
        v = db.scalar(select(SourceVersion).filter_by(content=text))
        version = dict(id=v.id, content=v.content)
    linked = add(h, s, version, predicate="frame", value="copper").json()["id"]
    act(h, s, linked)
    p = call(h, "/preview", dict(operation_id=str(uuid4()), ids=[cid]))
    assert not p["blockers"]
    call(h, "/confirm", dict(operation_id=p["operation_id"], token=p["token"]))
    assert not forgotten(h, s)["items"]
    assert k in visible(h, s)
    act(h, s, linked, "restore", status=404)


def test_source_and_retrieval_are_not_reused_after_hiding(harness):
    from test_finder import find

    from ada.models import SourceVersion

    h = harness
    s, k, n, cid = begin(h)
    h["settings"].features = "forget,search"
    put(h, change(h, s, "search"))
    assert send(h, cid, "Here is a different idea.").status_code == 200
    marker = "I am collecting teal widgets."
    assert send(h, cid, marker).status_code == 200
    with h["sessions"]() as db:
        source = db.scalar(select(SourceVersion).filter_by(content=marker))
        version = dict(id=source.id, content=marker)
    ident = add(h, s, version, predicate="collection", value="teal widgets").json()["id"]
    assert find(h, s, "widgets")["items"]
    act(h, s, ident)
    assert not find(h, s, "widgets", kinds=["memory", "chat"])["items"]
    assert send(h, cid, "Any reflections?").status_code == 200
    assert marker not in str(h["provider"].calls[-1])
    assert marker in h["client"].get(f"/v1/conversations/{cid}/events", headers=h["a"]).text
    assert k in visible(h, s)


def test_stale_erase_never_reaches_extra_turns_without_preview(harness):
    h = harness
    sid, k, n, cid = begin(h)
    assert send(h, cid, "What is my preferred language?").status_code == 200
    act(h, sid, k)
    panel, body = act(h, sid, k, "erase", approve=False)
    assert panel["affected"]
    assert send(h, cid, "An independent later turn.").status_code == 200
    act(h, sid, k, body=body | dict(expires=panel["expires"], token=panel["token"]), status=409)
    assert (
        "independent later"
        in h["client"].get(f"/v1/conversations/{cid}/events", headers=h["a"]).text
    )
