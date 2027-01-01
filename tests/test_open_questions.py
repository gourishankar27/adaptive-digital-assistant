"""A generated question can occupy the same single slot as a legacy question."""

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from conftest import make_conversation
from test_companion import turn
from test_curiosity import enabled, policy, scope_for
from test_features import change, put, read, setup
from test_windows_coaching import annotate

from ada.providers import Completion

LINE = "I have started experimenting with origami structures this term."
ASK = "Which origami shapes change most when folded twice?"


class Writer:
    def __init__(self):
        self.calls = 0
        self.result = dict(
            action="ask",
            subject="origami",
            area="interests",
            question=ASK,
            why="Explore the geometry of folds.",
            links=[],
        )

    def complete(self, messages, schema, **kwargs):
        self.calls += 1
        return Completion(json.dumps({"choice": self.result}), "scripted")


def begin(h, *, allow=True):
    setup(h, "curiosity_open,said_by")
    cid, _ = make_conversation(h)
    sid = scope_for(h, cid)
    h["provider"].complete = lambda _: Completion("A useful starting point.", "script")
    for key in ("mind", "said_by", "curiosity_open"):
        put(h, change(h, sid, key))
    if allow:
        enabled(h, frequency="every_reply")
    f = h["app"].state.features
    f.generation.provider = w = Writer()
    return cid, sid, w


def write(h, c, s, text=LINE):
    rid, _ = turn(h, c, text)
    annotate(h, c, s, rid, text, "typed")
    return rid


def do(h, s, action="consider", who="a", code=200, **values):
    rev = read(h, s)["revision"]
    b = dict(operation_id=str(uuid4()), epoch=0, expected_revision=rev, action=action, **values)
    r = h["client"].post(f"/v1/scopes/{s}/interests", headers=h.get(who, {}), json=b)
    if code:
        assert r.status_code == code, r.text
    return r.json() if code else r.status_code


def page(h, s):
    r = h["client"].get(f"/v1/scopes/{s}/interests", headers=h["a"])
    assert r.status_code == 200
    return r.json()


def test_unknown_or_unsuitable_request_no_inference(harness):
    h = harness
    c, s, w = begin(h, allow=False)
    rid = write(h, c, s)
    do(h, s, request_id=rid, who=None, code=401)
    do(h, s, request_id=rid, who="b", code=404)
    assert not do(h, s, request_id=rid)["asked"]
    enabled(h, frequency="every_reply")
    for text in (
        "I need to vent about origami.",
        "Goodbye, I am done with origami.",
        "I am upset about my family.",
    ):
        assert not do(h, s, request_id=write(h, c, s, text))["asked"]
    assert w.calls == 0


def test_one_question_race_feedback_pin_and_quiet(harness):
    h = harness
    c, s, w = begin(h)
    rid = write(h, c, s)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: do(h, s, request_id=rid, code=None), range(2)))
    assert sorted(results) in ([200, 409], [200, 200])
    (item,) = page(h, s)["items"]
    assert item["question"] == ASK and item["asked_at"]
    assert not do(h, s, request_id=rid)["asked"]
    for op, weight in (("more", 1.5), ("less", 0.75), ("pin", 0.75), ("quiet", 0.75)):
        b = dict(item_id=item["id"], revision=item["revision"])
        (item,) = do(h, s, op, **b)["items"]
        assert item["weight"] == weight
        do(h, s, op, **b, code=409)
    assert item["pinned"] and item["quiet"]
    p = h["client"].post("/v1/personalities", headers=h["a"], json={}).json()
    other = (
        h["client"]
        .post("/v1/conversations", headers=h["a"], json={"personality_id": p["id"], "scope_id": s})
        .json()["id"]
    )
    w.result.update(
        subject="paper folding",
        question="Which paper folding patterns could be interesting to explore?",
    )
    assert not do(
        h, s, request_id=write(h, other, s, "I am exploring paper folding with patterns.")
    )["asked"]
    assert len(page(h, s)["items"]) == 1
    policy(h, enabled=False)
    assert not page(h, s)["items"]


@pytest.mark.parametrize("choice", ["keep", "retire", "abstain", "private", "unrelated"])
def test_may_say_nothing(harness, choice):
    h = harness
    c, s, w = begin(h)
    if choice == "abstain":
        w.result = None
    elif choice == "private":
        w.result["question"] = "Which origami shapes does your doctor prefer?"
    elif choice == "unrelated":
        w.result["subject"] = "weather"
    else:
        w.result["action"] = "keep"
    r = do(h, s, request_id=write(h, c, s), code=None)
    assert r == (502 if choice == "private" else 200)
    items = page(h, s)["items"]
    assert not any(i["asked_at"] for i in items)
    if choice == "retire":
        w.result = dict(action="retire", links=[items[0]["id"]])
        do(h, s, request_id=write(h, c, s, "I am learning another type of origami structure."))
        assert not page(h, s)["items"]


def test_weekly_blank_collection_in_leased_window(harness):
    from test_background import advance, set_up

    h = harness
    _, s, w = begin(h)
    f = h["app"].state.features
    b, t = set_up(h, s, f)
    advance(b, t)
    assert b.tick()
    assert not b.tick()
    (item,) = page(h, s)["items"]
    assert item["question"] == ASK and item["asked_at"] is None


def test_deleting_origin_clears_the_question_and_presentation(harness):
    from sqlalchemy import select

    from ada.chat_removal import apply, inspect_selection
    from ada.history_models import HistoryRecord

    h = harness
    c, s, _ = begin(h)
    f = h["app"].state.features
    assert do(h, s, request_id=write(h, c, s))["asked"]
    with f.locked(None, owner=h["a_id"]) as (db, user):
        review = inspect_selection(
            db, user, dict(ids=[c], keep=[], affected=[], forget=[]), f.history
        )
        apply(db, user, review, str(uuid4()), f.history, 12)
        assert not db.scalar(select(HistoryRecord.id).filter_by(owner_id=user.id, kind="interest"))
        assert not db.scalar(
            select(HistoryRecord.id).filter_by(owner_id=user.id, kind="interest_visit")
        )


def test_no_competition_or_repeating_an_answered_question(harness):
    from ada.models import Request

    h = harness
    c, s, w = begin(h)
    f = h["app"].state.features
    rid = write(h, c, s)
    with f.locked(None, s, owner=h["a_id"]) as (db, user):
        r = db.get(Request, (user.id, rid))
        assert f.initiative.reserve(db, user, r, s, "goal", "test", str(uuid4()))
    assert not do(h, s, request_id=rid)["asked"] and w.calls == 0
    h["provider"].complete = lambda _: Completion(
        "Origami shapes change most when folded twice.", "script"
    )
    assert not do(h, s, request_id=write(h, c, s))["items"]
