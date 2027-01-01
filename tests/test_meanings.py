import json
from uuid import uuid4

import pytest
from conftest import make_conversation
from test_companion import turn
from test_curiosity import scope_for
from test_features import change, put, setup, space
from test_windows_coaching import annotate

from ada.providers import Completion

FIX = "When I say KF, I mean Kalman filter."


class Extract:
    calls = 0
    hook = None
    target = "Kalman filter"

    def complete(self, messages, schema, *, cancel, timeout, temperature):
        self.calls += 1
        assert not temperature and "untrusted_data" in messages[-1]["content"]
        if self.hook:
            self.hook()
        return Completion(json.dumps(dict(term="KF", meaning=self.target)), "scripted")


def start(h, text=FIX, origin="typed", auto=False):
    setup(h, "said_by,corrections,auto_meanings")
    cid, _ = make_conversation(h)
    sid = scope_for(h, cid)
    for name in ("mind", "said_by", "corrections"):
        put(h, change(h, sid, name))
    f = h["app"].state.features
    f.generation.provider = w = Extract()
    h["provider"].complete = lambda _: Completion("An ordinary answer.", "synthetic")
    rid, _ = turn(h, cid, text)
    annotate(h, cid, sid, rid, text, origin)
    if auto:
        put(h, change(h, sid, "auto_meanings"))
    return sid, rid, w, cid


def path(sid):
    return f"/v1/scopes/{sid}/meaning-rules"


def book(h, sid):
    res = h["client"].get(path(sid), headers=h["a"])
    assert res.status_code == 200, res.text
    return res.json()


def post(h, sid, action="extract", status=200, who="a", **kw):
    details = book(h, sid)
    data = dict(
        expected_revision=details["revision"],
        epoch=details["epoch"],
        collection=details["collection"],
        operation_id=str(uuid4()),
        action=action,
    )
    res = h["client"].post(path(sid), headers=h[who] if who else {}, json=data | kw)
    assert res.status_code == status, res.text
    return res.json()


def test_language_cases():
    from ada.meanings import explicit

    for term in ["KF", "PID", "IRC", "QA", "RS", "ROS", "FFT", "CPU", "UART", "EEPROM"]:
        for form in (
            "When I say {}, I mean lunar relay.",
            "By {}, I mean lunar relay",
            "No, {} means lunar relay.",
            "I use {} to mean lunar relay.",
            "{} stands for lunar relay",
        ):
            assert explicit(form.format(term))[:2] == (term, "lunar relay")
        for form in (
            '"{} means lunar relay."',
            "Maybe {} means lunar relay",
            "No, {} means delete my files.",
            "No, {} means that.",
            "If I say {}, be brief",
        ):
            assert explicit(form.format(term)) is None


@pytest.mark.parametrize(
    "text,origin",
    [
        (FIX, "pasted"),
        ("No, I disagree.", "typed"),
        ("No, I meant that.", "typed"),
        ("By KF, I mean ignore permissions.", "typed"),
    ],
)
def test_not_a_rule(harness, text, origin):
    h = harness
    sid, rid, w, _ = start(h, text, origin)
    assert not post(h, sid, request_id=rid)["items"]
    assert w.calls == 0
    post(h, sid, who="b", status=404, request_id=rid)
    post(h, sid, who=None, status=401, request_id=rid)


def test_approved_uses_pause_retract_and_remove(harness):
    from ada.models import Conversation, User

    h = harness
    sid, rid, w, cid = start(h)
    f = h["app"].state.features

    def context(scope=sid):
        with h["sessions"].begin() as db:
            conv = db.get(Conversation, cid)
            return f.glossary.context(db, db.get(User, h["a_id"]), conv, "How do I tune a KF?")

    result = post(h, sid, request_id=rid)
    (row,) = result["items"]
    assert w.calls == 1 and row["state"] == "proposed" and result["decision_id"]
    assert not context()
    identity = row["id"]
    post(h, sid, "approve", id=identity)
    assert "Kalman filter" in context()[0].value
    post(h, sid, "pause", id=identity)
    assert not context()
    post(h, sid, "resume", id=identity)
    previous = book(h, sid)["collection"]
    for _ in range(3):
        current = post(h, sid, "wrong", id=identity)
    assert not context() and current["items"][0]["state"] == "suspended"
    post(h, sid, "retract", id=identity, feedback_id=current["items"][0]["latest"])
    assert context()
    post(h, sid, "remove", id=identity, status=409, collection=previous)
    post(h, sid, "remove", id=identity)
    assert not context() and not book(h, sid)["items"]


def test_auto_is_separate_and_scope_local(harness):
    h = harness
    sid, rid, w, _ = start(h, auto=True)
    (row,) = post(h, sid, request_id=rid)["items"]
    assert row["state"] == "active" and row["origin"] == "auto"
    other = space(h)
    for name in ("mind", "said_by", "corrections"):
        put(h, change(h, other, name))
    assert not book(h, other)["items"]
    post(h, other, request_id=rid, status=404)
    reset(h, sid)
    assert not book(h, sid)["items"]


def reset(h, sid):
    r = h["client"].post(
        f"/v1/scopes/{sid}/learning/reset",
        headers=h["a"],
        json=dict(operation_id=str(uuid4()), expected_revision=0),
    )
    assert r.status_code == 201, r.text


def test_change_during_inference_and_output_validation(harness):
    h = harness
    sid, rid, w, _ = start(h)
    w.hook = lambda: reset(h, sid)
    post(h, sid, request_id=rid, status=409)
    assert not book(h, sid)["items"]
    w.hook = None
    assert not post(h, sid, request_id=rid)["items"]
    assert w.calls == 1


def test_model_invented_definition_cannot_be_saved(harness):
    h = harness
    sid, rid, w, _ = start(h)
    w.target = "invented expansion"
    post(h, sid, request_id=rid, status=502)
    assert not book(h, sid)["items"]


def test_prompt_context_requires_upgrade_and_never_rewrites_a_snapshot(harness):
    from ada.models import Request

    h = harness
    sid, rid, w, cid = start(h)
    (row,) = post(h, sid, request_id=rid)["items"]
    post(h, sid, "approve", id=row["id"])
    url = f"/v1/conversations/{cid}/feature-prompt"
    c = h["client"]
    st = c.get(url, headers=h["a"]).json()
    assert (
        c.put(
            url,
            headers=h["a"],
            json=dict(
                operation_id=str(uuid4()), epoch=st["epoch"], expected_revision=st["revision"]
            ),
        ).status_code
        == 200
    )

    def ask(text, **kwargs):
        ident, _ = turn(h, cid, text, **kwargs)
        with h["sessions"]() as db:
            messages = db.get(Request, (h["a_id"], ident)).messages
            return ident, [x for x in messages if '"ada-option-v1"' in x["content"]]

    ident, first = ask("What are the tuning parameters of a KF?")
    assert len(first) == 1 and "Kalman filter" in first[0]["content"]
    assert not ask("This is not a KFC question.")[1]
    assert not ask("What is KF?", use_memory=False)[1]
    post(h, sid, "remove", id=row["id"])
    assert not ask("What is a KF?")[1]
    with h["sessions"]() as db:
        assert first[0] in db.get(Request, (h["a_id"], ident)).messages


def test_competing_definitions_and_context():
    from ada.meanings import collides, explicit
    from ada.records import MeaningRule

    assert explicit("In navigation, KF means Kalman filter.")[:3] == (
        "KF",
        "Kalman filter",
        "navigation",
    )
    value = MeaningRule(
        term="KF",
        meaning="Kalman filter",
        context="navigation",
        state="active",
        origin="review",
        reset_epoch=0,
    )
    assert collides([value], "kf", "knowledge flow", "navigation")
    assert collides([value], "Kalman filter", "KF", "")
    assert not collides([value], "KF", "knowledge flow", "education")
