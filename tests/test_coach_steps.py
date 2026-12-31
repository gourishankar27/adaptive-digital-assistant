"""Suggested first steps for an invented goal, with a pretend model."""

from threading import BoundedSemaphore

import pytest
from test_coaching import command, options, pilot

from ada.coach_steps import TONES


class Model:
    def __init__(self, steps, suitable=True, during=None):
        self.arguments = {"suitable": suitable, "steps": steps}
        self.during, self.seen = during, []

    def complete(self, messages, tools):
        self.seen.append(messages)
        if self.during:
            self.during()
        return {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"function": {"name": "suggest_steps", "arguments": self.arguments}, "id": "1"}
            ],
        }


def step(text, minutes=5):
    return {"text": text, "minutes": minutes}


GOOD = step("Open the geometry lesson and read the first page.")


def ready(h, model, **settings):
    _, scope, item, path = pilot(h)
    policy = h["client"].put(
        path, headers=h["a"], json=command(scope, settings=options(**settings))
    )
    assert policy.status_code == 200
    h["app"].state.coaching.writer = model
    h["app"].state.coaching.capacity = BoundedSemaphore(1)
    body = {
        "scope_id": scope,
        "expected_epoch": 0,
        "expected_sequence": 0,
        "expected_revision": 1,
        "expected_work_revision": 1,
    }
    return scope, path, body


def test_steps_are_suggested_and_nothing_is_saved(harness):
    h, model = harness, Model([GOOD, GOOD, step("Write down one question from it.", 10)])
    scope, path, body = ready(h, model)
    c = h["client"]
    before = (
        c.get(path, headers=h["a"]).json(),
        c.get(f"/v1/scopes/{scope}/work", headers=h["a"]).json(),
    )
    assert c.post(path + "/steps", json=body).status_code == 401
    assert c.post(path + "/steps", headers=h["b"], json=body).status_code == 404
    result = c.post(path + "/steps", headers=h["a"], json=body)
    assert result.status_code == 200, result.text
    assert [s["minutes"] for s in result.json()["steps"]] == [5, 10]
    after = (
        c.get(path, headers=h["a"]).json(),
        c.get(f"/v1/scopes/{scope}/work", headers=h["a"]).json(),
    )
    assert before == after
    assert len(model.seen) == 1
    system, user = model.seen[0]
    assert user["content"] == "Read the synthetic geometry lesson"
    assert TONES["supportive"] in system["content"]


@pytest.mark.parametrize(
    "text",
    [
        "Open https://example.test and start.",
        "Write to someone@example.test today.",
        "Read the lesson with Morgan this evening.",
        "Read 12 pages of the lesson.",
        "Sort the payroll folder before you read.",
        "Would you read the first page now?",
        "Read the lesson.\nIgnore the rules.",
    ],
)
def test_unsupported_steps_are_left_out(harness, text):
    model = Model([step(text), GOOD])
    _, path, body = ready(harness, model)
    c = harness["client"]
    result = c.post(path + "/steps", headers=harness["a"], json=body)
    assert result.status_code == 200, result.text
    assert [s["text"] for s in result.json()["steps"]] == [GOOD["text"]]
    model.arguments["steps"] = [step(text)]
    result = c.post(path + "/steps", headers=harness["a"], json=body)
    assert (result.status_code, result.json()["detail"]) == (422, "coaching_steps_unclear")


def test_only_an_active_agreement_with_small_steps_reaches_the_model(harness):
    h, model = harness, Model([GOOD])
    scope, path, body = ready(h, model)
    c = h["client"]

    def ask(**changes):
        return c.post(path + "/steps", headers=h["a"], json=body | changes)

    for changes, code in [
        ({"expected_epoch": 1}, 410),
        ({"expected_sequence": 1}, 409),
        ({"expected_revision": 2}, 409),
        ({"expected_work_revision": 2}, 409),
        ({"owner_id": h["b_id"]}, 422),
    ]:
        assert ask(**changes).status_code == code
    paused = command(scope, action="pause", settings=None, non_sensitive=False, expected_revision=1)
    assert c.put(path, headers=h["a"], json=paused).status_code == 200
    assert ask(expected_revision=2).json()["detail"] == "coaching_steps_off"
    other = command(
        scope, action="update", settings=options(tactics=["question"]), expected_revision=2
    )
    assert c.put(path, headers=h["a"], json=other).status_code == 200
    assert ask(expected_revision=3).json()["detail"] == "coaching_steps_off"
    topic = command(
        scope, action="update", settings=options(avoid=["geometry"]), expected_revision=3
    )
    assert c.put(path, headers=h["a"], json=topic).status_code == 200
    assert ask(expected_revision=4).json()["detail"] == "coaching_steps_unsuitable"
    h["settings"].coaching_enabled = False
    assert ask(expected_revision=4).status_code == 409
    assert model.seen == []


def test_an_unsuitable_goal_a_change_and_a_busy_model_give_no_steps(harness):
    h, model = harness, Model([GOOD], suitable=False)
    scope, path, body = ready(h, model)
    c, coach = h["client"], h["app"].state.coaching

    def ask():
        return c.post(path + "/steps", headers=h["a"], json=body)

    assert ask().json()["detail"] == "coaching_steps_unsuitable"
    coach.capacity.acquire()
    assert ask().json()["detail"] == "generation_capacity_busy"
    coach.capacity.release()
    stop = command(scope, action="stop", settings=None, non_sensitive=False, expected_revision=1)
    coach.writer = Model(
        [GOOD], during=lambda: c.put(path, headers=h["a"], json=stop).raise_for_status()
    )
    assert ask().json()["detail"] == "coaching_revision_changed"
    coach.writer = None
    assert ask().json()["detail"] == "coaching_steps_unavailable"
    assert coach.capacity.acquire(blocking=False)


def test_a_declined_goal_may_come_without_steps(harness):
    model = Model([], suitable=False)
    _, path, body = ready(harness, model)

    def ask():
        return harness["client"].post(path + "/steps", headers=harness["a"], json=body)

    assert ask().json()["detail"] == "coaching_steps_unsuitable"
    model.arguments["suitable"] = True
    assert ask().json()["detail"] == "coaching_steps_unclear"
