"""Synthetic tests of prospective predictions, origin records and withdrawals."""

import json
from uuid import uuid4

import pytest
from test_features import change, put, read
from test_self_study import act, create
from test_self_study import begin as desk

from ada.errors import ServiceError
from ada.providers import Completion

ROVER = "Why does the rover slow down?"
PLAN = dict(
    metric="Encoder latency",
    unit="ms",
    conditions="Same load on a level track",
    stop="Stop if the rover stalls.",
    rivals=[
        dict(explanation="The wheel slips on the track", low=10, high=35),
        dict(explanation="The processor is oversubscribed", low=80, high=200),
    ],
)


class Script:
    def __init__(self):
        self.hook = lambda: None
        self.plan = PLAN
        self.calls = []

    def complete(self, messages, schema, **kw):
        assert "untrusted" in messages[0]["content"].lower()
        self.calls.append(json.loads(messages[-1]["content"])["items"])
        self.hook()
        return Completion(
            json.dumps(
                self.plan
                | {"conditions": self.calls[-1].get("conditions", self.plan["conditions"])}
            ),
            "synthetic",
        )


def init(h):
    sid, d, w = desk(h)
    h["settings"].features += ",notebook"
    put(h, change(h, sid, "notebook"))
    f = h["app"].state.features
    f.generation.provider = m = Script()
    return sid, d, m, w


def api(s):
    return f"/v1/scopes/{s}/notebook"


def call(h, s, action, book=None, code=200, who="a", **kw):
    state = read(h, s)
    payload = dict(
        operation_id=str(uuid4()),
        action=action,
        expected_revision=state["revision"],
        epoch=state["epoch"],
    )
    if book:
        payload.update(book_id=book["id"], stamp=book["stamp"])
    r = h["client"].post(api(s), headers=h.get(who, {}), json=payload | kw)
    assert r.status_code == code, r.text
    return r.json().get("items", [])


def measure(h, s, b, n, label, unit="ms", kind="observed", **kw):
    return call(
        h,
        s,
        "observe",
        b,
        origin=label,
        value=str(n),
        unit=unit,
        kind=kind,
        conditions=PLAN["conditions"],
        **kw,
    )


def test_access_locked_plans_and_invalid_ranges(harness):
    h = harness
    s, _, m, _ = init(h)
    for who, code in (("b", 404), (None, 401)):
        call(h, s, "predict", question=ROVER, who=who, code=code)
    call(h, s, "predict", question=ROVER, at=123, code=422)
    assert not m.calls
    (b,) = call(h, s, "predict", question=ROVER)
    measure(h, s, b, 12, "run1", "cm", code=422)
    call(
        h,
        s,
        "observe",
        b,
        origin="run1",
        kind="observed",
        unit="s",
        value="1",
        conditions="Other",
        code=409,
    )
    call(
        h,
        s,
        "observe",
        b,
        origin="run1",
        unit="s",
        value="NaN",
        conditions=PLAN["conditions"],
        code=422,
    )
    call(h, s, "predict", b, question=ROVER, code=422)
    call(h, s, "version", b, conditions=PLAN["conditions"], code=422)
    newer, older = call(h, s, "version", b, conditions="Level track with added load")
    assert newer["edition"] == 2 and newer["conditions"] != "Same load on a level track"
    assert older["rivals"] == b["rivals"] and older["predicted_at"] == b["predicted_at"]
    measure(h, s, b, 13, "late", code=409)


def test_support_derivatives_contradiction_withdrawal_and_none(harness):
    h = harness
    s, _, m, _ = init(h)
    (b,) = call(h, s, "predict", question=ROVER)
    assert b["outcome"] == "insufficient" and b["independent"] == 0
    (b,) = measure(h, s, b, 20, "simulation", kind="simulator")
    assert b["independent"] == 0
    (b,) = measure(h, s, b, "0.020", "Report A", "s")
    assert (
        b["outcome"] == "one" and b["rivals"][0]["support"] == 1 and b["rivals"][1]["contrary"] == 1
    )
    first = b["entries"][-1]["id"]
    measure(h, s, b, 21, " report   A ", code=409)
    for k in ("quotation", "summary", "reference"):
        (b,) = call(h, s, "cite", b, parent=b["entries"][-1]["id"], kind=k, origin="Reference copy")
    assert b["independent"] == 1 and b["entries"][-1]["root"] == first
    old = b
    (b,) = measure(h, s, b, 130, "Report B")
    assert b["outcome"] == "conflict"
    call(h, s, "withdraw", old, parent=first, code=409)
    (b,) = call(h, s, "withdraw", b, parent=first)
    assert b["outcome"] == "one" and b["rivals"][0]["support"] == 0
    assert sum(r["withdrawn"] for r in b["entries"]) == 4 and b["obsolete"]
    (b,) = measure(h, s, b, 20, "Report A")
    assert b["outcome"] == "conflict" and b["independent"] == 2
    assert len(m.calls) == 1
    assert not call(h, s, "remove", b)
    (b,) = call(h, s, "predict", question=ROVER)
    (b,) = measure(h, s, b, 49, "Different run")
    assert b["outcome"] == "none"


def test_read_without_model_and_authorized_study_only(harness):
    h = harness
    s, d, m, w = init(h)
    f = h["app"].state.features
    call(h, s, "predict", note_id=str(uuid4()), code=404)
    assert not m.calls
    f.generation.provider = w
    (p,) = create(h, s, d)
    (p,) = act(h, s, "advance", p)
    (p,) = act(h, s, "advance", p)
    (p,) = act(h, s, "advance", p)
    f.generation.provider = m
    (b,) = call(h, s, "predict", note_id=p["notes"][0]["id"])
    assert b["study"] and "35 milliseconds" in str(m.calls[0])

    class No:
        def complete(self, *args, **kw):
            raise AssertionError()

    f.generation.provider = No()
    assert h["client"].get(api(s), headers=h["a"]).json()["items"] == [b]
    put(h, change(h, s, "self_study", False))
    assert not h["client"].get(api(s), headers=h["a"]).json()["items"]


def test_fifty_results_and_cycle(harness):
    from ada.notebook import Prediction, independent, valid

    with pytest.raises(ServiceError):
        independent({"a": "b", "b": "a"}, "a")
    p = Prediction.model_validate(PLAN)
    assert valid(p, None)
    assert not valid(Prediction.model_validate(PLAN | {"rivals": [PLAN["rivals"][0]] * 2}), None)
    bad = PLAN["rivals"][0] | dict(low=-1000000, high=1000000)
    assert not valid(Prediction.model_validate(PLAN | {"rivals": [bad, PLAN["rivals"][1]]}), None)
    h = harness
    s, _, m, _ = init(h)
    (b,) = call(h, s, "predict", question=ROVER)
    for n in range(50):
        (b,) = measure(h, s, b, 10 + n, "Test " + str(n))
    assert b["independent"] == 50 and b["rivals"][0]["support"] == 26
    assert b["rivals"][0]["contrary"] == 24 and b["outcome"] == "conflict"


def test_overnight_uses_only_independent_approved_collections(harness):
    from test_background import advance, set_up

    h = harness
    s, d, m, w = init(h)
    f = h["app"].state.features
    f.generation.provider = w
    (p,) = create(h, s, d)
    for _ in range(3):
        (p,) = act(h, s, "advance", p)
    f.generation.provider = m
    b, t = set_up(h, s, f)
    advance(b, t)
    assert b.tick()
    result = h["client"].get(api(s), headers=h["a"]).json()["items"]
    assert len(result) == 1 and result[0]["automatic"]
    assert result[0]["independent"] == 0
    assert not call(h, s, "remove", result[0])
    advance(b, t)
    b.tick()
    assert len(m.calls) == 1


def test_grant_revocation_during_generation_discards_pending_result(harness):
    h = harness
    s, d, m, w = init(h)
    m.hook = lambda: put(h, change(h, s, "notebook", False))
    call(h, s, "predict", question=ROVER, code=409)
    put(h, change(h, s, "notebook"))
    assert not h["client"].get(api(s), headers=h["a"]).json()["items"]
