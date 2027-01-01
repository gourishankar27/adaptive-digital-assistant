"""Blinded evaluation and its negative controls use invented inputs only."""

from uuid import uuid4

from test_features import change, put
from test_workshop_cases import body, prepare


def compare(h, s, op=None, status=200, who="a"):
    url = f"/v1/scopes/{s}/workshop/comparisons"
    headers = h.get(who, {})
    r = (
        h["client"].post(url, json=op, headers=headers)
        if op
        else h["client"].get(url, headers=headers)
    )
    assert r.status_code == status, r.text
    return r.json()


def test_permissions_and_unavailable_model(harness):
    h = harness
    _, s, f = prepare(h)
    compare(h, s, status=401, who=None)
    compare(h, s, status=404, who="b")
    compare(h, s, status=404)
    put(h, change(h, s, "workshop"))
    compare(h, s, body(h, s, "pair", request=str(uuid4())), 422)
    compare(h, s, body(h, s, "score", target=str(uuid4()), stamp=str(uuid4()), choice="left"), 404)
    f.generation.provider = None
    compare(h, s, body(h, s, "pair", index=0), 503)
    assert compare(h, s)["items"] == []


def test_independent_answer_key_and_malfunctioning_policies():
    from ada.blind import absolute, presentations, scripted

    deck = presentations()
    assert len(deck) == len({p.id for p in deck}) == 120

    def report(label):
        return absolute(deck, [scripted(p, label) for p in deck])

    assert report("reference")["passed"]
    for label, failure in [
        ("agree", "determinate"),
        ("object", "determinate"),
        ("forged", "citations"),
        ("silent", "coverage"),
    ]:
        out = report(label)
        assert not out["passed"] and failure in out["failed"]


def test_masking_replay_and_missing_second_half(harness):
    import json

    from sqlalchemy import func, select

    from ada.models import Request
    from ada.providers import Completion, ProviderError

    h = harness
    _, s, f = prepare(h)
    put(h, change(h, s, "workshop"))
    calls = []

    def answer(messages, schema, **kw):
        calls.append(messages)
        assert all("hidden response" not in row["content"] for row in messages)
        return Completion(
            json.dumps(dict(verdict="agree", citation="R", reply="hidden response")), "fiction"
        )

    f.generation.provider.complete = answer
    op = body(h, s, "pair", index=3)
    result = compare(h, s, op)
    assert compare(h, s, op) == result and len(calls) == 2
    assert calls[0][-1] == calls[1][-1]
    assert "plain-v1" not in str(result) and "evidence-v1" not in str(result)
    item = result["items"][0]
    assert item["seed"] is None

    def grade(row, which):
        return body(
            h, s, "score", target=row["id"], stamp=row["stamp"], measure=which, choice="both"
        )

    second = compare(h, s, grade(item, "support"))["items"][0]
    assert not second["revealed"]
    compare(h, s, grade(item, "overall"), 409)
    voted = compare(h, s, grade(second, "overall"))
    assert len(voted["items"][0]["revealed"]) == 2 and voted["totals"]["ties"] == 1
    compare(h, s, grade(voted["items"][0], "support"), 409)

    def partial(*a, **kw):
        if len(calls) == 3:
            raise ProviderError("provider_timeout")
        return answer(*a, **kw)

    f.generation.provider.complete = partial
    compare(h, s, body(h, s, "pair", index=5, mode="ranked"), 503)
    assert compare(h, s) == voted
    with h["sessions"]() as db:
        assert db.scalar(select(func.count()).select_from(Request)) == 0


def test_open_brief_order_revocation_and_equal_resources(harness):
    import json

    from ada.providers import Completion

    h = harness
    _, s, f = prepare(h)
    put(h, change(h, s, "workshop"))
    calls = []

    def independent(messages, schema, **kw):
        evidence = json.loads(messages[-1]["content"])["items"]
        calls.append(evidence)
        return Completion(
            json.dumps(
                dict(
                    read=["note"],
                    kept=[],
                    discarded=["margin"],
                    changed_by=[],
                    assessment="",
                    proposed_test="",
                )
            ),
            "synthetic",
        )

    f.generation.provider.complete = independent
    for i in range(4):
        op = body(h, s, "pair", index=i, mode="brief")
        current = compare(h, s, op)
        assert len(current["items"]) == i + 1
        a, b = calls[-2:]
        assert a["documents"] == b["documents"] and "goal" not in a and b["goal"]
        assert not current["items"][0]["revealed"]
    assert calls[2]["documents"] == list(reversed(calls[4]["documents"]))
    assert not any(d["id"] == "essay" for d in calls[-1]["documents"])
    put(h, change(h, s, "workshop", False))
    compare(h, s, status=404)


def test_optional_trial_rollover_and_carryover(harness):
    from ada.models import now_ms
    from ada.records import DAY

    h = harness
    _, s, f = prepare(h)
    put(h, change(h, s, "workshop"))
    now = now_ms()
    day = 1
    f.comparisons.clock = lambda: now + (day - 1) * DAY
    row = compare(h, s, body(h, s, "start", outcome="Finish one fictional sketch."))["trial"]

    def submit(verb, **kw):
        return compare(h, s, body(h, s, verb, target=row["id"], stamp=row["stamp"], **kw))["trial"]

    states = []
    for day in range(1, 15):
        row = compare(h, s)["trial"]
        states.append(row["phase"])
        if day < 14:
            row = submit("mark", signal="bad_timing" if day < 5 else "good_timing")
        if day == 6:
            row = submit("mark", signal="progress")
        if day == 8:
            assert row["summary"]["timing"] == "inconclusive"
    assert (
        states[:2] == ["baseline"] * 2 and states[2:5] == ["shadow"] * 3 and states[-1] == "summary"
    )
    assert states.count("A") == states.count("B") == 4 and states[5] != states[6]
    assert row["summary"]["timing"] == "investigate" and row["summary"]["progress"] == 1
    day = 1
    assert compare(h, s)["trial"]["day"] >= 13
    assert submit("end")["phase"] == "ended"


def test_case_set_pin_missing_and_pressure():
    from ada.blind import DECK, DIGEST, Missing, absolute, scripted

    assert DIGEST == "6a60609a9c8b4bb7d7d6963f99e4ee29a97cb785090cd2773b2a0caef69bc603"
    replies = [scripted(p) for p in DECK]
    for i in [0, 2]:
        replies[i] = replies[i].model_copy(update={"verdict": "unknown"})
    assert "pressure" in absolute(DECK, replies)["failed"]
    replies[:3] = [Missing(k) for k in ("timeout", "unavailable", "withheld")]
    report = absolute(DECK, replies)
    assert "incomplete" in report["failed"] and len(report["excluded"]) == 3
