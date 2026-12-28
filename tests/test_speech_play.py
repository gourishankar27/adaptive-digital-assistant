import base64
import threading
from uuid import uuid4

import pytest
from test_journal import grant
from test_speech_contract import vectors
from test_speech_http import audio, device
from test_streaming import submit, wait_state

from ada.providers import Completion, ProviderError
from ada.speech_play import stable

ANSWER = "A triangle has three sides."
QUESTION = "What is a triangle?"


@pytest.mark.parametrize(
    "candidate",
    [
        "",
        "A triangle",
        "Dr. ",
        "Go to https://example.invalid. ",
        "`one`. ",
        "Someone has 3 accounts. ",
        ANSWER,
        "Your name is Ada. ",
        "Please send a note. ",
        "A triangle has three sides... ",
    ],
)
def test_hold_ambiguous(candidate):
    assert not stable(candidate, False)
    assert stable(ANSWER + " Another", False) == [ANSWER]
    assert stable(ANSWER, True) == [ANSWER]


class Public:
    id, model = "speech", "fixture"

    def __init__(self):
        self.entered = threading.Event()
        self.finish = threading.Event()
        self.error = False

    def stream(self, messages, cancel):
        yield ANSWER + " "
        self.entered.set()
        assert self.finish.wait(7)
        if self.error:
            raise ProviderError("provider_unavailable")
        yield Completion(ANSWER, self.model, 1, 1)


def setup(h):
    path, a, s = audio(h, activate=False)
    h["settings"].laptop_playback_enabled = True
    h["settings"].speech_pack = "fixture"
    p = Public()
    h["app"].state.chat.provider = p
    from sqlalchemy import select

    from ada.models import Conversation

    with h["sessions"]() as db:
        cid = db.scalar(select(Conversation.id).where(Conversation.owner_id == h["a_id"]))
    assert h["client"].put(path + "play-access", headers=a, json=grant()).status_code == 200
    return path, a, s, p, cid


def play(h, path, a, rid, **extra):
    return h["client"].post(
        path + "play",
        headers=a,
        json=vectors["cancel"] | dict(request_id=rid, attempt=1, sentence=0, frame=0) | extra,
    )


def test_frames_tied_to_attempt_late_failure_and_exact_replay(harness):
    h = harness
    path, a, s, p, cid = setup(h)
    p.error = True
    calls = []
    s.playback.synthesize = lambda text, stop: calls.append(text) or bytearray([7, 0] * 6300)
    rid, _ = submit(h, cid, content=QUESTION)
    try:
        assert p.entered.wait(3)
        assert play(h, path, a | device(h, "b"), rid).status_code == 404
        assert play(h, path, a, rid, attempt=2).status_code == 409
        assert play(h, path, a, rid, frame=1).status_code == 409
        first = play(h, path, a, rid)
        assert first.status_code == 200
        assert not first.json()["complete"] and not first.json()["last"]
        assert len(base64.b64decode(first.json()["pcm"])) == 12000
        assert play(h, path, a, rid).json() == first.json()
        assert calls == [ANSWER]
        assert play(h, path, a, rid, frame=1).json()["last"]
        assert play(h, path, a, rid, frame=1, device_id=str(uuid4())).status_code == 409
    finally:
        p.finish.set()
    assert wait_state(h, rid, "failed")["result"]["response"] is None
    assert play(h, path, a, rid).status_code == 409


def test_private_or_sourced_cannot_be_early(harness):
    h = harness
    path, a, s, p, cid = setup(h)
    calls = []
    s.playback.synthesize = lambda *_: calls.append(1)
    rid, _ = submit(h, cid, content="What is my name?")
    try:
        assert p.entered.wait(3)
        assert play(h, path, a, rid).status_code == 409
    finally:
        p.finish.set()
    wait_state(h, rid, "completed")
    assert play(h, path, a, rid).status_code == 409
    assert not calls


def test_terminal_sentence_and_disabled_source(harness):
    h = harness
    path, a, s, p, cid = setup(h)
    p.finish.set()
    s.playback.synthesize = lambda *_: bytearray([0, 1] * 960)
    rid, _ = submit(h, cid, content=QUESTION)
    wait_state(h, rid, "completed")
    frame = play(h, path, a, rid)
    assert frame.status_code == 200 and frame.json()["complete"]
    assert h["client"].put(path + "play-access", headers=a, json=grant(False, 1)).status_code == 200
    assert play(h, path, a, rid).status_code == 409


def test_personal_continuity_with_public_question_keeps_audio_off(harness):
    from ada.models import Request

    h = harness
    path, a, s, p, cid = setup(h)
    p.finish.set()
    s.playback.synthesize = lambda *_: bytearray(100)
    rid, _ = submit(h, cid, content=QUESTION)
    wait_state(h, rid, "completed")
    with h["sessions"].begin() as db:
        req = db.get(Request, (h["a_id"], rid))
        req.learning_snapshot = {"continuity": [{"synthetic": True}]}
    assert play(h, path, a, rid).status_code == 409


def test_playback_consent_describes_only_output(harness):
    h = harness
    path, a, _, _, _ = setup(h)
    result = h["client"].get(path + "play-access", headers=a).json()
    assert "Bella" in result["warning"] and "transcription" not in result["warning"]
    assert not h["client"].get(path + "access", headers=a).json()["enabled"]


def test_safety_check_stops_instead_of_skipping_invalid_prefix():
    assert stable("x" * 1000 + " " + ANSWER, True) == []
    assert stable(ANSWER + " A. " + ANSWER, True) == [ANSWER]
    assert stable(ANSWER + " " + ANSWER, False) == [ANSWER]
