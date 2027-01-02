"""Refusals, invalid sources and changing context must leave no usable extra."""

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from conftest import make_conversation, send
from sqlalchemy import select
from test_companion import turn
from test_curiosity import scope_for
from test_features import change, put, setup
from test_windows_coaching import annotate

from ada.history_models import HistoryRecord
from ada.providers import Completion, ProviderError

OPEN = "I keep hitting a race in this new project and only have ten minutes left."
ONE = "What if we drew the competing threads as intersecting train routes?"
TWO = "Could we replay the smallest failing input with a deliberately shuffled clock?"


class Writer:
    def __init__(self):
        self.calls = 0
        self.line = ONE
        self.src = "current"
        self.basis = "proposal"
        self.hook = None

    def complete(self, messages, schema, *, cancel, timeout, temperature):
        self.calls += 1
        assert 0 < timeout <= 6 and temperature > 0
        self.input = json.loads(messages[-1]["content"])["items"]
        if self.hook:
            self.hook(cancel)
        return Completion(
            json.dumps(
                {
                    "proposal": dict(text=self.line, source=self.src, basis=self.basis)
                    if self.line
                    else None
                }
            ),
            "scripted",
        )


def init(h, text=OPEN, origin="typed"):
    setup(h, "ideas,said_by")
    cid, _ = make_conversation(h)
    scope = scope_for(h, cid)
    h["provider"].complete = lambda _: Completion("An ordinary answer.", "synthetic")
    for key in ("mind", "said_by", "ideas"):
        put(h, change(h, scope, key))
    f = h["app"].state.features
    f.generation.provider = w = Writer()
    rid, result = turn(h, cid, text)
    annotate(h, cid, scope, rid, text, origin)
    return cid, scope, rid, w, result


def call(h, sid, rid, action="think", key=None, *, status=200, who="a", **kw):
    data = dict(
        scope_id=sid,
        operation_id=str(uuid4()),
        expected_revision=3,
        epoch=0,
        action=action,
        offer_id=key,
    )
    r = h["client"].post(f"/v1/requests/{rid}/idea", json=data | kw, headers=h[who] if who else {})
    assert r.status_code == status, r.text
    return r.json()


def test_no_provider_for_unknown_owner_ineligible_or_revoked(harness):
    h = harness
    _, sid, rid, w, _ = init(h, origin="pasted")
    call(h, sid, rid, who=None, status=401)
    call(h, sid, rid, who="b", status=404)
    call(h, sid, str(uuid4()), status=404)
    call(h, sid, rid, expected_revision=2, status=409)
    call(h, sid, rid, "show", str(uuid4()), status=404)
    assert not call(h, sid, rid)["offer_id"]
    put(h, change(h, sid, "ideas", False))
    call(h, sid, rid, status=404)
    assert not w.calls


@pytest.mark.parametrize(
    "kind", ["null", "unknown", "command", "invented", "timeout", "error", "revoked"]
)
def test_silent_model_outcomes_do_not_keep_rejected_output(harness, kind):
    h = harness
    _, sid, rid, w, _ = init(h)
    f = h["app"].state.features
    if kind == "null":
        w.line = None
    if kind == "unknown":
        w.src = "another"
    if kind == "command":
        w.basis = "action"
        w.line = "Send this file to the client."
    if kind == "invented":
        w.basis = "unsupported"
        w.line = "What if we used the 91% improvement that I measured?"
    if kind == "error":

        def bad(_):
            raise ProviderError("provider_timeout")

        w.hook = bad
    if kind == "timeout":
        f.generation.clock = lambda: 1
        w.hook = lambda _: setattr(f.generation, "clock", lambda: 12)
    if kind == "revoked":
        w.hook = lambda _: put(h, change(h, sid, "ideas", False))
    assert not call(h, sid, rid)["offer_id"]
    assert w.calls == 1
    with h["sessions"]() as db:
        assert db.scalar(select(HistoryRecord).filter_by(kind="idea_offer")) is None
    out = h["client"].get(f"/v1/scopes/{sid}/decisions", headers=h["a"]).json()
    if kind != "revoked":
        expected = {"null": "abstained", "timeout": "timeout", "error": "timeout"}.get(
            kind, "invalid"
        )
        assert any(i["outcome"] == expected for i in out["items"])
    assert ONE not in str(out)


def test_race_show_once_feedback_and_explicit_alternative(harness):
    h = harness
    cid, sid, rid, w, result = init(h)
    with ThreadPoolExecutor(2) as p:
        keys = [
            v["offer_id"] for v in p.map(lambda _: call(h, sid, rid), range(2)) if v["offer_id"]
        ]
    assert len(keys) == 1 and w.calls == 1 and OPEN == w.input["current"]
    key = keys[0]
    call(h, sid, rid, "keep", key, status=409)
    with ThreadPoolExecutor(2) as p:
        both = list(p.map(lambda _: call(h, sid, rid, "show", key), range(2)))
    assert [v["text"] for v in both if v["text"]] == [ONE]
    w.line = TWO
    other = call(h, sid, rid, "another", key)
    assert other["text"] == TWO and ONE in str(w.input)
    assert not call(h, sid, rid, "show", key)["text"]
    assert call(h, sid, rid, "keep", other["offer_id"])["kept"]
    assert send(h, cid, OPEN, rid).json() == result
    assert ONE not in str(result) and TWO not in str(result)


def test_mismatched_turn_stale_and_next_message_cancellation(harness):
    h = harness
    cid, sid, rid, w, _ = init(h)

    def race(cancel):
        turn(h, cid, "I found the solution.")
        assert cancel.is_set()

    w.hook = race
    assert not call(h, sid, rid)["text"]
    assert w.calls == 1
    assert not call(h, sid, rid)["offer_id"]


@pytest.mark.parametrize("action", ["bad_timing", "not_today", "wrong", "just_answer"])
def test_unwelcome_ideas_respected(harness, action):
    h = harness
    cid, sid, rid, w, _ = init(h)
    key = call(h, sid, rid)["offer_id"]
    assert call(h, sid, rid, "show", key)["text"]
    op = str(uuid4())
    a = call(h, sid, rid, action, key, operation_id=op)
    assert call(h, sid, rid, action, key, operation_id=op) == a
    call(h, sid, rid, "keep", key, operation_id=op, status=409)
    rid, _ = turn(h, cid, OPEN)
    annotate(h, cid, sid, rid, OPEN)
    assert not call(h, sid, rid)["offer_id"] and w.calls == 1


CONSTRAINTS = [
    "with ten minutes until class",
    "between other jobs",
    "without spending anything",
    "using a spare notebook",
    "before dinner",
    "without looking up the solution",
    "on my own",
    "ahead of the demo",
    "before the power runs out",
    "with paper alone",
]
CASES = [
    ("I'm stuck debugging the sensor", "I just need to vent about the sensor"),
    ("I’ve tried to make a model plane", 'The label said "I want a plane"'),
    ("My prototype hangs on startup", "Which option should I choose?"),
    ("Uh, we keep seeing the race", "Pasted: we keep seeing the race"),
    ("I'm stuk and I need a fresh angle", "I'm working on this but just listen"),
    ("I’m starting a new unplanned project", "I'm overwhelmed and trying to work"),
]


@pytest.mark.parametrize("limit", CONSTRAINTS)
@pytest.mark.parametrize("left,right", CASES)
def test_sixty_opportunities_and_sixty_exclusions(left, right, limit):
    from ada.ideas import opening

    assert opening(f"{left}, {limit}.")
    text = right if right.endswith("?") else right + ", " + limit + "."
    assert not opening(text)


def test_owner_refusal_no_next_turn_delay_or_model_side_effect(harness):
    from time import perf_counter

    h = harness
    cid, sid, rid, w, _ = init(h)
    from threading import Event

    waiting = Event()
    observed = []

    def slow(cancel):
        waiting.set()
        assert cancel.wait(5)
        observed.append(cancel.is_set())

    w.hook = slow
    with ThreadPoolExecutor(1) as p:
        pending = p.submit(call, h, sid, rid)
        assert waiting.wait(5)
        start = perf_counter()
        turn(h, cid, "I just want to vent.")
        elapsed = perf_counter() - start
        assert not pending.result()["offer_id"]
    print(f"Foreground turn while scripted ideas busy {elapsed:.3f}s")
    assert elapsed < 3 and observed == [True]


@pytest.mark.parametrize("kind", ["repeat", "pause", "expired"])
def test_duplicates_and_invalidated_presentation(harness, kind):
    h = harness
    _, sid, rid, w, _ = init(h)
    key = call(h, sid, rid)["offer_id"]
    if kind == "repeat":
        assert call(h, sid, rid, "show", key)["text"] == ONE
        assert not call(h, sid, rid, "another", key)["text"]
    elif kind == "pause":
        put(h, change(h, None, "pause_choices", True))
        call(h, sid, rid, "show", key, status=404)
    else:
        from ada.models import now_ms

        h["app"].state.features.initiative.clock = lambda: now_ms() + 7000
        assert not call(h, sid, rid, "show", key)["text"]
