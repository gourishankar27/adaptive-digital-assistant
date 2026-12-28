"""Two independent disposable sessions over an ephemeral IPv4 loopback port."""

import socket
import threading
import time
from contextlib import contextmanager
from datetime import datetime

import httpx
import pytest
import uvicorn
from test_coach_feedback import send_feedback
from test_coach_purge import bound, confirm, review
from test_coaching import command, options
from test_companion import post, setup_coach, turn
from test_password_sessions import login
from test_password_sessions import setup as password_setup


@contextmanager
def loopback(app):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        service = uvicorn.Server(
            uvicorn.Config(
                app, lifespan="off", access_log=False, log_config=None, log_level="error"
            )
        )
        thread = threading.Thread(target=service.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not service.started:
                assert time.monotonic() < deadline and thread.is_alive()
                time.sleep(0.02)
            yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        finally:
            service.should_exit = True
            thread.join(10)
            assert not thread.is_alive()


def test_coaching_two_real_sessions_withdrawal_replay_and_tactic_switch(harness):
    h = harness
    password_setup(h)
    second = {"Authorization": "Bearer " + login(h).json()["access_token"]}
    with (
        loopback(h["app"]) as url,
        httpx.Client(base_url=url, trust_env=False) as first,
        httpx.Client(base_url=url, trust_env=False) as other,
    ):
        a = h | {"client": first}
        b = h | {"client": other, "a": second}
        cid, scope, _, path = setup_coach(a)
        assert other.get(path, headers=second).json()["revision"] == 1
        rid, answer = turn(a, cid)
        key = post(a, cid, rid).json()["reservation_id"]
        assert key
        presented = post(b, cid, rid, key).json()["offer"]
        assert presented["tactic"] == "step"
        assert not post(a, cid, rid, key).json()["offer"]
        result = send_feedback(b, path, presented, "unhelpful").json()
        assert first.get(path, headers=h["a"]).json() == result
        assert (
            first.post(
                f"/v1/conversations/{cid}/messages",
                headers=h["a"],
                json={"request_id": rid, "content": "I have ten minutes free."},
            ).json()
            == answer
        )
        rid, _ = turn(a, cid, "I am stuck on geometry.")
        key = post(a, cid, rid).json()["reservation_id"]
        assert post(a, cid, rid, key).json()["offer"]["tactic"] == "question"
        rid, _ = turn(a, cid, "Help me with my goal.")
        key = post(a, cid, rid).json()["reservation_id"]
        assert key
        assert (
            other.put(
                path,
                json=command(scope, action="stop", expected_revision=1, settings=None),
                headers=second,
            ).status_code
            == 200
        )
        assert not post(a, cid, rid, key).json()["offer"]
        preview = review(b, path, bound(scope, expected_revision=2)).json()
        assert confirm(b, path, preview).status_code == 200
        assert first.get(path, headers=h["a"]).json()["revision"] == 0


@pytest.mark.parametrize("date,hours", [("2026-03-08", 23), ("2026-11-01", 25)])
def test_hold_through_dst_travel_does_not_shorten_existing_hold(harness, date, hours):
    from zoneinfo import ZoneInfo

    h = harness
    at = int(
        datetime.fromisoformat(date).replace(tzinfo=ZoneInfo("America/New_York")).timestamp() * 1000
    )
    clock = [at]
    h["app"].state.coaching.clock = lambda: clock[0]
    _, scope, _, path = setup_coach(h, timezone="America/New_York")
    cmd = command(
        scope, action="update", expected_revision=1, settings=options(timezone="America/New_York")
    )
    assert h["client"].put(path, json=cmd, headers=h["a"]).status_code == 200
    hold = command(scope, action="not_today", expected_revision=2, settings=None)
    result = h["client"].put(path, json=hold, headers=h["a"]).json()
    assert result["hold_until"] == at + hours * 3600000
    change = command(
        scope, action="update", expected_revision=3, settings=options(timezone="Asia/Tokyo")
    )
    assert (
        h["client"].put(path, json=change, headers=h["a"]).json()["hold_until"]
        == result["hold_until"]
    )
    clock[0] = result["hold_until"] - 1
    assert h["client"].get(path, headers=h["a"]).json()["state"] == "held"
    clock[0] += 1
    assert h["client"].get(path, headers=h["a"]).json()["state"] == "active"
