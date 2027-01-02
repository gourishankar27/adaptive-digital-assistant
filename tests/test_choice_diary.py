"""A live, encrypted-source diary. No copied content, ambient scopes or claimed delivery."""

from uuid import uuid4

from sqlalchemy import select
from test_features import change, put, read
from test_shared_reading import finding, post, records, session
from test_shelf import PIECE, act, init

from ada.history_models import HistoryRecord
from ada.records import Records


def page(h, sid, status=200, who="a", **params):
    r = h["client"].get(f"/v1/scopes/{sid}/choices", params=params, headers=h.get(who, {}))
    assert r.status_code == status, r.text
    return r.json()


def test_choices_access_delete_and_switch(harness):
    h = harness
    sid, _, _ = init(h)
    made = act(h, sid)["items"][0]
    before = records(h, sid)
    page(h, sid, 401, None)
    page(h, sid, 404, "b")
    first = page(h, sid)
    assert first["scope_id"] == sid and first["revision"] == read(h, sid)["revision"]
    assert any(x["kind"] == "made" and PIECE["title"] in x["text"] for x in first["items"])
    assert records(h, sid) == before
    with h["sessions"]() as db:
        for data in db.scalars(select(HistoryRecord.sealed).filter_by(scope_id=sid)):
            assert PIECE["title"].encode() not in data
    put(h, change(h, sid, "shelf", False))
    assert PIECE["title"] not in str(page(h, sid))
    put(h, change(h, sid, "shelf"))
    token = act(h, sid, "review_remove", made)["preview"]
    act(h, sid, "remove", made, preview=token)
    assert PIECE["title"] not in str(page(h, sid))
    put(h, change(h, sid, "mind", False))
    page(h, sid, 404)


def test_newest_choices_reuse_real_undo(harness):
    h = harness
    cid, sid, f, m = session(h)
    words = "I build model boats."
    m.findings = [
        finding("fact", words, "hobby"),
        finding(
            "curiosity", words, "Boats", "What keeps a model boat upright?", category="interests"
        ),
        finding(
            "view",
            words,
            "Stable hulls help models",
            reason="A wider base can improve stability.",
            stance="supports",
        ),
    ]
    rid = post(h, cid, sid, words)
    assert f.readings.wait(h["a_id"], rid, 15)
    contrary = "Both hulls rolled in the same wind."
    m.findings = [
        finding(
            "view",
            contrary,
            "Stable hulls help models",
            stance="challenges",
            reason="The new trial showed no difference.",
        )
    ]
    assert f.readings.wait(h["a_id"], post(h, cid, sid, contrary), 15)
    m.findings = []
    assert f.readings.wait(h["a_id"], post(h, cid, sid, "Thanks."), 15)
    data = page(h, sid)
    rows = data["items"]
    assert {"saved", "wondered", "view", "declined", "changed"} <= {x["kind"] for x in rows}
    assert all(x["reason"].strip() and x["text"].strip() for x in rows)
    assert [x["at"] for x in rows] == sorted((x["at"] for x in rows), reverse=True)
    top = page(h, sid, limit=1)
    assert top["items"] == rows[:1]
    assert page(h, sid, before=top["next"])["items"] == rows[1:]
    page(h, sid, 404, before=str(uuid4()))
    undo = next(x["undo"] for x in rows if x["kind"] == "saved")
    assert undo["reversible"] and undo["detail"] == words
    url = f"/v1/scopes/{sid}/changes/{undo['id']}/reverse"
    body = dict(operation_id=str(uuid4()), epoch=data["epoch"], expected_revision=data["revision"])
    preview = h["client"].post(url, headers=h["a"], json=body).json()
    assert preview["state"] == "preview"
    done = h["client"].post(
        url, headers=h["a"], json=body | dict(token=preview["token"], expires=preview["expires"])
    )
    assert done.is_success, done.text
    assert words not in str(page(h, sid))


def test_abstention_and_authorization_are_not_delivery(harness):
    h = harness
    _, sid, f, _ = session(h)
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        s = Records(f.history, db, user, sid)
        for outcome in ("eligible", "authorized", "abstained", "rendered"):
            f.initiative.observe(s, "ideas", outcome, "model", [])
    data = page(h, sid)["items"]
    assert [x["kind"] for x in data].count("offered") == 1
    assert [x["kind"] for x in data].count("declined") == 1
    assert len(data) == 2
    put(h, change(h, sid, "ideas", False))
    assert not page(h, sid)["items"]
