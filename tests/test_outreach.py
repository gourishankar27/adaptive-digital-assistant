"""Dispatch is an expiring, single-use decision, never an acknowledgement retry."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from test_modes import NOON, choose, present, ready
from test_schedules import BASE, setup_schedule


def session(h, **options):
    path, s = ready(h)
    c = h["client"]
    assert c.put(path + "/mode", headers=h["a"], json=choose(**options)).status_code == 200
    p = h["app"].state.security.authenticate(h["a"]["Authorization"].split()[1])

    def offer(ref=None, topic="goal", **kw):
        return s.offer(
            h["a_id"],
            path.split("/")[3],
            p,
            topic,
            ref or uuid4(),
            s.clock(),
            s.clock() + 300000,
            **kw,
        )

    return path, s, offer


def claim(channel="speech", **kw):
    return (
        dict(expected_revision=1, expected_epoch=0, operation_id=str(uuid4()), channel=channel) | kw
    )


def post(h, path, body):
    return h["client"].post(path, headers=h["a"], json=body)


def send(h, path, req, lease):
    return post(h, path + "/deliver", req | {k: lease[k] for k in ("lease_id", "item_id")})


def state(r):
    assert r.status_code == 200
    return r.json()["state"]


def test_competing_claims_recheck_and_consume_before_output(harness):
    h = harness
    path, s, offer = session(h)
    offer()
    assert state(post(h, path + "/claim", claim())) == "held"
    assert present(h, path).json()["speech_allowed"]
    a, b = claim(), claim()
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda q: post(h, path + "/claim", q), [a, b]))
    assert sorted(map(state, results)) == ["claimed", "held"]
    i = next(i for i, r in enumerate(results) if state(r) == "claimed")
    req = [a, b][i]
    lease = results[i].json()
    assert post(h, path + "/claim", req).json() == lease
    assert send(h, path, claim(), lease).status_code == 409
    assert send(h, path, req, lease | {"item_id": str(uuid4())}).status_code == 409
    present(h, path, guests=True)
    assert state(send(h, path, req, lease)) == "held"
    present(h, path)
    s.clock = lambda: NOON + 6000
    req = claim()
    lease = post(h, path + "/claim", req).json()
    assert state(send(h, path, req, lease)) == "authorized"
    assert send(h, path, req, lease).status_code == 410
    from ada.outreach import Outreach

    restarted = Outreach(s.scheduler, s.settings)
    restarted.clock = s.clock
    restarted.history = s.history
    p = h["app"].state.security.authenticate(h["a"]["Authorization"].split()[1])
    assert restarted.inbox(h["a_id"], path.split("/")[3], p).items[0].state == "delivered"
    assert state(post(h, path + "/claim", claim())) == "held"
    s.clock = lambda: NOON + 300000
    assert h["client"].get(path + "/inbox", headers=h["a"]).json()["items"] == []


def test_burst_pauses_before_fifth_and_resume_has_no_backlog(harness):
    h = harness
    path, s, offer = session(h)
    for i in range(5):
        s.clock = lambda i=i: NOON + 20000 * i
        offer()
        present(h, path)
        req = claim()
        lease = post(h, path + "/claim", req)
        if i < 4:
            assert state(send(h, path, req, lease.json())) == "authorized"
        else:
            assert state(lease) == "held"
    mode = h["client"].get(path + "/mode", headers=h["a"]).json()
    assert mode["paused"] and mode["cause"] == "burst"
    s.clock = lambda: NOON + 90000
    assert (
        h["client"]
        .put(path + "/mode", headers=h["a"], json=choose(expected_revision=2))
        .json()["revision"]
        == 3
    )
    present(h, path, expected_revision=3)
    assert state(post(h, path + "/claim", claim(expected_revision=3))) == "held"
    for i in range(7):
        s.clock = lambda i=i: NOON + 700000 * (i + 1)
        offer()
        present(h, path, expected_revision=3)
        req = claim(expected_revision=3)
        assert state(send(h, path, req, post(h, path + "/claim", req).json())) == "authorized"


def test_faulty_producer_has_one_silent_stop_and_poll_retries_are_inert(harness):
    h = harness
    path, s, offer = session(h)
    key = uuid4()
    offer(key)
    for _ in range(8):
        assert state(post(h, path + "/claim", claim())) == "held"
    for _ in range(8):
        offer(key)
    mode = h["client"].get(path + "/mode", headers=h["a"]).json()
    assert mode["paused"] and mode["cause"] == "duplicate" and mode["revision"] == 2


@pytest.mark.parametrize("date,hours", [((2026, 3, 8, 5), 23), ((2026, 11, 1, 4), 25)])
def test_topic_deferral_and_stop(harness, date, hours):
    h = harness
    path, s, offer = session(h, zone="America/New_York")
    start = int(datetime(*date, tzinfo=timezone.utc).timestamp() * 1000)
    s.clock = lambda: start

    def topic(action, rev):
        return post(
            h,
            path + "/topic",
            dict(
                operation_id=str(uuid4()),
                topic="goal",
                action=action,
                expected_revision=rev,
                expected_epoch=0,
            ),
        )

    def holds():
        return h["client"].get(path + "/inbox", headers=h["a"]).json()["holds"]

    assert topic("today", 1).status_code == 200
    assert holds()["goal"] == start + hours * 3600000
    assert topic("resume", 1).status_code == 409
    s.clock = lambda: start + hours * 3600000
    assert not holds()
    assert topic("stop", 2).status_code == 200
    s.clock = lambda: start + hours * 3600000 + 86400000
    assert holds()["goal"] == -1
    assert topic("resume", 3).status_code == 200 and not holds()


def test_actual_inbox_revocation_gates_a_notice(harness):
    h = harness
    _, s = ready(h)
    sched, scope, key, _, _ = setup_schedule(h)
    path = f"/v1/scopes/{scope}/outreach"
    s.clock = lambda: sched.clock()
    c = h["client"]
    assert (
        c.put(
            path + "/mode", headers=h["a"], json=choose(selected="public", notices=True)
        ).status_code
        == 200
    )
    sched.clock = lambda: BASE + 61000
    assert sched.run_once()
    assert c.get(path + "/inbox", headers=h["b"]).status_code == 404
    item = c.get(path + "/inbox", headers=h["a"]).json()["items"][0]
    assert item["topic"] == "reminder" and "text" not in item
    assert state(post(h, path + "/claim", claim("notice"))) == "held"
    h["settings"].outreach_notifications = True
    req = claim("notice")
    lease = post(h, path + "/claim", req).json()
    assert lease["state"] == "claimed"
    original = c.get("/v1/scheduling/inbox", headers=h["a"]).json()[0]
    assert (
        post(
            h,
            "/v1/scheduling/inbox/" + original["id"] + "/actions",
            dict(action="dismiss", operation_id=str(uuid4())),
        ).status_code
        == 200
    )
    assert state(send(h, path, req, lease)) == "held"
    assert c.get(path + "/inbox", headers=h["a"]).json()["items"] == []


def test_expired_permit_and_public_or_work_limits(harness):
    h = harness
    path, s, offer = session(h, selected="work", notices=True)
    h["settings"].outreach_notifications = True
    offer()
    assert state(post(h, path + "/claim", claim("notice"))) == "held"
    offer(topic="work")
    req = claim("notice")
    lease = post(h, path + "/claim", req).json()
    assert lease["state"] == "claimed"
    s.clock = lambda: NOON + 5000
    assert send(h, path, req, lease).status_code == 410
    assert not present(h, path).json()["speech_allowed"]
    assert state(post(h, path + "/claim", claim())) == "held"
    assert (
        h["client"]
        .put(
            path + "/mode",
            headers=h["a"],
            json=choose(expected_revision=1, selected="public", notices=True),
        )
        .status_code
        == 200
    )
    assert state(post(h, path + "/claim", claim("notice", expected_revision=2))) == "held"
    assert state(post(h, path + "/claim", claim(expected_revision=2))) == "held"
    assert post(h, path + "/claim", req).status_code == 409
