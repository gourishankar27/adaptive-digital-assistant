"""Fresh profiles exercise the same public API as existing installations."""

import json
from uuid import uuid4

from conftest import send
from test_features import change, put, read, setup, space
from test_night_memory import enroll, view
from test_retrieval import conversation_scope

from ada.feature_catalog import CATALOG
from ada.models import Conversation, Request, now_ms
from ada.personality import FEATURE_POLICY, IDENTITY_PROMPT_VERSION


def test_fresh_space_and_owner_switch(harness):
    h = harness
    sid = setup(h, ",".join(CATALOG))
    other = space(h)
    second = space(h, "personal", "b")

    def offered(s, who="a"):
        return {i["feature"]: i["enabled"] for i in read(h, s, who)["features"]}

    assert {key for key, enabled in offered(sid).items() if not enabled} == {
        "desktop_wake",
        "weather",
        "resume",
        "edge_panel",
        "workshop",
    }
    initial = offered(sid)
    put(h, change(h, sid, "ideas", False))
    assert {i["feature"]: i["default_enabled"] for i in read(h, sid)["features"]} == initial
    put(h, change(h, other, "weather"))
    off = change(h, name="freedom", value=False)
    response = put(h, off)
    assert put(h, off) == response
    for s in (sid, other, space(h)):
        st = read(h, s)
        assert not st["freedom"] and not any(x["effective"] for x in st["features"])
    f = h["app"].state.features
    with f.locked(None, sid, owner=h["a_id"]) as (db, user):
        assert f.initiative.paused(db, user, sid)
    assert offered(second, "b")["ideas"]
    put(h, change(h, name="freedom"))
    assert not offered(sid)["ideas"] and offered(other)["ideas"]
    assert offered(other)["weather"] and not offered(sid)["weather"]


def test_windows_zone_and_normal_answer(harness):
    h = harness
    setup(h, "time_sense,background,trace,status")
    cid, sid = conversation_scope(h)
    f = h["app"].state.features
    f.chat.upgrade_prompt(h["a_id"], cid, target=IDENTITY_PROMPT_VERSION)
    url = "/v1/me/clock"
    payload = dict(
        scope_id=sid,
        clock_revision=0,
        expected_revision=0,
        epoch=read(h, sid)["epoch"],
        observed_at=now_ms(),
        zone="Pacific/Auckland",
        automatic=True,
        operation_id=str(uuid4()),
    )

    def set_zone(code=200, **extra):
        result = h["client"].put(url, headers=h["a"], json=payload | extra)
        assert result.status_code == code, result.text
        return result.json()

    assert set_zone()["automatic"]
    rid = str(uuid4())
    first = send(h, cid, "Time for a walk?", rid)
    assert first.status_code == 200
    with h["sessions"]() as db:
        assert db.get(Conversation, cid).prompt_version == IDENTITY_PROMPT_VERSION
        messages = db.get(Request, (h["a_id"], rid)).messages
        note = json.loads(messages[-2]["content"])
        assert note["policy"] == FEATURE_POLICY.strip()
        assert "Auckland" in str(note["items"])
        assert f.background.status_for(h["a_id"], sid).next_window
    assert not set_zone(
        zone="UTC",
        automatic=False,
        clock_revision=1,
        expected_revision=1,
        operation_id=str(uuid4()),
    )["automatic"]
    set_zone(409, clock_revision=2, expected_revision=2, operation_id=str(uuid4()))
    put(h, change(h, name="freedom", value=False))
    assert send(h, cid, "Time for a walk?", rid).json() == first.json()
    with h["sessions"]() as db:
        assert db.get(Request, (h["a_id"], rid)).messages == messages


def test_ordinary_chat_default_then_exclude(harness):
    h = harness
    setup(h, "forget,memory_changes,said_by,word_fixes,night_memory,auto_memory")
    cid, sid = conversation_scope(h)
    assert view(h, sid, cid)["allowed"]
    assert not enroll(h, cid, sid, False)["allowed"]
    put(h, change(h, name="freedom", value=False))
    put(h, change(h, name="freedom"))
    assert not view(h, sid, cid)["allowed"]


def test_round_robin_even_without_grant_rows(harness, monkeypatch):
    h = harness
    spaces = {setup(h, "time_sense,background"), *(space(h) for _ in range(12))}
    b = h["app"].state.features.background
    attempts = []
    monkeypatch.setattr(b, "available", lambda: None)
    monkeypatch.setattr(b, "attempt", lambda owner, sid: attempts.append(sid) or True)
    tick = [86_400_000]
    b.clock = lambda: tick[0]
    for _ in range(26):
        assert b.tick()
    assert set(attempts[:13]) == set(attempts[13:]) == spaces
    tick[0] += 86_400_000
    assert b.tick() and attempts[-1] == attempts[1]
