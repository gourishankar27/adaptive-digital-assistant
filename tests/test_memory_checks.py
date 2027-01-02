from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from sqlalchemy import select
from test_features import change, put, read, space
from test_forget import visible
from test_memory import add, correct, note
from test_memory_changes import page, start, undo
from test_moves import queue

from ada.memory_checks import BATCH, problem
from ada.models import Claim


def begin(h):
    _, sid = start(h)
    h["settings"].features += ",memory_checks,moves,status"
    for key in ("memory_checks", "status", "moves"):
        put(h, change(h, sid, key))
    return sid


def checks(h, sid, who="a", status=200):
    r = h["client"].get(f"/v1/scopes/{sid}/memory/checks", headers=h.get(who, {}))
    assert r.status_code == status, r.text
    return r.json()


def action(h, sid, what="scan", **extra):
    state = read(h, sid)
    return dict(
        operation_id=str(uuid4()),
        epoch=state["epoch"],
        expected_revision=state["revision"],
        action=what,
        **extra,
    )


def commit(h, sid, body, status=200):
    r = h["client"].post(f"/v1/scopes/{sid}/memory/checks", headers=h["a"], json=body)
    assert r.status_code == status, r.text
    return r.json()


def test_scan_access_idempotency_and_restore(harness):
    h = harness
    sid = begin(h)
    checks(h, sid, None, 401)
    checks(h, sid, "b", 404)
    other_space = space(h)
    assert not checks(h, other_space)["items"]
    put(h, change(h, other_space, "memory_checks", False))
    checks(h, other_space, status=404)
    first = add(h, sid, note(h, sid)).json()["id"]
    other = add(h, sid, note(h, sid, "I prefer Java."), value="Java").json()["id"]
    op = action(h, sid)
    with ThreadPoolExecutor(2) as pool:
        scans = list(pool.map(lambda _: commit(h, sid, op), range(2)))
    assert scans[1] == scans[0]
    (finding,) = checks(h, sid)["items"]
    assert finding["code"] == "conflict" and set(x["id"] for x in finding["facts"]) == {
        first,
        other,
    }
    assert len([x for x in queue(h, sid)["items"] if x["source"] == "repair"]) == 1
    hide = action(h, sid, "hide", finding=finding["id"], target=first)
    review = commit(h, sid, hide)["impact"]
    assert first in visible(h, sid)
    commit(h, sid, hide | dict(token=str(uuid4()), expires=review["expires"]), 409)
    approved = hide | dict(token=review["token"], expires=review["expires"])
    assert commit(h, sid, approved)["impact"]["state"] == "hidden"
    assert commit(h, sid, approved)["impact"]["state"] == "hidden"
    assert first not in visible(h, sid) and other in visible(h, sid)
    assert not checks(h, sid)["items"]
    record = next(x for x in page(h, sid)["items"] if x["cause"] == "repaired")
    preview, packet = undo(h, sid, record["id"])
    assert "restore" in preview["reason"].lower()
    undo(h, sid, record["id"], packet)
    assert {first, other} <= visible(h, sid)


def test_dismissal_and_changed_finding(harness):
    h = harness
    sid = begin(h)
    old = add(h, sid, note(h, sid), predicate="plan", value="2026-02-30").json()
    commit(h, sid, action(h, sid))
    f = checks(h, sid)["items"][0]
    assert f["code"] == "invalid_date"
    body = action(h, sid, "hide", finding=f["id"], target=old["id"])
    preview = commit(h, sid, body)["impact"]
    commit(h, sid, action(h, sid, "dismiss", finding=f["id"]))
    assert not commit(h, sid, action(h, sid))["items"]
    correct(h, old, note(h, sid, "I planned 2026-02-31."), value="2026-02-31")
    commit(h, sid, body | dict(token=preview["token"], expires=preview["expires"]), 409)
    assert commit(h, sid, action(h, sid))["items"][0]["id"] != f["id"]
    put(h, change(h, sid, "memory_checks", False))
    checks(h, sid, status=404)


def test_bounded_two_thousand(harness):
    from ada.search import index_claim

    h = harness
    sid = begin(h)
    key = add(h, sid, note(h, sid)).json()["id"]
    with h["sessions"].begin() as db:
        template = db.get(Claim, key)
        fields = {
            col.name: getattr(template, col.name)
            for col in Claim.__table__.columns
            if col.name not in ("id", "write_hash", "predicate", "value")
        }
        for i in range(1999):
            c = Claim(
                **fields,
                id=str(uuid4()),
                write_hash=f"{i:064x}",
                predicate=f"anniversary_{i}",
                value="2026-02-30" if i < 50 else "March 5 every year",
            )
            db.add(c)
            db.flush()
            index_claim(db, c)
    pos = None
    for i in range(2000 // BATCH):
        if i == 10:
            pos = checks(h, sid)["cursor"]
        report = commit(h, sid, action(h, sid, cursor=pos))
        assert report["checked"] == (i + 1) * BATCH
        pos = report["cursor"]
    assert pos is None and report["total"] == 50
    assert all(x["code"] == "invalid_date" for x in report["items"])
    with h["sessions"]() as db:
        assert len(list(db.scalars(select(Claim.id).filter_by(scope_id=sid)))) == 2000


def test_not_all_names_or_repetitions_are_problems():
    assert problem("birthday", "May 1 every year", 0) is None
    assert problem("task", "2026-02-31", 0) == "invalid_date"
    assert problem("topic", "…", 0) == "fragment"
    assert problem("plan", "2000-01-01", 1790000000000) == "elapsed"
    assert problem("plan", "2000-01-01 every year", 1790000000000) is None
    assert problem("notes", "As an AI language model, I cannot", 0) == "assistant"


def test_paired_evidence_controls_and_missing_index(harness):
    from sqlalchemy import delete

    from ada.memory_checks import inspect_pair
    from ada.models import ClaimSearch

    h = harness
    sid = begin(h)
    old = add(h, sid, note(h, sid)).json()["id"]
    with h["sessions"].begin() as db:
        db.execute(delete(ClaimSearch).where(ClaimSearch.claim_id == old))
    (item,) = commit(h, sid, action(h, sid))["items"]
    assert (
        item["code"] == "broken"
        and not item["facts"][0]["quote"]
        and not item["facts"][0]["can_hide"]
    )
    for i in range(50):

        def sample(entity, value="Blue"):
            return (
                Claim(
                    id=str(uuid4()),
                    subject="Sam",
                    subject_entity_id=entity,
                    predicate="home_city",
                    value=value,
                    kind="fact",
                    valid_from=i,
                ),
            )

        left = sample(str(uuid4()))
        assert inspect_pair(left, sample(str(uuid4()), "Red")) is None
        assert inspect_pair(left, sample(None)) == "identity"
        assert inspect_pair(left, sample(left[0].subject_entity_id, "Red")) == "conflict"
        assert inspect_pair(left, sample(left[0].subject_entity_id)) == "duplicate"
        assert problem("anniversary", f"{2025 + i}-08-22 every year", 1790000000000) is None
        assert problem("anniversary", f"{2025 + i}-02-30", 1790000000000) == "invalid_date"


def test_capacity_is_reusable(harness, monkeypatch):
    from ada import memory_checks

    monkeypatch.setattr(memory_checks, "MAX_FINDINGS", 1)
    h = harness
    sid = begin(h)
    add(h, sid, note(h, sid), predicate="plan", value="2026-02-30")
    first = commit(h, sid, action(h, sid))["items"][0]
    add(h, sid, note(h, sid), predicate="project", value="2026-02-31")
    assert commit(h, sid, action(h, sid), 409)["detail"] == "repair_capacity"
    commit(h, sid, action(h, sid, "dismiss", finding=first["id"]))
    (item,) = commit(h, sid, action(h, sid))["items"]
    assert item["id"] != first["id"]
