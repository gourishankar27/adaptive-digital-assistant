"""Calendar results never enter durable requests, prompts, backups or error responses."""

import sqlite3
from uuid import uuid4

import httpx
from test_coach_http import loopback
from test_connected import CLOCK, DAY, event, setup_connected
from test_workspace import GoogleFixture, TestVault, Workspace, challenge, enroll

CANARY = "PRIVATE-CARD-401A"
QUERY = "PRIVATE-TERMS-401B"


def connect(h, tmp_path):
    path, s, p = setup_connected(h)
    f = GoogleFixture()
    s.accounts = Workspace(
        tmp_path / "workspace",
        vault=TestVault(),
        prepare=lambda x: x.mkdir(exist_ok=True),
        transport=httpx.MockTransport(f.handle),
    )
    k = enroll(s.accounts, h["a_id"])
    f.result = {"structuredContent": {"accessRole": "owner", "events": [event(summary=CANARY)]}}
    a = dict(
        operation_id=str(uuid4()),
        enabled=True,
        expected_epoch=0,
        expected_sequence=0,
        expected_revision=0,
        review="confirm",
        account_id=str(k),
        days=7,
        voice=True,
        expires_at=CLOCK + DAY,
    )
    assert h["client"].put(path + "/calendar/access", headers=h["a"], json=a).status_code == 200
    b = dict(
        operation_id=str(uuid4()),
        expected_epoch=0,
        account_id=str(k),
        expected_revision=1,
        day="2026-03-08",
        days=1,
        origin="voice",
        timezone="America/New_York",
        query=QUERY,
    )
    return path, s, f, a, b


def check_dump(h):
    copy = sqlite3.connect(":memory:")
    try:
        with h["sessions"]() as session:
            db = session.connection()
            db.connection.driver_connection.backup(copy)
        for line in copy.iterdump():
            for marker in [CANARY, QUERY, "opaque-provider-state"]:
                assert marker not in line and marker.encode().hex() not in line.lower()
    finally:
        copy.close()


def test_temporary_card_on_loopback_no_durable_replay(harness, tmp_path):
    h = harness
    path, s, f, a, b = connect(h, tmp_path)
    q = path + "/calendar/read"
    op = path + "/turns/" + b["operation_id"]
    with (
        loopback(h["app"]) as url,
        httpx.Client(base_url=url, trust_env=False, headers=h["a"]) as http,
    ):
        value = http.post(q, json=b)
        assert value.status_code == 200 and CANARY in value.text and QUERY not in value.text
        assert value.headers["cache-control"] == "no-store"
        assert len(f.calls) == 1 and f.calls[0]["name"] == "list_events"
        assert http.post(q, json=b).status_code in (409, 410)
        assert http.get(op).status_code == 410 and CANARY not in http.get(op).text
        assert http.get(op + "/stream").status_code == 410
        assert http.post(op + "/dismiss").status_code == 410
        assert http.get(op).status_code == 410
        assert len(f.calls) == 1
    if h["backend"] == "sqlite":
        check_dump(h)


def test_stream_is_one_shot_private_and_rechecked(harness, tmp_path):
    h = harness
    path, s, f, a, b = connect(h, tmp_path)
    http = h["client"]

    def stage():
        b["operation_id"] = str(uuid4())
        r = http.post(path + "/calendar/read", headers=h["a"], json=b | dict(delivery="stream"))
        assert r.status_code == 200 and r.json()["state"] == "ready" and CANARY not in r.text
        return path + "/turns/" + b["operation_id"] + "/stream"

    op = stage()
    assert http.post(op.removesuffix("/stream") + "/dismiss", headers=h["a"]).status_code == 200
    assert http.get(op, headers=h["a"]).status_code == 410
    op = stage()
    assert http.get(op).status_code == 401
    assert http.get(op, headers=h["b"]).status_code in (404, 410)
    reply = http.get(op, headers=h["a"])
    assert "event: card" in reply.text and CANARY in reply.text
    assert http.get(op, headers=h["a"]).status_code == 410
    op = stage()
    s.clock = lambda: CLOCK + 120001
    assert http.get(op, headers=h["a"]).status_code == 410
    s.clock = lambda: CLOCK
    op = stage()
    h["app"].state.temporary.clear()
    assert http.get(op, headers=h["a"]).status_code == 410
    op = stage()
    assert (
        http.put(
            path + "/calendar/access",
            headers=h["a"],
            json=a | dict(enabled=False, expected_revision=1, operation_id=str(uuid4())),
        ).status_code
        == 200
    )
    assert http.get(op, headers=h["a"]).status_code in (409, 410)
    if h["backend"] == "sqlite":
        check_dump(h)


def test_provider_challenge_no_implicit_or_duplicate_accept(harness, tmp_path):
    h = harness
    path, s, f, a, b = connect(h, tmp_path)
    f.result = challenge()
    http = h["client"]
    r = http.post(path + "/calendar/read", headers=h["a"], json=b)
    assert (
        r.json()["state"] == "approval"
        and len(f.calls) == 1
        and "opaque-provider-state" not in r.text
    )
    answer = dict(
        challenge_id=r.json()["challenge"]["challenge_id"],
        choice="allow_once",
        unlocked=True,
        foreground=True,
    )
    url = path + "/turns/" + b["operation_id"] + "/answer"
    for kw in (dict(unlocked=False), dict(foreground=False), dict(challenge_id=str(uuid4()))):
        assert http.post(url, headers=h["a"], json=answer | kw).status_code == 409
    assert len(f.calls) == 1
    f.result = {"structuredContent": {"events": [event(summary=CANARY)]}}
    assert CANARY in http.post(url, headers=h["a"], json=answer).text
    assert http.post(url, headers=h["a"], json=answer).status_code in (409, 410)
    assert len(f.calls) == 2 and f.calls[0]["arguments"] == f.calls[1]["arguments"]
    if h["backend"] == "sqlite":
        check_dump(h)


def test_failed_inflight_and_ambiguous_google_question(harness, tmp_path):
    h = harness
    path, s, f, a, b = connect(h, tmp_path)
    http = h["client"]
    from conftest import make_conversation

    cid, _ = make_conversation(h)
    for content in [
        "Read my Gmail " + QUERY,
        "Google Drive " + QUERY,
        "What's on my calendar? " + QUERY,
    ]:
        r = http.post(
            f"/v1/conversations/{cid}/messages",
            headers=h["a"],
            json=dict(request_id=str(uuid4()), content=content),
        )
        assert r.status_code == 409 and QUERY not in r.text
    f.status = 429
    assert http.post(path + "/calendar/read", headers=h["a"], json=b).status_code == 429
    f.status = 200

    def change():
        h["settings"].connected_enabled = False

    f.on_call = change
    r = http.post(path + "/calendar/read", headers=h["a"], json=b | dict(operation_id=str(uuid4())))
    assert r.status_code == 409 and CANARY not in r.text
    if h["backend"] == "sqlite":
        check_dump(h)


def test_desktop_temporary_surface_has_no_recovery_entry(harness, tmp_path):
    from test_desktop_voice import create

    h = harness
    path, s, f, a, b = connect(h, tmp_path)
    module, pc, vault, calls = create(h)
    pc.card_time = lambda: CLOCK
    pc.scope = path.split("/")[3]
    pc.caps["connected_protocol"] = "ada-connected-v1"
    before = vault.raw
    card = pc.calendar_read(b["day"], b["timezone"], QUERY)
    assert CANARY in card["lines"][0] and vault.raw == before and pc.pending is None
    pc.pause(lock=True)
    import pytest

    with pytest.raises(module.Refused):
        pc.calendar_read(b["day"], b["timezone"], QUERY)


def test_reviewed_voice_also_checks_the_omitted_words_before_storage(harness):
    from conftest import make_conversation
    from test_long_voice import body as long_body
    from test_long_voice import post as long_post
    from test_streaming import attach
    from test_voice import post, voice_body

    h = harness
    h["settings"].connected_enabled = True
    cid, _ = make_conversation(h)
    provider = attach(h)
    try:
        b = voice_body()
        b["transcript"]["original_text"] = "read my calendar " + QUERY
        assert post(h, cid, b).status_code == 409
        b = long_body()
        b["reviewed_text"] += "Read my Gmail " + QUERY
        assert long_post(h, cid, b).status_code == 409
        assert not provider.calls
        if h["backend"] == "sqlite":
            check_dump(h)
    finally:
        provider.release.set()
