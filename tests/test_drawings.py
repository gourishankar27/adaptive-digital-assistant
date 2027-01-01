"""Examples attach to an existing source and never supply observation data."""

from uuid import uuid4

from sqlalchemy import func, select
from test_features import change, put, space
from test_night_memory import packet
from test_own_promises import say, start
from test_self_study import act as advance
from test_self_study import begin, create, page
from test_shelf import act, init

from ada.history_models import HistoryRecord


def allow(h, s):
    h["settings"].features += ",drawings"
    put(h, change(h, s, "drawings"))


def send(h, s, target, kind="piece", action="preview", who="a", code=200, **fields):
    data = packet(h, s, action, kind=kind, target=target, **fields)
    r = h["client"].post(f"/v1/scopes/{s}/drawings", headers=h.get(who, {}), json=data)
    assert r.status_code == code, r.text
    return r.json()


def test_no_arbitrary_art_or_implicit_storage(harness):
    h = harness
    s, _, _ = init(h)
    p = act(h, s)["items"][0]
    key = p["editions"][0]["id"]
    allow(h, s)
    send(h, s, key, who=None, code=401)
    send(h, s, key, who="b", code=404)
    send(h, space(h), key, code=404)
    send(h, s, key, kind="note", code=404)
    send(h, s, str(uuid4()), code=404)
    for fields in [
        dict(function="open()"),
        dict(unit="s"),
        dict(label="<script>"),
        dict(level=-1),
        dict(level=1001),
        dict(level=2.5),
        dict(level="NaN"),
        dict(points=[[1e80, 0]]),
        dict(shapes=[1] * 201),
        dict(href="https://example.invalid"),
        dict(sliders=[1, 2, 3, 4]),
    ]:
        send(h, s, key, code=422, **fields)
    p2 = send(h, s, key)
    assert not p2["saved"] and p2["alternative"].startswith("Example")
    send(h, s, key, action="keep", stamp=str(uuid4()), code=409)
    with h["sessions"]() as db:
        assert not db.scalar(
            select(func.count()).select_from(HistoryRecord).filter_by(kind="drawing")
        )
    put(h, change(h, s, "shelf", False))
    send(h, s, key, code=404)


def test_keep_review_remove_and_cascade(harness):
    h = harness
    s, _, _ = init(h)
    p = act(h, s)["items"][0]
    key = p["editions"][0]["id"]
    allow(h, s)
    old = send(h, s, key)
    kept = send(h, s, key, action="keep", function="delay", level=250, stamp=old["stamp"])
    assert kept["saved"] and kept["stamp"] != old["stamp"] and kept["level"] == 250
    send(h, s, key, action="keep", stamp=old["stamp"], code=409)
    assert send(h, s, key) == kept
    deleted = send(h, s, key, action="remove", stamp=kept["stamp"])
    assert not deleted["saved"]
    keep = send(h, s, key, action="keep", level=0, stamp=deleted["stamp"])
    assert keep["level"] == 0
    review = act(h, s, "review_remove", p)
    assert review["affected"] >= 2
    act(h, s, "remove", p, preview=review["preview"])
    send(h, s, key, code=404)


def test_note_and_normal_answer(harness):
    h = harness
    s, d, w = begin(h)
    (p,) = create(h, s, d)
    for _ in range(3):
        advance(h, s, "advance", p)
        (p,) = page(h, s)
    allow(h, s)
    note = p["notes"][0]["id"]
    assert send(h, s, note, "note")["function"] == "delay"
    put(h, change(h, s, "self_study", False))
    send(h, s, note, "note", code=404)


def test_answer_cannot_attach_to_private_or_missing_request(harness):
    h = harness
    c, s, f = start(h)
    allow(h, s)
    key = say(h, c, s, f, "The response is delayed.")
    assert send(h, s, key, "answer")["kind"] == "answer"
    rid = say(h, c, s, f, "A separate reply.", memory=False)
    send(h, s, rid, "answer", code=404)
