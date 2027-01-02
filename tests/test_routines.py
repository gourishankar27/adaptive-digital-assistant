"""The server can suggest typed data. It has no path to a station action."""

import json
from uuid import uuid4

import pytest
from test_features import change, put, read, setup

from ada.providers import Completion

TEXT = "Open the chosen app, wait 2 seconds and ask what is a centroid?"
DRAFT = {
    "steps": [
        {"kind": "app", "value": ""},
        {"kind": "wait", "value": "2"},
        {"kind": "question", "value": "what is a centroid?"},
    ]
}


class Planner:
    def __init__(self):
        self.calls = 0
        self.out = DRAFT
        self.after = lambda: None

    def complete(self, messages, schema, **kw):
        payload = json.loads(messages[-1]["content"])["items"]
        assert payload == {"text": TEXT}
        self.calls += 1
        self.after()
        return Completion(json.dumps(self.out), "synthetic")


def arrange(h):
    sid = setup(h, "mind,commands,routines")
    put(h, change(h, sid, "commands"))
    h["app"].state.features.generation.provider = p = Planner()

    def send(expected=200, who="a", kind="draft", **more):
        state = read(h, sid)
        req = dict(
            operation_id=str(uuid4()),
            epoch=state["epoch"],
            expected_revision=state["revision"],
            text=TEXT,
        )
        response = h["client"].post(
            f"/v1/scopes/{sid}/routines/{kind}", headers=h.get(who, {}), json=req | more
        )
        assert response.status_code == expected, response.text
        return response.json()

    return sid, p, send


def test_owner_grant_literal_targets_and_stale_answer(harness):
    h = harness
    sid, p, send = arrange(h)
    send(401, "none")
    send(404, "b")
    put(h, change(h, sid, "routines", False))
    send(404)
    put(h, change(h, sid, "routines"))
    send(409, expected_revision=0)
    send(422, executable="run")
    send(422, text="save password=example")
    assert p.calls == 0
    assert send() == DRAFT
    p.out = {"answer": "open the other application"}
    assert send(kind="question") == p.out
    p.after = lambda: put(h, change(h, sid, "routines", False))
    send(409, kind="question")


@pytest.mark.parametrize(
    "step",
    [
        dict(kind="app", value="calc.exe"),
        dict(kind="web", value="https://invalid.test"),
        dict(kind="wait", value="601"),
        dict(kind="speech", value="invented"),
        dict(kind="question", value="what is a centroid?", action="close"),
        dict(kind="script", value="2"),
    ],
)
def test_untrusted_model_does_not_set_targets_or_extend_steps(harness, step):
    sid, p, send = arrange(harness)
    put(harness, change(harness, sid, "routines"))
    p.out = {"steps": [step]}
    send(502)
