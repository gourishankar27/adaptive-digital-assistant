"""A request parser may interpret owner words, never select a file or invoke a player."""

import json
from uuid import uuid4

import pytest
from test_features import change, put, read, setup

from ada.providers import Completion

QUERY = "a calm live recording of Winter Orbit by Mira"
ANSWER = dict(
    title="Winter Orbit",
    artist="Mira",
    album="",
    kind="recording",
    version="live",
    mood="calm",
    shuffle=False,
)


class MusicProvider:
    def __init__(self):
        self.calls = 0
        self.value = ANSWER
        self.after = lambda: None

    def complete(self, messages, schema, **kw):
        assert schema["title"] == "RecordingChoice"
        assert json.loads(messages[-1]["content"])["items"] == {"request": QUERY}
        self.calls += 1
        self.after()
        return Completion(json.dumps(self.value), "synthetic")


def scenario(h):
    s = setup(h, "mind,commands,music")
    put(h, change(h, s, "commands"))
    h["app"].state.features.generation.provider = provider = MusicProvider()

    def post(code=200, who="a", **extra):
        snap = read(h, s)
        body = dict(
            operation_id=str(uuid4()),
            expected_revision=snap["revision"],
            epoch=snap["epoch"],
            request=QUERY,
        )
        result = h["client"].post(
            f"/v1/scopes/{s}/recording-choice", headers=h.get(who, {}), json=body | extra
        )
        assert result.status_code == code, result.text
        return result.json()

    return s, post, provider


def test_requires_current_grants_and_does_not_send_catalog(harness):
    h = harness
    s, ask, provider = scenario(h)
    ask(401, "none")
    ask(404, "b")
    put(h, change(h, s, "music", False))
    ask(404)
    put(h, change(h, s, "music"))
    ask(422, catalog=["private.mp3"])
    ask(409, expected_revision=0)
    assert provider.calls == 0
    assert ask() == ANSWER
    provider.after = lambda: put(h, change(h, s, "music", False))
    ask(409)


@pytest.mark.parametrize(
    "injection",
    [
        dict(artist="other"),
        dict(shuffle=True),
        dict(url="https://invalid.test"),
        dict(title="orbit by"),
        dict(version="cover"),
    ],
)
def test_rejects_invented_or_active_fields(harness, injection):
    h = harness
    s, ask, provider = scenario(h)
    put(h, change(h, s, "music"))
    provider.value = ANSWER | injection
    ask(502)
